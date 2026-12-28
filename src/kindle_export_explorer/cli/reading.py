"""Command-line interface for inspecting reading records for one book."""

from __future__ import annotations

import json
from dataclasses import asdict, fields
from datetime import date, datetime
from pathlib import Path
from typing import Any

import click

from ..books import BooksSelector, CanonicalKey, reconstruct_books
from ..export import ExportError, resolve_export_path
from ..formatting import format_datetime
from ..reading import BookReading, reconstruct_reading
from .utils import keys_predicate

_OMITTED_RECORD_FIELDS = {
    "asin",
    "device_family",
    "device_serial_number",
    "device_software_version",
    "non_asin",
    "personal_document_id",
    "product_name",
    "preferred_marketplace",
    "purchased_marketplace",
    "reading_marketplace",
    "third_party_device",
}


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.argument("canonical_key")
@click.argument(
    "export_path",
    required=False,
    type=click.Path(path_type=Path, exists=True, resolve_path=True),
)
def reading(canonical_key: str, export_path: Path | None) -> None:
    """Print CANONICAL_KEY records from directory or ZIP EXPORT_PATH.

    EXPORT_PATH defaults to the KINDLE_EXPORT_PATH environment variable.
    """
    try:
        export_path = resolve_export_path(export_path)
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc
    key = _parse_canonical_key(canonical_key)
    predicate = keys_predicate({key})
    try:
        reading = next(
            iter(reconstruct_reading(export_path, predicate=predicate)),
            None,
        )
        book = next(
            iter(
                reconstruct_books(
                    export_path,
                    selector=BooksSelector(
                        show_default=True,
                        show_samples=True,
                        format="all",
                        included=frozenset({str(key).casefold()}),
                        has_include=True,
                    ),
                ),
            ),
            None,
        )
    except ExportError as exc:
        raise click.ClickException(str(exc)) from exc

    if reading is None:
        raise click.ClickException(f"no reading records found for {key}")
    click.echo(
        json.dumps(
            _reading_as_dict(reading, book.title if book else None),
            ensure_ascii=False,
            default=_json_default,
        ),
    )


def _parse_canonical_key(value: str) -> CanonicalKey:
    kind, separator, identifier = value.strip().partition(":")
    if not separator or not identifier:
        raise click.BadParameter(
            "expected asin:<ASIN> or document:<DocumentId>",
            param_hint="CANONICAL_KEY",
        )
    if kind.casefold() == "asin":
        return CanonicalKey(asin=identifier.upper())
    if kind.casefold() == "document":
        return CanonicalKey(document_id=identifier)
    raise click.BadParameter(
        "expected asin:<ASIN> or document:<DocumentId>",
        param_hint="CANONICAL_KEY",
    )


def _reading_as_dict(reading: BookReading, title: str | None) -> dict[str, Any]:
    device_summary = reading.device_sessions_summary
    result: dict[str, Any] = {
        "key": str(reading.key),
        "title": title,
        "device_sessions_summary": (asdict(device_summary) if device_summary else None),
        "whispersync_record_summary": asdict(reading.whispersync_record_summary),
    }
    for item in fields(reading):
        if item.name != "key":
            result[item.name] = [
                {
                    name: value
                    for name, value in asdict(record).items()
                    if name not in _OMITTED_RECORD_FIELDS
                }
                for record in getattr(reading, item.name)
            ]
    return result


def _json_default(value: object) -> str:
    if isinstance(value, datetime):
        return format_datetime(value)
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"cannot serialize {type(value).__name__}")


__all__ = ["reading"]
