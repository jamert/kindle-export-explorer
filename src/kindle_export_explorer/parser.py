"""
Small internal framework for making parsers for source records.
"""

import csv
import dataclasses
import json
from collections.abc import Callable, Iterator, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime
from enum import StrEnum
from types import NoneType, UnionType
from typing import Protocol, TextIO, cast, dataclass_transform, get_args, get_type_hints

__all__ = [
    "CSVParser",
    "ColumnNaming",
    "FilenamePattern",
    "JSONParser",
    "RecordParser",
    "Rejected",
    "RejectionReason",
    "col",
    "csv_source_record",
    "filename_pattern_for",
    "is_source_record",
    "parser_for",
    "register_source_record",
]

type Cell = str | int | datetime | None
type Converter = Callable[[str], Cell]

CONVERTERS: dict[object, Converter] = {int: int, datetime: datetime.fromisoformat}


class ColumnNaming(StrEnum):
    SNAKE_CASE = "snake_case"
    CAPITALIZED = "capitalized"
    PASCAL_CASE = "pascal_case"
    KEBAB_CASE = "kebab_case"


class RecordParser[T](Protocol):
    def read(self, stream: TextIO) -> Iterator[T | Rejected]: ...


@dataclass(frozen=True, slots=True)
class CSVParser[T]:
    parse: Callable[[Mapping[str, str]], T | Rejected]

    def __call__(self, row: Mapping[str, str]) -> T | Rejected:
        return self.parse(row)

    def rows(self, stream: TextIO) -> Iterator[tuple[int, Mapping[str, str]]]:
        """Yield each raw CSV row with its ending physical line number."""
        reader = csv.DictReader(stream, restval="")
        for row in reader:
            row.pop(None, None)  # DictReader stores surplus cells under None.
            yield reader.line_num, row

    def read(self, stream: TextIO) -> Iterator[T | Rejected]:
        """Yield one result per CSV row, including rejections."""
        for _, row in self.rows(stream):
            yield self(row)


@dataclass(frozen=True, slots=True)
class JSONParser[T]:
    parse: Callable[[Mapping[str, object]], T | Rejected]

    def __call__(self, source: Mapping[str, object]) -> T | Rejected:
        return self.parse(source)

    def rows(
        self, stream: TextIO
    ) -> Iterator[tuple[int, Mapping[str, object] | Rejected]]:
        """Yield one JSON object or a decoding rejection at location 1."""
        try:
            source: object = json.load(stream)
        except json.JSONDecodeError:
            yield 1, Rejected(RejectionReason.CONVERSION)
            return
        if not isinstance(source, dict):
            yield 1, Rejected(RejectionReason.CONVERSION)
            return
        yield 1, cast(dict[str, object], source)

    def read(self, stream: TextIO) -> Iterator[T | Rejected]:
        """Yield one result for the entire JSON document."""
        for _, row in self.rows(stream):
            yield row if isinstance(row, Rejected) else self(row)


@dataclass(frozen=True, slots=True)
class FilenamePattern:
    fragment: str
    suffix: str


@dataclass(frozen=True, slots=True)
class SourceRecordMetadata[T]:
    filename_pattern: FilenamePattern
    parser: RecordParser[T]


METADATA_ATTR = "_source_record_metadata"


def register_source_record[T](
    record_type: type[T], *, filename_pattern: str, parser: RecordParser[T]
) -> None:
    """Attach a CSV or JSON parser to an existing dataclass exactly once."""
    if type(filename_pattern) is not str or not filename_pattern.strip():
        raise TypeError("filename_pattern must be a non-empty string")
    _validate_record_type(record_type)

    if isinstance(parser, CSVParser):
        suffix = ".csv"
    elif isinstance(parser, JSONParser):
        suffix = ".json"
    else:
        raise TypeError(f"Unsupported parser: {type(parser).__name__}")

    metadata = SourceRecordMetadata(
        filename_pattern=FilenamePattern(fragment=filename_pattern, suffix=suffix),
        parser=parser,
    )
    setattr(record_type, METADATA_ATTR, metadata)


@dataclass_transform(frozen_default=True, field_specifiers=(dataclasses.field,))
def csv_source_record[T](
    *,
    filename_pattern: str,
    column_naming: ColumnNaming = ColumnNaming.SNAKE_CASE,
    missing: str | AbstractSet[str] | None = None,
) -> Callable[[type[T]], type[T]]:
    """Declare a frozen, slotted record for CSV filenames containing filename_pattern.

    Headers default to field names. CAPITALIZED maps book_title to "Book Title",
    PASCAL_CASE to "BookTitle", and KEBAB_CASE to "book-title".
    An explicit col("...") overrides the convention.
    No missing markers are implicit. Include "" in missing to treat blanks as missing.
    The parser is built once, when the record is decorated.
    """
    if type(column_naming) is not ColumnNaming:
        raise TypeError("column_naming must be a ColumnNaming")

    missing_markers = _make_string_set(missing)

    def decorate(cls: type[T]) -> type[T]:
        record_type = dataclass(frozen=True, slots=True)(cls)
        parser = _build_csv_parser(record_type, column_naming, missing_markers)
        register_source_record(
            record_type, filename_pattern=filename_pattern, parser=parser
        )
        return record_type

    return decorate


def _validate_record_type(record_type: object) -> None:
    if not isinstance(record_type, type) or not is_dataclass(record_type):
        raise TypeError("record_type must be a dataclass type")
    if is_source_record(record_type):
        raise TypeError(f"{record_type.__name__} is already registered")
    if METADATA_ATTR in vars(record_type) or any(
        field.name == METADATA_ATTR for field in fields(record_type)
    ):
        raise TypeError(f"{METADATA_ATTR} is reserved for source record metadata")


def _make_string_set(value: object) -> frozenset[str]:
    if value is None:
        return frozenset()
    if isinstance(value, str):
        return frozenset({value})

    error = "missing must be a str or set of strings"
    if not isinstance(value, AbstractSet):
        raise TypeError(error)
    markers: set[str] = set()
    for marker in cast(AbstractSet[object], value):
        if not isinstance(marker, str):
            raise TypeError(error)
        markers.add(marker)
    return frozenset(markers)


def filename_pattern_for(record_type: type[object]) -> FilenamePattern:
    """Return the filename fragment and suffix for a source record."""
    return _metadata_for(record_type).filename_pattern


def parser_for[T](record_type: type[T]) -> RecordParser[T]:
    """Return the parser registered for this record type."""
    return _metadata_for(record_type).parser


def is_source_record(record_type: type) -> bool:
    """Return whether the class itself is registered as a source record."""
    return isinstance(vars(record_type).get(METADATA_ATTR), SourceRecordMetadata)


def _metadata_for[T](record_type: type[T]) -> SourceRecordMetadata[T]:
    metadata: object = vars(record_type).get(METADATA_ATTR)
    if not isinstance(metadata, SourceRecordMetadata):
        raise TypeError(f"{record_type.__name__} is not a registered source record")
    # Registration pairs the parser with this record type.
    return cast("SourceRecordMetadata[T]", metadata)


@dataclass(frozen=True, slots=True)
class Column:
    header: str
    optional: bool
    missing: frozenset[str]


def col(
    name: str | None = None, *, missing: str | AbstractSet[str] | None = None
) -> dict[str, str | frozenset[str] | None]:
    """Override a field's CSV header or replace all dataset missing-value markers."""
    if missing is None:
        return {"column": name}
    return {"column": name, "missing": _make_string_set(missing)}


class RejectionReason(StrEnum):
    CONVERSION = "conversion"
    FILTER = "filter"


@dataclass(frozen=True, slots=True)
class Rejected:
    reason: RejectionReason


def _build_csv_parser[T](
    record_type: type[T],
    column_naming: ColumnNaming,
    missing_markers: frozenset[str],
) -> CSVParser[T]:
    """Build a parser for a CSV-based source record.

    The optional __prefilter__(row) sees all columns with whitespace stripped
    from their values before missing markers or type conversions are applied.
    Return False to reject the row, True to continue parsing.

    String subclasses must accept a single string and raise ValueError for
    invalid values, which the parser reports as conversion rejections.

    An explicit col(missing=...) replaces the dataset markers for that field.
    Missing values become None for optional fields and filter the row otherwise.
    """
    assert is_dataclass(record_type)  # guaranteed by @csv_source_record
    prefilter: Callable[[Mapping[str, str]], bool] | None = getattr(
        record_type, "__prefilter__", None
    )

    columns: dict[str, Column] = {}
    converters: dict[str, Converter] = {}
    hints = get_type_hints(record_type)
    for field in fields(record_type):
        # ignore fields with init=False
        if not field.init:
            continue

        # field type is the *meaningful* type (aka ignoring '| None')
        field_type = hints[field.name]
        members = get_args(field_type) if isinstance(field_type, UnionType) else ()
        optional = len(members) == 2 and NoneType in members
        if optional:
            field_type = next(member for member in members if member is not NoneType)

        # raise TypeError when the field has unsupported type
        if field_type is not str:
            convert = CONVERTERS.get(field_type)
            if isinstance(field_type, type) and issubclass(field_type, str):
                convert = field_type
            if convert is None:
                raise TypeError(
                    f"{record_type.__name__}.{field.name}: unsupported field type "
                    f"{hints[field.name]}"
                )
            converters[field.name] = convert

        # use the explicit column name or the dataset naming convention
        override: str | None = field.metadata.get("column")
        if override is not None:
            header = override
        elif column_naming is ColumnNaming.CAPITALIZED:
            header = " ".join(map(str.capitalize, field.name.split("_")))
        elif column_naming is ColumnNaming.PASCAL_CASE:
            header = "".join(map(str.capitalize, field.name.split("_")))
        elif column_naming is ColumnNaming.KEBAB_CASE:
            header = field.name.replace("_", "-")
        else:
            header = field.name

        # an explicit empty missing set on field level disables dataset-level missing values
        missing: frozenset[str] = field.metadata.get("missing", missing_markers)
        columns[field.name] = Column(header, optional, missing)

    def parse(row: Mapping[str, str]) -> T | Rejected:
        # TODO: move the normalization boundary closer to CSV reading
        row = {key: value.strip() for key, value in row.items()}

        if prefilter is not None and not prefilter(row):
            return Rejected(RejectionReason.FILTER)

        kwargs: dict[str, Cell] = {}
        for name, column in columns.items():
            value = row.get(column.header, "")

            # process explicitly configured missing values
            if value in column.missing:
                # if type signature is T | None then we allow missing values as None
                # otherwise the record is rejected as explicitly filtered
                if not column.optional:
                    return Rejected(RejectionReason.FILTER)
                value = None

            # convert types if needed
            if value is not None and name in converters:
                convert = converters[name]
                try:
                    value = convert(value)
                except ValueError:
                    return Rejected(RejectionReason.CONVERSION)

            kwargs[name] = value

        return record_type(**kwargs)

    return CSVParser(parse)
