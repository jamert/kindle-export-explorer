from collections.abc import Iterator, Mapping
from dataclasses import FrozenInstanceError, dataclass, field
from datetime import datetime
from enum import StrEnum
from io import StringIO
from typing import TextIO

import pytest

from kindle_export_explorer.parser import (
    ColumnNaming,
    CSVParser,
    FilenamePattern,
    JSONParser,
    Rejected,
    RejectionReason,
    col,
    csv_source_record,
    filename_pattern_for,
    is_source_record,
    parser_for,
    register_source_record,
)
from tests.parser_helpers import csv_parser_for, json_parser_for


@csv_source_record(filename_pattern="Example", column_naming=ColumnNaming.CAPITALIZED)
class ExampleRecord:
    book_title: str
    identifier: str = field(metadata=col("ID"))
    notes: str | None = field(metadata=col(missing="unknown"))


def test_parser_for_reuses_the_parser_attached_by_csv_source_record() -> None:
    assert is_source_record(ExampleRecord)
    assert parser_for(ExampleRecord) is parser_for(ExampleRecord)


def test_register_source_record_attaches_a_handwritten_csv_parser() -> None:
    @dataclass
    class Book:
        title: str

    parser = CSVParser(lambda row: Book(row["Name"]))
    register_source_record(Book, filename_pattern="Books", parser=parser)

    assert is_source_record(Book)
    assert filename_pattern_for(Book) == FilenamePattern("Books", ".csv")
    assert csv_parser_for(Book) is parser
    assert list(parser_for(Book).read(StringIO("Name\nTitle\n"))) == [Book("Title")]


def test_register_source_record_attaches_a_json_parser() -> None:
    @dataclass(frozen=True, slots=True)
    class Book:
        title: str

    parser = JSONParser(lambda source: Book(str(source["name"])))
    register_source_record(Book, filename_pattern="Catalog", parser=parser)

    assert is_source_record(Book)
    assert filename_pattern_for(Book) == FilenamePattern("Catalog", ".json")
    assert json_parser_for(Book) is parser
    assert list(parser_for(Book).read(StringIO('{"name": "Title"}'))) == [Book("Title")]


def test_register_source_record_preserves_existing_registration() -> None:
    @csv_source_record(filename_pattern="Books")
    class Book:
        title: str

    original = parser_for(Book)
    with pytest.raises(TypeError, match="already registered"):
        register_source_record(
            Book, filename_pattern="Other", parser=JSONParser(lambda _: Book("Other"))
        )
    assert parser_for(Book) is original
    assert filename_pattern_for(Book) == FilenamePattern("Books", ".csv")


def test_register_source_record_requires_a_dataclass() -> None:
    class Book:
        pass

    with pytest.raises(TypeError, match="dataclass"):
        register_source_record(
            Book, filename_pattern="Books", parser=JSONParser(lambda _: Book())
        )
    assert not is_source_record(Book)


def test_register_source_record_rejects_unknown_parser_formats() -> None:
    @dataclass
    class Book:
        pass

    class OtherParser:
        def read(self, stream: TextIO) -> Iterator[Book]:
            yield Book()

    with pytest.raises(TypeError, match="Unsupported parser: OtherParser"):
        register_source_record(Book, filename_pattern="Books", parser=OtherParser())
    assert not is_source_record(Book)


def test_register_source_record_rejects_blank_filename_pattern() -> None:
    @dataclass
    class Book:
        pass

    with pytest.raises(TypeError, match="filename_pattern"):
        register_source_record(
            Book, filename_pattern="  ", parser=JSONParser(lambda _: Book())
        )
    assert not is_source_record(Book)


def test_parser_for_strips_strings_and_respects_column_overrides() -> None:
    parse = csv_parser_for(ExampleRecord)
    record = parse({"Book Title": " Title ", "ID": " 42 ", "Notes": ""})
    assert record == ExampleRecord("Title", "42", "")
    assert parse({"Book Title": "unknown", "ID": "1", "Notes": " unknown "}) == (
        ExampleRecord("unknown", "1", None)
    )


def test_csv_parser_rows_report_ending_line_numbers_and_raw_values() -> None:
    stream = StringIO('Book Title,ID\r\n\r\n" A,\r\n\r\nB ",42\r\nShort\r\n')
    assert list(csv_parser_for(ExampleRecord).rows(stream)) == [
        (5, {"Book Title": " A,\r\n\r\nB ", "ID": "42"}),
        (6, {"Book Title": "Short", "ID": ""}),
    ]


def test_csv_parser_reads_records_and_rejections_in_order() -> None:
    @csv_source_record(filename_pattern="Books", missing="unknown")
    class Book:
        pages: int
        title: str

    stream = StringIO(
        'pages,title\n42," A, B ",extra,ignored\nunknown,Filtered\nbad,Invalid\n7\n'
    )
    assert list(parser_for(Book).read(stream)) == [
        Book(42, "A, B"),
        Rejected(RejectionReason.FILTER),
        Rejected(RejectionReason.CONVERSION),
        Book(7, ""),
    ]
    assert not stream.closed


def test_json_parser_reads_one_object_and_preserves_record_rejections() -> None:
    def parse(source: Mapping[str, object]) -> int | Rejected:
        pages = source.get("pages")
        if not isinstance(pages, int):
            return Rejected(RejectionReason.FILTER)
        return pages

    parser = JSONParser(parse)
    stream = StringIO('{\n  "pages": 42, "tags": ["book"]\n}')
    source = {"pages": 42, "tags": ["book"]}
    assert list(parser.rows(stream)) == [(1, source)]
    stream.seek(0)
    assert list(parser.read(stream)) == [parser(source)] == [42]
    assert not stream.closed
    assert list(parser.read(StringIO("{}"))) == [Rejected(RejectionReason.FILTER)]


@pytest.mark.parametrize("text", ["", "{", "{}\n{}", "[]", "null", "42", '"book"'])
def test_json_parser_rejects_malformed_or_non_object_documents(text: str) -> None:
    def parse(source: Mapping[str, object]) -> int:
        pytest.fail("invalid documents must not reach the record parser")

    parser = JSONParser(parse)
    rejection = Rejected(RejectionReason.CONVERSION)
    assert list(parser.rows(StringIO(text))) == [(1, rejection)]
    assert list(parser.read(StringIO(text))) == [rejection]


def test_kebab_case_respects_explicit_column_names() -> None:
    @csv_source_record(filename_pattern="Books", column_naming=ColumnNaming.KEBAB_CASE)
    class Book:
        book_title: str
        book_id: str = field(metadata=col("book-ID"))

    assert csv_parser_for(Book)({"book-title": "Title", "book-ID": "42"}) == Book(
        "Title", "42"
    )


def test_csv_source_record_keeps_metadata_separate_from_frozen_slotted_fields() -> None:
    @csv_source_record(filename_pattern="Books")
    class Book:
        filename_pattern: str

    book = csv_parser_for(Book)({"filename_pattern": "value"})
    assert book == Book("value")
    assert filename_pattern_for(Book) == FilenamePattern(
        fragment="Books", suffix=".csv"
    )
    assert not hasattr(book, "__dict__")
    pytest.raises(FrozenInstanceError, setattr, book, "filename_pattern", "other")


def test_csv_source_record_rejects_metadata_field_collision() -> None:
    class Book:
        _source_record_metadata: str

    with pytest.raises(TypeError, match="_source_record_metadata is reserved"):
        csv_source_record(filename_pattern="Books")(Book)


@pytest.mark.parametrize(
    "option, value",
    [
        ("filename_pattern", ""),
        ("filename_pattern", "  "),
        ("filename_pattern", 42),
        ("column_naming", "capitalized"),
        ("missing", 42),
        ("missing", ["unknown"]),
        ("missing", {"unknown", 1}),
    ],
)
def test_csv_source_record_rejects_invalid_options(option: str, value: object) -> None:
    class Book:
        title: str

    options = {"filename_pattern": "Books", option: value}
    with pytest.raises(TypeError, match=option):
        csv_source_record(**options)(Book)  # pyright: ignore[reportArgumentType]


def test_prefilter_sees_stripped_strings_including_undeclared_columns() -> None:
    @csv_source_record(filename_pattern="Books")
    class Book:
        pages: int

        @staticmethod
        def __prefilter__(row: Mapping[str, str]) -> bool:
            return row["kind"] == "Book" and row["pages"] == "42"

    parse = csv_parser_for(Book)
    assert parse({"kind": " Book ", "pages": " 42 "}) == Book(42)
    assert parse({"kind": "List", "pages": " 42 "}) == Rejected(RejectionReason.FILTER)


def test_blank_cells_are_not_implicitly_missing() -> None:
    @csv_source_record(filename_pattern="Books")
    class Book:
        title: str
        author: str | None

    assert csv_parser_for(Book)({"title": "", "author": "  "}) == Book("", "")


def test_column_markers_replace_dataset_markers_including_blanks() -> None:
    @csv_source_record(filename_pattern="Books", missing={"", "unknown"})
    class Book:
        title: str = field(metadata=col("Name"))
        author: str | None
        notes: str | None = field(metadata=col(missing="N/A"))
        label: str = field(metadata=col(missing=set()))

    parse = csv_parser_for(Book)
    row = {"Name": "Book", "author": "unknown", "notes": "unknown", "label": ""}
    assert parse(row) == Book("Book", None, "unknown", "")
    assert parse({**row, "notes": "N/A"}) == Book("Book", None, None, "")

    row = {"Name": "Book", "author": "", "notes": "", "label": "unknown"}
    assert parse(row) == Book("Book", None, "", "unknown")
    assert parse({"Name": "unknown"}) == Rejected(RejectionReason.FILTER)
    assert parse({"Name": " "}) == Rejected(RejectionReason.FILTER)


def test_unregistered_classes_are_not_source_records() -> None:
    @dataclass
    class Book:
        title: str

    class DerivedRecord(ExampleRecord):
        pass

    for cls in (str, Book, DerivedRecord):
        assert not is_source_record(cls)
        with pytest.raises(TypeError, match="not a registered source record"):
            parser_for(cls)
        with pytest.raises(TypeError, match="not a registered source record"):
            filename_pattern_for(cls)


def test_csv_source_record_rejects_unsupported_types_at_decoration() -> None:
    class Book:
        price: float

    with pytest.raises(TypeError, match=r"Book\.price: unsupported field type .*float"):
        csv_source_record(filename_pattern="Books")(Book)


def test_csv_source_record_rejects_ambiguous_unions() -> None:
    class Book:
        pages: str | int | None

    with pytest.raises(TypeError, match=r"Book\.pages: unsupported field type"):
        csv_source_record(filename_pattern="Books")(Book)


def test_missing_required_fields_filter_the_row() -> None:
    @csv_source_record(filename_pattern="Books")
    class Book:
        pages: int = field(metadata=col(missing={"", "unknown"}))
        title: str = field(metadata=col(missing={"", "N/A"}))

    parse = csv_parser_for(Book)
    assert parse({"pages": " 0 ", "title": " Book "}) == Book(0, "Book")
    assert parse({"pages": "invalid", "title": "Book"}) == Rejected(
        RejectionReason.CONVERSION
    )
    for row in (
        {"pages": "10", "title": " N/A "},
        {"pages": "10", "title": "  "},
        {"pages": "unknown", "title": "Book"},
        {"pages": "", "title": "Book"},
        {"title": "Book"},
    ):
        assert parse(row) == Rejected(RejectionReason.FILTER)


def test_optional_integer_markers_are_local_to_each_field() -> None:
    @csv_source_record(filename_pattern="Books", missing="")
    class Book:
        pages: int | None = field(
            metadata=col("Page Count", missing={"unknown", "N/A"})
        )
        edition: None | int

    parse = csv_parser_for(Book)
    assert parse({"Page Count": "100", "edition": ""}) == Book(100, None)
    assert parse({"Page Count": "", "edition": "2"}) == Rejected(
        RejectionReason.CONVERSION
    )
    assert parse({"Page Count": " unknown ", "edition": "2"}) == Book(None, 2)
    assert parse({"Page Count": "N/A", "edition": "0"}) == Book(None, 0)
    result = parse({"Page Count": "100", "edition": "unknown"})
    assert result == Rejected(RejectionReason.CONVERSION)


def test_optional_datetime_preserves_offsets_and_rejects_invalid_values() -> None:
    @csv_source_record(filename_pattern="Events")
    class Event:
        created_at: datetime | None = field(metadata=col(missing="unknown"))

    parse = csv_parser_for(Event)
    timestamp = "2024-01-03T12:00:01.123456+05:30"
    event = parse({"created_at": timestamp})
    assert isinstance(event, Event)
    assert event.created_at is not None
    assert event.created_at.isoformat() == timestamp
    assert parse({"created_at": "unknown"}) == Event(None)
    assert parse({"created_at": "invalid"}) == Rejected(RejectionReason.CONVERSION)


def test_optional_str_enum_converts_by_value_and_rejects_unknown_values() -> None:
    class Format(StrEnum):
        PRINT = "Print"

    @csv_source_record(filename_pattern="Books")
    class Book:
        format: Format | None = field(metadata=col(missing="N/A"))

    parse = csv_parser_for(Book)
    book = parse({"format": "Print"})
    assert isinstance(book, Book)
    assert book.format is Format.PRINT
    assert parse({"format": "N/A"}) == Book(None)
    assert parse({"format": "PRINT"}) == Rejected(RejectionReason.CONVERSION)


def test_constructor_errors_are_not_conversion_rejections() -> None:
    @csv_source_record(filename_pattern="Books")
    class Book:
        pages: int | None

        def __post_init__(self) -> None:
            raise ValueError("invalid record")

    parse = csv_parser_for(Book)
    with pytest.raises(ValueError, match="invalid record"):
        parse({"pages": "100"})


def test_parser_for_ignores_fields_excluded_from_init() -> None:
    @csv_source_record(filename_pattern="Books")
    class Book:
        title: str
        pages: int = field(init=False, default=0)

    parse = csv_parser_for(Book)
    assert parse({"title": "Example", "pages": "42"}) == Book("Example")
