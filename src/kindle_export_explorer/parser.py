"""
Small internal framework for making parsers for source records.
"""

from collections.abc import Callable, Mapping
from dataclasses import fields, is_dataclass
from typing import get_type_hints

__all__ = ["col", "parser_for"]

_SUPPORTED_FIELD_TYPES = frozenset({str})


def col(name: str) -> dict[str, str]:
    """Prepare field metadata for source record dataclass-based parsers."""

    return {"column": name}


def parser_for[T](record_type: type[T]) -> Callable[[Mapping[str, str]], T]:
    """Build a CSV row parser for a dataclass with string input fields."""
    if not is_dataclass(record_type):
        raise TypeError("expected a dataclass")

    hints = get_type_hints(record_type)
    columns: dict[str, str] = {}
    for field in fields(record_type):
        if not field.init:
            continue
        field_type = hints[field.name]
        if field_type not in _SUPPORTED_FIELD_TYPES:
            raise TypeError(
                f"{record_type.__name__}.{field.name}: unsupported field type {field_type}"
            )

        override: str | None = field.metadata.get("column")
        columns[field.name] = override or " ".join(
            map(str.capitalize, field.name.split("_"))
        )

    def parse(row: Mapping[str, str]) -> T:
        kwargs: dict[str, str] = {}
        for name, column in columns.items():
            value = row.get(column, "")
            kwargs[name] = value.strip()
        return record_type(**kwargs)

    # Keep generated parsers discoverable by scripts/verify_dataset_parsers.py.
    parse.__module__ = record_type.__module__
    parse.__annotations__["return"] = record_type
    return parse
