from dataclasses import dataclass, field

from kindle_export_explorer.parser import col, parser_for


@dataclass
class ExampleRecord:
    book_title: str
    identifier: str = field(metadata=col("ID"))
    notes: str


def test_parser_for_maps_missing_cells_to_empty_strings() -> None:
    parse = parser_for(ExampleRecord)
    assert parse({"Book Title": " Title ", "ID": ""}) == ExampleRecord("Title", "", "")
    assert parse({"ID": " 42 ", "Notes": None}) == ExampleRecord("", "42", "")
