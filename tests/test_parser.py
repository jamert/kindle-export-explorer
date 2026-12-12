from dataclasses import dataclass, field

from kindle_export_explorer.parser import col, parser_for


@dataclass
class ExampleRecord:
    book_title: str
    identifier: str = field(metadata=col("ID"))
    notes: str


def test_parser_for_strips_strings_and_respects_column_overrides() -> None:
    parse = parser_for(ExampleRecord)
    record = parse({"Book Title": " Title ", "ID": " 42 ", "Notes": ""})
    assert record == ExampleRecord("Title", "42", "")
