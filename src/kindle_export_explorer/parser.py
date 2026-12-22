"""
Small internal framework for making parsers for source records.
"""

from collections.abc import Callable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, fields, is_dataclass
from enum import StrEnum
from typing import get_type_hints

__all__ = ["Rejected", "RejectionReason", "col", "parser_for"]

type _Cell = str | int | None
type _Converter = Callable[[str, frozenset[str]], _Cell]

_CONVERTERS: dict[object, _Converter] = {
    int | None: lambda value, missing: None if value in missing else int(value),
}


def col(
    name: str | None = None, *, missing: str | AbstractSet[str] = frozenset()
) -> dict[str, str | frozenset[str] | None]:
    """Override a field's CSV column name or specify its missing-value markers."""
    markers = {missing} if isinstance(missing, str) else missing
    return {"column": name, "missing": frozenset(markers)}


class RejectionReason(StrEnum):
    CONVERSION = "conversion"
    FILTER = "filter"


@dataclass(frozen=True, slots=True)
class Rejected:
    reason: RejectionReason


def parser_for[T](record_type: type[T]) -> Callable[[Mapping[str, str]], T | Rejected]:
    """Build a parser for CSV-based source record.

    - Optional fields treat blanks and field-specific markers as missing.
    - Parser returns `Rejected` on conversion error or dataset-level filter (TBD).
    """
    if not is_dataclass(record_type):
        raise TypeError("expected a dataclass")

    hints = get_type_hints(record_type)
    columns: dict[str, tuple[str, _Converter | None, frozenset[str]]] = {}
    for field in fields(record_type):
        # ignore fields with init=False
        if not field.init:
            continue

        # raise TypeError when the field has unsupported type
        field_type = hints[field.name]
        convert = _CONVERTERS.get(field_type)
        if field_type is not str and convert is None:
            raise TypeError(
                f"{record_type.__name__}.{field.name}: unsupported field type {field_type}"
            )

        # use explicit column name or convert field name by word capitalization
        override: str | None = field.metadata.get("column")
        column = override or " ".join(map(str.capitalize, field.name.split("_")))
        # TODO: decide how to handle missing markers on str fields.
        # TODO: decide on "" behavior after finalizing optional fields
        missing: frozenset[str] = field.metadata.get("missing", frozenset())
        columns[field.name] = column, convert, missing | {""}

    def parse(row: Mapping[str, str]) -> T | Rejected:
        kwargs: dict[str, _Cell] = {}
        for name, (column, convert, missing) in columns.items():
            value = row.get(column, "").strip()
            try:
                kwargs[name] = value if convert is None else convert(value, missing)
            except ValueError:
                return Rejected(RejectionReason.CONVERSION)
        return record_type(**kwargs)

    # Keep generated parsers discoverable by scripts/verify_dataset_parsers.py.
    parse.__module__ = record_type.__module__
    parse.__annotations__["return"] = record_type | Rejected
    return parse
