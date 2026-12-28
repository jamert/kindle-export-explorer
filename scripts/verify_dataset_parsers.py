#!/usr/bin/env python3
"""Verify parsed records in the datasets under KINDLE_EXPORT_PATH.

Discovery finds registered source records in the dataset module and matches
files against each record's filename fragment and suffix.
"""

import csv
import os
import sys
from collections.abc import Callable, Iterator
from dataclasses import fields, is_dataclass
from functools import partial, singledispatch
from pathlib import Path
from typing import TextIO

from kindle_export_explorer import dataset
from kindle_export_explorer.books import ExportError, ExportFiles
from kindle_export_explorer.parser import (
    CSVParser,
    JSONParser,
    RecordParser,
    Rejected,
    RejectionReason,
    filename_pattern_for,
    is_source_record,
    parser_for,
)
from kindle_export_explorer.paths import KINDLE_EXPORT_PATH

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
    >>> from dataclasses import dataclass
    >>> from kindle_export_explorer.parser import csv_source_record, register_source_record
    >>> @csv_source_record(filename_pattern="reading-sessions")
    ... class Session:
    ...     pages: int
    >>> @dataclass
    ... class Summary:
    ...     total: int
    >>> register_source_record(
    ...     Summary, filename_pattern="reading-sessions",
    ...     parser=JSONParser(lambda source: Summary(source["total"])),
    ... )
    >>> @csv_source_record(filename_pattern="unrelated")
    ... class Imported:
    ...     __module__ = "other_dataset"
    ...     pages: int
    >>> synthetic = ModuleType(__name__)
    >>> synthetic.Session = synthetic.SessionAlias = Session
    >>> synthetic.Summary = Summary
    >>> synthetic.Imported = Imported
    >>> synthetic.TemporaryDirectory = TemporaryDirectory
    >>> with patch(f"{__name__}.dataset", synthetic):
    ...     record_types = list(declared_records())
    >>> record_types == [Session, Summary]
    True
    >>> with TemporaryDirectory() as tmp:
    ...     root = Path(tmp)
    ...     for name in ("Kindle.Reading-Sessions.1.csv", "reading-sessions.2.csv"):
    ...         _ = (root / name).write_text("pages\n42\n")
    ...     _ = (root / "Session.csv").write_text("pages\ninvalid\n")
    ...     _ = (root / "reading-sessions.json").write_text('{"total": 84}')
    ...     files = ExportFiles(root)
    ...     for record_type in record_types:
    ...         verify_dataset(files, record_type)
    reading-sessions: 2 checked / 2 passed / 0 filtered / 0 failed
    True
    reading-sessions: 1 checked / 1 passed / 0 filtered / 0 failed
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


def verify_dataset(files: ExportFiles, record_type: type[object]) -> bool:
    pattern = filename_pattern_for(record_type)
    paths = files.source(record_type)
    if not paths:
        print(f"{pattern.fragment}: no matching {pattern.suffix} files (skipped)")
        return True

    parser = parser_for(record_type)
    checked = filtered = failed = 0
    examples: list[str] = []
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for line, issues in _verify_rows(parser, stream):
                checked += 1
                if issues is None:
                    filtered += 1
                elif issues:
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


def _verify_rows(
    parser: RecordParser[object], stream: TextIO
) -> Iterator[tuple[int, list[str] | None]]:
    """Yield issues by line, using None for filtered records and [] for successes.

    >>> from dataclasses import dataclass
    >>> from io import StringIO
    >>> @dataclass
    ... class Item:
    ...     units: int
    >>> parser = JSONParser(lambda row: Item(row["stock"]["units"]))
    >>> list(_verify_rows(parser, StringIO('{"stock": {"units": 2}}')))
    [(1, [])]
    >>> list(_verify_rows(parser, StringIO('{')))
    [(1, ['Rejected: conversion'])]
    """
    if isinstance(parser, CSVParser):
        for line, row in parser.rows(stream):
            yield line, _verify_one(partial(parser, row))
    elif isinstance(parser, JSONParser):
        # A JSON stream contains exactly one document.
        yield 1, _verify_one(lambda: next(parser.read(stream)))
    else:
        raise TypeError(f"Unsupported parser: {type(parser).__name__}")


def _verify_one(parse: Callable[[], object]) -> list[str] | None:
    try:
        result = parse()
        if isinstance(result, Rejected):
            if result.reason is RejectionReason.FILTER:
                return None
            return [f"Rejected: {result.reason}"]
        return _record_issues(result)
    except Exception as exc:  # noqa: BLE001 - isolate failures to one record
        return [f"{type(exc).__name__}: {exc}"]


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

    >>> from kindle_export_explorer.parser import csv_source_record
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

    >>> @csv_source_record(filename_pattern="Inventory", missing="Not Available")
    ... class InventoryRow:
    ...     units: int
    >>> synthetic = ModuleType(__name__)
    >>> synthetic.InventoryRow = InventoryRow

    A ZIP export is checked in record class name order, not filename order.
    Unrelated CSVs are ignored:

    >>> @csv_source_record(filename_pattern="Aisle")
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

    A missing dataset is skipped. Surplus cells are ignored, but a conversion
    rejection fails verification and identifies the source line:

    >>> with TemporaryDirectory() as tmp:
    ...     with (
    ...         patch.dict(os.environ, {KINDLE_EXPORT_PATH: tmp}),
    ...         patch(f"{__name__}.dataset", synthetic),
    ...     ):
    ...         _ = (Path(tmp) / "Inventory.json").write_text("{}")
    ...         main()
    ...         _ = (Path(tmp) / "Inventory.csv").write_text("units\ninvalid\n1,extra\n2\n")
    ...         main()
    Inventory: no matching .csv files (skipped)
    0
    Inventory: 3 checked / 2 passed / 0 filtered / 1 failed
      Inventory.csv:2: Rejected: conversion
    1

    Verification reports at most five failures across shards.
    A parser exception or multiple bad fields still count as just one failed row.
    A short CSV row is padded with an empty string, which must not survive parsing:

    >>> @csv_source_record(filename_pattern="Probe")
    ... class ProbeSourceRecord:
    ...     left: str
    ...     right: str
    ...     def __post_init__(self):
    ...         if self.left == "broken":
    ...             raise ValueError("bad row")
    >>> with TemporaryDirectory() as tmp:
    ...     path = Path(tmp)
    ...     _ = (path / "Probe.1.csv").write_text(
    ...         'left,right,note\n\nN/A,null,"line 1\nline 2"\nbroken,x\nok,ok\nNo Data\n'
    ...     )
    ...     _ = (path / "Probe.2.csv").write_text(
    ...         "left,right\nUnknown,x\nNone,x\nUndefined,x\n"
    ...     )
    ...     verify_dataset(ExportFiles(path), ProbeSourceRecord)
    Probe: 7 checked / 1 passed / 0 filtered / 6 failed
      Probe.1.csv:4: left='N/A', right='null'
      Probe.1.csv:5: ValueError: bad row
      Probe.1.csv:7: left='No Data', right=''
      Probe.2.csv:2: left='Unknown'
      Probe.2.csv:3: left='None'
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
            if not verify_dataset(files, record_type):
                passed = False
    except (ExportError, OSError, UnicodeError, csv.Error) as exc:
        print(f"Cannot verify export: {exc}", file=sys.stderr)
        return 1
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
