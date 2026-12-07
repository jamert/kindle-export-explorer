#!/usr/bin/env python3
"""Verify parsed records in the CSV datasets under KINDLE_EXPORT_PATH.

Discovery pairs each local ``parse_*`` function returning a
``<Dataset>SourceRecord`` dataclass with CSV files named for ``<Dataset>``.
"""

import csv
import os
import sys
from collections.abc import Callable, Iterator, Mapping
from dataclasses import fields, is_dataclass
from functools import singledispatch
from inspect import isfunction
from pathlib import Path
from typing import get_type_hints

from kindle_export_explorer import dataset
from kindle_export_explorer.books import ExportError, ExportFiles, ExportPath
from kindle_export_explorer.paths import KINDLE_EXPORT_PATH

type Row = Mapping[str, object]
type RowParser = Callable[[Row], object]


def declared_parsers() -> Iterator[tuple[str, RowParser]]:
    suffix = "SourceRecord"
    for name in dir(dataset):
        if not name.startswith("parse_"):
            continue
        parse: object = getattr(dataset, name)
        if not isfunction(parse) or parse.__module__ != dataset.__name__:
            continue
        record_type: object = get_type_hints(parse).get("return")
        if isinstance(record_type, type) and is_dataclass(record_type):
            record_name = record_type.__name__
            if record_name.endswith(suffix):
                yield record_name.removesuffix(suffix), parse


@singledispatch
def verify(value: object) -> bool:
    r"""Reject strings only if they start or end with a literal space.

    Types without a verification rule pass.

    >>> all(verify(value) for value in ("", "a b", "\ttext\n", "\u00a0text", 1, None))
    True
    >>> any(verify(value) for value in (" a", "a ", " "))
    False
    """
    return True


@verify.register
def _(value: str) -> bool:
    return not (value.startswith(" ") or value.endswith(" "))


def _csv_rows(path: ExportPath) -> Iterator[tuple[str, Row]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        headers = next(reader, None)
        if headers is None:
            return
        while True:
            start = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            if not cells:
                continue
            end = reader.line_num
            line = str(start) if start == end else f"{start}-{end}"
            row = {
                name: cells[i] if i < len(cells) else None
                for i, name in enumerate(headers)
            }
            yield line, row


def _record_issues(record: object) -> list[str]:
    if not is_dataclass(record) or isinstance(record, type):
        raise TypeError("expected a dataclass instance")
    issues: list[str] = []
    for field in fields(record):
        value: object = getattr(record, field.name)
        if not verify(value):
            issues.append(f"{field.name}={value!r}")
    return issues


def _verify_dataset(files: ExportFiles, name: str, parse: RowParser) -> bool:
    paths = files.named(name)
    if not paths:
        print(f"{name}: no matching CSV files (skipped)")
        return True

    checked = failed = 0
    examples: list[str] = []
    for path in paths:
        for line, row in _csv_rows(path):
            checked += 1
            try:
                issues = _record_issues(parse(row))
            except Exception as exc:  # noqa: BLE001 - isolate failures to one row
                issues = [f"{type(exc).__name__}: {exc}"]
            if issues:
                failed += 1
                if len(examples) < 5:
                    examples.append(
                        f"{files.relative(path)}:{line}: {', '.join(issues)}"
                    )

    print(f"{name}: {failed} failed dataset lines / {checked} checked")
    for example in examples:
        print(f"  {example}")
    return failed == 0


def main() -> int:
    r"""Verify the configured export and return a command-line exit status.

    With no export configured, verification is skipped:

    >>> from dataclasses import dataclass
    >>> from tempfile import TemporaryDirectory
    >>> from unittest.mock import patch
    >>> from zipfile import ZipFile
    >>> with patch.dict(os.environ):
    ...     _ = os.environ.pop(KINDLE_EXPORT_PATH, None)
    ...     main()
    KINDLE_EXPORT_PATH is not set; skipping parser verification.
    0

    A ZIP export is checked with the real parser; unrelated CSVs are ignored:

    >>> with TemporaryDirectory() as tmp:
    ...     path = Path(tmp) / "export.zip"
    ...     with ZipFile(path, "w") as archive:
    ...         archive.writestr(
    ...             "Kindle/data/CustomerRelationshipIndex.1.csv",
    ...             "ASIN,Product Name\n B123456789 , A Book \n",
    ...         )
    ...         archive.writestr("Kindle/data/unrelated.csv", "original\n ignored \n")
    ...     with patch.dict(os.environ, {KINDLE_EXPORT_PATH: str(path)}):
    ...         main()
    CustomerRelationshipIndex: 0 failed dataset lines / 1 checked
    0

    A newly discovered parser reports at most five failures across its shards.
    A parser exception or multiple bad fields still count as just one failed row:

    >>> @dataclass
    ... class ProbeSourceRecord:
    ...     left: object
    ...     right: object
    >>> def parse_probe(row: Row) -> ProbeSourceRecord:
    ...     if row.get("left") == "broken":
    ...         raise ValueError("bad row")
    ...     return ProbeSourceRecord(row.get("left"), row.get("right"))
    >>> parse_probe.__module__ = dataset.__name__
    >>> with TemporaryDirectory() as tmp:
    ...     path = Path(tmp)
    ...     _ = (path / "CustomerRelationshipIndex.csv").write_text("ASIN\nB123456789\n")
    ...     _ = (path / "Probe.1.csv").write_text(
    ...         'left,right\n\n" line 1\nline 2",trailing \nbroken,x\nok,ok\n third,x\n'
    ...     )
    ...     _ = (path / "Probe.2.csv").write_text(
    ...         "left,right\n fourth,x\n fifth,x\n sixth,x\n"
    ...     )
    ...     with patch.object(dataset, "parse_probe", parse_probe, create=True):
    ...         with patch.dict(os.environ, {KINDLE_EXPORT_PATH: tmp}):
    ...             main()
    CustomerRelationshipIndex: 0 failed dataset lines / 1 checked
    Probe: 6 failed dataset lines / 7 checked
      Probe.1.csv:3-4: left=' line 1\nline 2', right='trailing '
      Probe.1.csv:5: ValueError: bad row
      Probe.1.csv:7: left=' third'
      Probe.2.csv:2: left=' fourth'
      Probe.2.csv:3: left=' fifth'
    1
    """
    export_path = os.environ.get(KINDLE_EXPORT_PATH)
    if not export_path:
        print(f"{KINDLE_EXPORT_PATH} is not set; skipping parser verification.")
        return 0

    try:
        files = ExportFiles(Path(export_path))
        passed = True
        for name, parse in declared_parsers():
            if not _verify_dataset(files, name, parse):
                passed = False
    except (ExportError, OSError, UnicodeError, csv.Error) as exc:
        print(f"Cannot verify export: {exc}", file=sys.stderr)
        return 1
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
