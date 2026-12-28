"""Locate and read Kindle export directories and ZIP archives."""

from __future__ import annotations

import csv
import os
import re
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from typing import Any, cast
from zipfile import BadZipFile
from zipfile import Path as ZipPath
from zipfile import ZipFile, is_zipfile

from .parser import Rejected, filename_pattern_for, parser_for

type ExportPath = Path | ZipPath

KINDLE_EXPORT_PATH = "KINDLE_EXPORT_PATH"
_NUMBERED_SHARD = re.compile(r"^(?P<base>.+)\.(?P<number>\d+)(?P<extension>\.[^.]+)$")
_VERSIONED_DATASET = re.compile(r"^(?P<base>.+)\.\d+\.\d+$")


class ExportError(ValueError):
    """Raised when a path is not a recognizable Kindle export."""


def resolve_export_path(argument: Path | None) -> Path:
    """Prefer an explicit path, falling back to ``KINDLE_EXPORT_PATH``."""
    if argument is not None:
        return argument.expanduser().resolve()
    environment_path = os.environ.get(KINDLE_EXPORT_PATH)
    if environment_path:
        return Path(environment_path).expanduser().resolve()
    raise ValueError(f"provide EXPORT_PATH or set {KINDLE_EXPORT_PATH}")


class ExportFiles:
    """Index files in an unpacked export directory or ZIP archive."""

    def __init__(self, source: Path) -> None:
        self.export_path = source.expanduser()
        self._archive: ZipFile | None = None
        if self.export_path.is_dir():
            self.root: ExportPath = self.export_path
        elif self.export_path.is_file() and is_zipfile(self.export_path):
            try:
                self._archive = ZipFile(self.export_path)
                archive_root = ZipPath(self._archive)
                children = [
                    child
                    for child in archive_root.iterdir()
                    if child.name != "__MACOSX"
                ]
                # Accept archives made from either the contents of Kindle/ or the
                # Kindle/ directory itself.
                self.root = (
                    children[0]
                    if len(children) == 1
                    and children[0].is_dir()
                    and children[0].name.casefold() == "kindle"
                    else archive_root
                )
            except (OSError, BadZipFile) as exc:
                raise ExportError(
                    f"cannot read ZIP archive {self.export_path}: {exc}"
                ) from exc
        else:
            raise ExportError(f"not a directory or ZIP archive: {self.export_path}")

        self._files = sorted(
            (path for path in self.root.rglob("*") if path.is_file()),
            key=lambda path: _relative_path(self.root, path),
        )

    def __iter__(self) -> Iterator[ExportPath]:
        return iter(self._files)

    def relative(self, path: ExportPath) -> str:
        return _relative_path(self.root, path)

    def source(self, record_type: type) -> list[ExportPath]:
        """Find the files matching a source record's filename pattern."""
        pattern = filename_pattern_for(record_type)
        return self.named(pattern.fragment, pattern.suffix)

    def records[T](self, record_type: type[T]) -> Iterator[T]:
        """Yield accepted records from all matching files."""
        parser = parser_for(record_type)
        for path in self.source(record_type):
            try:
                with path.open(encoding="utf-8-sig", newline="") as stream:
                    for record in parser.read(stream):
                        if not isinstance(record, Rejected):
                            yield record
            except (OSError, UnicodeError, csv.Error) as exc:
                raise ExportError(f"cannot read {path}: {exc}") from exc

    def named(self, fragment: str, suffix: str = ".csv") -> list[ExportPath]:
        needle = fragment.casefold()
        return [
            path
            for path in self._files
            if path.suffix == suffix and needle in path.name.casefold()
        ]


def normalize_sharded_path(root: ExportPath, path: ExportPath) -> str:
    """Return a stable export-relative path for shards and dataset partitions.

    Numbered files in one directory collapse to ``shard.<extension>``. Files whose
    matching version appears in multiple sibling dataset directories collapse to a
    two-level wildcard such as ``Dataset.*/*.csv``. Singleton numbered/versioned
    files retain their exact names.
    """
    partitioned_path = _partitioned_dataset_path(root, path)
    if partitioned_path is not None:
        return partitioned_path

    item = cast(Any, path)
    match = _NUMBERED_SHARD.match(item.name)
    if match:
        pattern = f"{match.group('base')}.*{match.group('extension')}"
        matching_siblings = (
            sibling
            for sibling in item.parent.glob(pattern)
            if (sibling_match := _NUMBERED_SHARD.match(sibling.name))
            and sibling_match.group("base") == match.group("base")
            and sibling_match.group("extension") == match.group("extension")
        )
        if sum(1 for _ in matching_siblings) > 1:
            parent = _relative_path(root, item.parent)
            return (
                PurePosixPath(parent) / f"shard{match.group('extension')}"
            ).as_posix()
    return _relative_path(root, path)


def _relative_path(root: ExportPath, path: ExportPath) -> str:
    """Return a POSIX relative path for pathlib and zipfile paths."""
    relative = cast(Any, path).relative_to(cast(Any, root))
    return relative if isinstance(relative, str) else relative.as_posix()


def _partitioned_dataset_path(root: ExportPath, path: ExportPath) -> str | None:
    """Return a wildcard path when sibling version directories form one dataset."""
    item = cast(Any, path)
    match = _VERSIONED_DATASET.match(item.stem)
    if not match or item.parent.name != item.stem:
        return None
    base = match.group("base")
    matching_files: list[ExportPath] = []
    for directory in item.parent.parent.iterdir():
        directory_match = _VERSIONED_DATASET.match(directory.name)
        if not directory.is_dir() or not directory_match:
            continue
        if directory_match.group("base") != base:
            continue
        candidate = directory / f"{directory.name}{item.suffix}"
        if candidate.is_file():
            matching_files.append(candidate)
    if len(matching_files) < 2:
        return None
    parent = _relative_path(root, item.parent.parent)
    return (PurePosixPath(parent) / f"{base}.*" / f"*{item.suffix}").as_posix()
