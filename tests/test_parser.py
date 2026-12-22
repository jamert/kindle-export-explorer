from dataclasses import dataclass, field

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
    assert record == ExampleRecord("Title", "42", None)
    assert parse({"Book Title": "unknown", "ID": "1", "Notes": " unknown "}) == (
        ExampleRecord("unknown", "1", None)
    )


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
        pages: int = field(metadata=col(missing="unknown"))
        title: str = field(metadata=col(missing="N/A"))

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
        pages: int | None = field(
            metadata=col("Page Count", missing={"unknown", "N/A"})
        )
        edition: None | int

    parse = parser_for(Book)
    assert parse({"Page Count": "100", "Edition": ""}) == Book(100, None)
    assert parse({"Page Count": " unknown ", "Edition": "2"}) == Book(None, 2)
    assert parse({"Page Count": "N/A", "Edition": "0"}) == Book(None, 0)
    result = parse({"Page Count": "100", "Edition": "unknown"})
    assert result == Rejected(RejectionReason.CONVERSION)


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
