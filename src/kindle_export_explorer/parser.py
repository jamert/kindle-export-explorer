"""
Small internal framework for making parsers for source records.
"""

from collections.abc import Callable, Mapping
from dataclasses import fields, is_dataclass


def col(name: str) -> dict[str, str]:
    """Prepare field metadata for source record dataclass-based parsers."""

    return {"column": name}


def parser_for[T](record_type: type[T]) -> Callable[[Mapping[str, str]], T]:
    """Build a CSV row parser for a source record dataclass."""
    if not is_dataclass(record_type):
        raise TypeError("expected a dataclass")

    columns: dict[str, str] = {}
    for field in fields(record_type):
        if field.init:
            override: str | None = field.metadata.get("column")
            columns[field.name] = override or " ".join(
                map(str.capitalize, field.name.split("_"))
            )

    def parse(row: Mapping[str, str]) -> T:
        kwargs: dict[str, str | None] = {}
        for name, column in columns.items():
            value = row.get(column)
            kwargs[name] = value.strip() if value is not None else None
        return record_type(**kwargs)

    # Keep generated parsers discoverable by scripts/verify_dataset_parsers.py.
    parse.__module__ = record_type.__module__
    parse.__annotations__["return"] = record_type
    return parse
