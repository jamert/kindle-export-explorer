from dataclasses import dataclass, field

from kindle_export_explorer.parser import col, parser_for


@dataclass
class ExampleRecord:
    book_title: str
    identifier: str = field(metadata=col("ID"))
    notes: str | None


def test_parser_for_preserves_empty_and_missing_cells() -> None:
    parse = parser_for(ExampleRecord)
    record = parse({"Book Title": " Title ", "ID": ""})
    assert record == ExampleRecord("Title", "", None)
