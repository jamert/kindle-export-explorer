#!/usr/bin/env python3
"""Verify parsed records in the CSV datasets under KINDLE_EXPORT_PATH.

Discovery finds classes decorated with ``@source_record`` in the dataset module
and matches CSV filenames against each record's ``filename_pattern``.
"""

import csv
import os
import sys
from collections.abc import Callable, Iterator, Mapping
from dataclasses import fields, is_dataclass
from functools import singledispatch
from pathlib import Path

from kindle_export_explorer import dataset
from kindle_export_explorer.books import ExportError, ExportFiles
from kindle_export_explorer.parser import (
    Rejected,
    RejectionReason,
    filename_pattern_for,
    is_source_record,
    parser_for,
)
from kindle_export_explorer.paths import KINDLE_EXPORT_PATH, ExportPath

type Row = Mapping[str, str]
type SourceRecordParser = Callable[[Row], object]

# Whole-cell placeholders observed in the Kindle CSV export, plus N/A from
# the parser fixtures. Keep status values such as "Not Interested" distinct.
NA_MARKERS = frozenset(
    {
        "",
        "n/a",
        "no data",
        "none",
        "not applicable",
        "not available",
        "null",
        "undefined",
        "unknown",
        # Dataset-specific placeholders for absent IDs, metadata, or results.
        "invalid-asin",
        "no lookup performed for this action",
        "no program involved",
        "no results selected",
        "no section shown",
        "not a dictionary lookup card action",
        "not a translation lookup card action",
        "not included in search result",
        "unknown type",
    }
)


def declared_records() -> Iterator[type[object]]:
    r"""Yield the source record classes declared in the dataset module.

    File matching uses the declared pattern across shards, not the class name:

    >>> from tempfile import TemporaryDirectory
    >>> from types import ModuleType
    >>> from unittest.mock import patch
    >>> from kindle_export_explorer.parser import source_record
    >>> @source_record(filename_pattern="reading-sessions")
    ... class Session:
    ...     pages: int
    >>> @source_record(filename_pattern="unrelated")
    ... class Imported:
    ...     __module__ = "other_dataset"
    ...     pages: int
    >>> synthetic = ModuleType(__name__)
    >>> synthetic.Session = synthetic.SessionAlias = Session
    >>> synthetic.Imported = Imported
    >>> synthetic.TemporaryDirectory = TemporaryDirectory
    >>> with patch(f"{__name__}.dataset", synthetic):
    ...     record_types = list(declared_records())
    >>> record_types == [Session]
    True
    >>> with TemporaryDirectory() as tmp:
    ...     root = Path(tmp)
    ...     for name in ("Kindle.Reading-Sessions.1.csv", "reading-sessions.2.csv"):
    ...         _ = (root / name).write_text("pages\n42\n")
    ...     _ = (root / "Session.csv").write_text("pages\ninvalid\n")
    ...     verify_dataset(ExportFiles(root), Session, parser_for(Session))
    reading-sessions: 2 checked / 2 passed / 0 filtered / 0 failed
    True
    """
    seen: set[type] = set()
    for name in dir(dataset):
        record_type: object = getattr(dataset, name)
        if (
            isinstance(record_type, type)
            and record_type.__module__ == dataset.__name__
            and is_source_record(record_type)
            and record_type not in seen
        ):
            seen.add(record_type)
            yield record_type


@singledispatch
def verify(value: object) -> bool:
    r"""Reject strings with a leading/trailing literal space or an N/A marker.

    Markers match the entire string, ignoring case. Missing values in parsed
    records must be represented by None, not by an empty string.

    >>> verify("")
    False
    >>> verify(None)
    True
    >>> all(verify(value) for value in ("a b", "\ttext\n", "\u00a0text", 1))
    True
    >>> any(verify(value) for value in (" a", "a ", " ", "NOT AVAILABLE", "n/A"))
    False
    >>> all(verify(value) for value in ("Not Interested", "The Unknown", "No Data Yet"))
    True
    """
    return True


@verify.register
def _(value: str) -> bool:
    return value == value.strip(" ") and value.casefold() not in NA_MARKERS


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
                name: cells[i] if i < len(cells) else ""
                for i, name in enumerate(headers)
            }
            yield line, row


def verify_dataset(
    files: ExportFiles, record_type: type, parse: SourceRecordParser
) -> bool:
    pattern = filename_pattern_for(record_type)
    paths = files.source(record_type)
    if not paths:
        print(f"{pattern.fragment}: no matching {pattern.suffix} files (skipped)")
        return True

    checked = filtered = failed = 0
    examples: list[str] = []
    for path in paths:
        for line, row in _csv_rows(path):
            checked += 1
            try:
                result = parse(row)
                if isinstance(result, Rejected):
                    if result.reason is RejectionReason.FILTER:
                        filtered += 1
                        continue
                    issues = [f"Rejected: {result.reason}"]
                else:
                    issues = _record_issues(result)
            except Exception as exc:  # noqa: BLE001 - isolate failures to one row
                issues = [f"{type(exc).__name__}: {exc}"]
            if issues:
                failed += 1
                if len(examples) < 5:
                    examples.append(
                        f"{files.relative(path)}:{line}: {', '.join(issues)}"
                    )

    passed = checked - filtered - failed
    print(
        f"{pattern.fragment}: {checked} checked / {passed} passed / "
        f"{filtered} filtered / {failed} failed"
    )
    for example in examples:
        print(f"  {example}")
    return failed == 0


def _record_issues(record: object) -> list[str]:
    if not is_dataclass(record) or isinstance(record, type):
        raise TypeError("expected a dataclass instance")
    issues: list[str] = []
    for field in fields(record):
        value: object = getattr(record, field.name)
        if not verify(value):
            issues.append(f"{field.name}={value!r}")
    return issues


def main() -> int:
    r"""Verify the configured export and return a command-line exit status.

    With no export configured, verification is skipped:

    >>> from kindle_export_explorer.parser import source_record
    >>> from tempfile import TemporaryDirectory
    >>> from types import ModuleType
    >>> from unittest.mock import patch
    >>> from zipfile import ZipFile
    >>> with patch.dict(os.environ):
    ...     _ = os.environ.pop(KINDLE_EXPORT_PATH, None)
    ...     main()
    KINDLE_EXPORT_PATH is not set; skipping parser verification.
    0

    Use a synthetic dataset module to exercise discovery with a real parser,
    without depending on which datasets the application currently supports:

    >>> @source_record(filename_pattern="Inventory", missing="Not Available")
    ... class InventoryRow:
    ...     units: int
    >>> synthetic = ModuleType(__name__)
    >>> synthetic.InventoryRow = InventoryRow

    A ZIP export is checked in record class name order, not filename order.
    Unrelated CSVs are ignored:

    >>> @source_record(filename_pattern="Aisle")
    ... class WarehouseRow:
    ...     shelves: int
    >>> with TemporaryDirectory() as tmp:
    ...     path = Path(tmp) / "export.zip"
    ...     with ZipFile(path, "w") as archive:
    ...         archive.writestr(
    ...             "Kindle/data/Inventory.1.csv", "units\n 42 \nNot Available\n"
    ...         )
    ...         archive.writestr("Kindle/data/Aisle.csv", "shelves\n7\n")
    ...         archive.writestr("Kindle/data/unrelated.csv", "units\ninvalid\n")
    ...     with (
    ...         patch.dict(os.environ, {KINDLE_EXPORT_PATH: str(path)}),
    ...         patch(f"{__name__}.dataset", synthetic),
    ...         patch.object(synthetic, "WarehouseRow", WarehouseRow, create=True),
    ...     ):
    ...         main()
    Inventory: 2 checked / 1 passed / 1 filtered / 0 failed
    Aisle: 1 checked / 1 passed / 0 filtered / 0 failed
    0

    A missing dataset is skipped; a conversion rejection fails verification
    and identifies the source line:

    >>> with TemporaryDirectory() as tmp:
    ...     with (
    ...         patch.dict(os.environ, {KINDLE_EXPORT_PATH: tmp}),
    ...         patch(f"{__name__}.dataset", synthetic),
    ...     ):
    ...         _ = (Path(tmp) / "Inventory.json").write_text("{}")
    ...         main()
    ...         _ = (Path(tmp) / "Inventory.csv").write_text("units\ninvalid\n2\n")
    ...         main()
    Inventory: no matching .csv files (skipped)
    0
    Inventory: 2 checked / 1 passed / 0 filtered / 1 failed
      Inventory.csv:2: Rejected: conversion
    1

    Verification reports at most five failures across shards.
    A parser exception or multiple bad fields still count as just one failed row.
    A short CSV row is padded with an empty string, which must not survive parsing:

    >>> @source_record(filename_pattern="Probe")
    ... class ProbeSourceRecord:
    ...     left: str | None
    ...     right: str | None
    >>> def parse_probe(row: Row) -> ProbeSourceRecord | Rejected:
    ...     if row.get("left") == "broken":
    ...         raise ValueError("bad row")
    ...     return ProbeSourceRecord(row.get("left"), row.get("right"))
    >>> with TemporaryDirectory() as tmp:
    ...     path = Path(tmp)
    ...     _ = (path / "Probe.1.csv").write_text(
    ...         'left,right\n\n" line 1\nline 2",trailing \nbroken,x\nok,ok\nNo Data\n'
    ...     )
    ...     _ = (path / "Probe.2.csv").write_text(
    ...         "left,right\n fourth,x\n fifth,x\n sixth,x\n"
    ...     )
    ...     verify_dataset(ExportFiles(path), ProbeSourceRecord, parse_probe)
    Probe: 7 checked / 1 passed / 0 filtered / 6 failed
      Probe.1.csv:3-4: left=' line 1\nline 2', right='trailing '
      Probe.1.csv:5: ValueError: bad row
      Probe.1.csv:7: left='No Data', right=''
      Probe.2.csv:2: left=' fourth'
      Probe.2.csv:3: left=' fifth'
    False
    """
    export_path = os.environ.get(KINDLE_EXPORT_PATH)
    if not export_path:
        print(f"{KINDLE_EXPORT_PATH} is not set; skipping parser verification.")
        return 0

    try:
        files = ExportFiles(Path(export_path))
        passed = True
        record_types = sorted(declared_records(), key=lambda record: record.__name__)
        for record_type in record_types:
            if not verify_dataset(files, record_type, parser_for(record_type)):
                passed = False
    except (ExportError, OSError, UnicodeError, csv.Error) as exc:
        print(f"Cannot verify export: {exc}", file=sys.stderr)
        return 1
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
