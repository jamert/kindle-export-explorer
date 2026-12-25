from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import ClassVar

import pytest

from kindle_export_explorer.parser import Rejected, RejectionReason, col, parser_for


@dataclass
class ExampleRecord:
    book_title: str
    identifier: str = field(metadata=col("ID"))
    notes: str | None = field(metadata=col(missing="unknown"))


def test_parser_for_strips_strings_and_respects_column_overrides() -> None:
    parse = parser_for(ExampleRecord)
    record = parse({"Book Title": " Title ", "ID": " 42 ", "Notes": ""})
    assert record == ExampleRecord("Title", "42", "")
    assert parse({"Book Title": "unknown", "ID": "1", "Notes": " unknown "}) == (
        ExampleRecord("unknown", "1", None)
    )


def test_prefilter_sees_stripped_strings_including_undeclared_columns() -> None:
    @dataclass
    class Book:
        pages: int

        @staticmethod
        def __prefilter__(row: Mapping[str, str]) -> bool:
            return row["Kind"] == "Book" and row["Pages"] == "42"

    parse = parser_for(Book)
    assert parse({"Kind": " Book ", "Pages": " 42 "}) == Book(42)
    assert parse({"Kind": "List", "Pages": " 42 "}) == Rejected(RejectionReason.FILTER)


def test_blank_cells_are_not_implicitly_missing() -> None:
    @dataclass
    class Book:
        title: str
        author: str | None

    assert parser_for(Book)({"Title": "", "Author": "  "}) == Book("", "")


def test_column_markers_replace_dataset_markers_including_blanks() -> None:
    @dataclass
    class Book:
        MISSING: ClassVar[frozenset[str]] = frozenset({"", "unknown"})

        title: str = field(metadata=col("Name"))
        author: str | None
        notes: str | None = field(metadata=col(missing="N/A"))
        label: str = field(metadata=col(missing=set()))

    parse = parser_for(Book)
    row = {"Name": "Book", "Author": "unknown", "Notes": "unknown", "Label": ""}
    assert parse(row) == Book("Book", None, "unknown", "")
    assert parse({**row, "Notes": "N/A"}) == Book("Book", None, None, "")

    row = {"Name": "Book", "Author": "", "Notes": "", "Label": "unknown"}
    assert parse(row) == Book("Book", None, "", "unknown")
    assert parse({"Name": "unknown"}) == Rejected(RejectionReason.FILTER)
    assert parse({"Name": " "}) == Rejected(RejectionReason.FILTER)


@pytest.mark.parametrize("markers", [None, 42, ["unknown"], {"unknown", 1}])
def test_parser_for_rejects_invalid_dataset_markers(markers: object) -> None:
    @dataclass
    class Book:
        MISSING: ClassVar[object] = markers
        title: str

    with pytest.raises(
        TypeError, match=r"Book\.MISSING must be a str or set of strings"
    ):
        parser_for(Book)


def test_parser_for_rejects_non_dataclasses() -> None:
    with pytest.raises(TypeError, match="expected a dataclass"):
        parser_for(str)


def test_parser_for_rejects_unsupported_types_at_construction() -> None:
    @dataclass
    class Book:
        price: float

    with pytest.raises(TypeError, match=r"Book\.price: unsupported field type .*float"):
        parser_for(Book)


def test_parser_for_rejects_ambiguous_unions() -> None:
    @dataclass
    class Book:
        pages: str | int | None

    with pytest.raises(TypeError, match=r"Book\.pages: unsupported field type"):
        parser_for(Book)


def test_missing_required_fields_filter_the_row() -> None:
    @dataclass
    class Book:
        pages: int = field(metadata=col(missing={"", "unknown"}))
        title: str = field(metadata=col(missing={"", "N/A"}))

    parse = parser_for(Book)
    assert parse({"Pages": " 0 ", "Title": " Book "}) == Book(0, "Book")
    assert parse({"Pages": "invalid", "Title": "Book"}) == Rejected(
        RejectionReason.CONVERSION
    )
    for row in (
        {"Pages": "10", "Title": " N/A "},
        {"Pages": "10", "Title": "  "},
        {"Pages": "unknown", "Title": "Book"},
        {"Pages": "", "Title": "Book"},
        {"Title": "Book"},
    ):
        assert parse(row) == Rejected(RejectionReason.FILTER)


def test_optional_integer_markers_are_local_to_each_field() -> None:
    @dataclass
    class Book:
        MISSING: ClassVar[str] = ""

        pages: int | None = field(
            metadata=col("Page Count", missing={"unknown", "N/A"})
        )
        edition: None | int

    parse = parser_for(Book)
    assert parse({"Page Count": "100", "Edition": ""}) == Book(100, None)
    assert parse({"Page Count": "", "Edition": "2"}) == Rejected(
        RejectionReason.CONVERSION
    )
    assert parse({"Page Count": " unknown ", "Edition": "2"}) == Book(None, 2)
    assert parse({"Page Count": "N/A", "Edition": "0"}) == Book(None, 0)
    result = parse({"Page Count": "100", "Edition": "unknown"})
    assert result == Rejected(RejectionReason.CONVERSION)


def test_optional_datetime_preserves_offsets_and_rejects_invalid_values() -> None:
    @dataclass
    class Event:
        created_at: datetime | None = field(metadata=col(missing="unknown"))

    parse = parser_for(Event)
    timestamp = "2024-01-03T12:00:01.123456+05:30"
    event = parse({"Created At": timestamp})
    assert isinstance(event, Event)
    assert event.created_at is not None
    assert event.created_at.isoformat() == timestamp
    assert parse({"Created At": "unknown"}) == Event(None)
    assert parse({"Created At": "invalid"}) == Rejected(RejectionReason.CONVERSION)


def test_optional_str_enum_converts_by_value_and_rejects_unknown_values() -> None:
    class Format(StrEnum):
        PRINT = "Print"

    @dataclass
    class Book:
        format: Format | None = field(metadata=col(missing="N/A"))

    parse = parser_for(Book)
    book = parse({"Format": "Print"})
    assert isinstance(book, Book)
    assert book.format is Format.PRINT
    assert parse({"Format": "N/A"}) == Book(None)
    assert parse({"Format": "PRINT"}) == Rejected(RejectionReason.CONVERSION)


def test_constructor_errors_are_not_conversion_rejections() -> None:
    @dataclass
    class Book:
        pages: int | None

        def __post_init__(self) -> None:
            raise ValueError("invalid record")

    parse = parser_for(Book)
    with pytest.raises(ValueError, match="invalid record"):
        parse({"Pages": "100"})


def test_parser_for_ignores_fields_excluded_from_init() -> None:
    @dataclass
    class Book:
        title: str
        pages: int = field(init=False, default=0)

    parse = parser_for(Book)
    assert parse({"Title": "Example", "Pages": "42"}) == Book("Example")
