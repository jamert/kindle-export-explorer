"""
Small internal framework for making parsers for source records.
"""

from collections.abc import Callable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime
from enum import StrEnum
from types import NoneType, UnionType
from typing import cast, get_args, get_type_hints

__all__ = ["ColumnNaming", "Rejected", "RejectionReason", "col", "parser_for"]

type Cell = str | int | datetime | None
type Converter = Callable[[str], Cell]

CONVERTERS: dict[object, Converter] = {int: int, datetime: datetime.fromisoformat}


class ColumnNaming(StrEnum):
    SNAKE_CASE = "snake_case"
    CAPITALIZED = "capitalized"


@dataclass(frozen=True, slots=True)
class Column:
    header: str
    optional: bool
    missing: frozenset[str]


def col(
    name: str | None = None, *, missing: str | AbstractSet[str] | None = None
) -> dict[str, str | frozenset[str] | None]:
    """Override a field's CSV header or replace all dataset missing-value markers."""
    if isinstance(missing, str):
        missing = {missing}
    markers = None if missing is None else frozenset(missing)
    return {"column": name, "missing": markers}


class RejectionReason(StrEnum):
    CONVERSION = "conversion"
    FILTER = "filter"


@dataclass(frozen=True, slots=True)
class Rejected:
    reason: RejectionReason


def parser_for[T](record_type: type[T]) -> Callable[[Mapping[str, str]], T | Rejected]:
    """Build a parser for CSV-based source record.

    Headers default to field names (ColumnNaming.SNAKE_CASE). Set COLUMN_NAMING
    to ColumnNaming.CAPITALIZED for "Book Title" instead of "book_title".
    An explicit col("...") header takes precedence over either convention.

    The optional __prefilter__(row) sees all columns with whitespace stripped
    from their values before missing markers or type conversions are applied.
    Return False to reject the row, True to continue parsing.

    String subclasses must accept a single string and raise ValueError for
    invalid values, which the parser reports as conversion rejections.

    No missing markers are implicit. Include "" in MISSING to treat blanks as missing.
    An explicit col(missing=...) replaces the dataset markers for that field.
    Missing values become None for optional fields and filter the row otherwise.
    """
    if not is_dataclass(record_type):
        raise TypeError("expected a dataclass")

    # dataset-level directives
    column_naming: ColumnNaming = getattr(
        record_type, "COLUMN_NAMING", ColumnNaming.SNAKE_CASE
    )
    if type(column_naming) is not ColumnNaming:
        raise TypeError(f"{record_type.__name__}.COLUMN_NAMING must be a ColumnNaming")

    prefilter: Callable[[Mapping[str, str]], bool] | None = getattr(
        record_type, "__prefilter__", None
    )
    dataset_missing = _make_string_set(record_type, "MISSING")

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
        else:
            header = field.name

        # an explicit empty missing set on field level disables dataset-level missing values
        missing: frozenset[str] | None = field.metadata.get("missing")
        if missing is None:
            missing = dataset_missing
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

    # Keep generated parsers discoverable by scripts/verify_dataset_parsers.py.
    parse.__module__ = record_type.__module__
    parse.__annotations__["return"] = record_type | Rejected
    return parse


def _make_string_set(record_type: type, attribute: str) -> frozenset[str]:
    value: object = getattr(record_type, attribute, frozenset[str]())
    if isinstance(value, str):
        return frozenset({value})

    error = f"{record_type.__name__}.{attribute} must be a str or set of strings"
    if not isinstance(value, AbstractSet):
        raise TypeError(error)
    markers: set[str] = set()
    for marker in cast(AbstractSet[object], value):
        if not isinstance(marker, str):
            raise TypeError(error)
        markers.add(marker)
    return frozenset(markers)
