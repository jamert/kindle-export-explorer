from typing import assert_type

from kindle_export_explorer import books
from kindle_export_explorer.dataset import (
    CustomerRelationshipIndexSourceRecord,
    parse_cri,
)
from kindle_export_explorer.parser import field


def test_column_reader_converts_only_requested_cells() -> None:
    def length(value: object) -> int:
        assert isinstance(value, str)
        return len(value)

    column = field({"valid": "abc", "unused": 0}, length)
    assert assert_type(column("valid"), int) == 3


def test_parse_relationship_index_maps_and_normalizes_cells() -> None:
    record = parse_cri(
        {
            "ASIN": " B123456789 ",
            "Product Name": " Book ",
            "Resource Type": " ITEM ",
            "Ownership Type": " Sample Owner ",
            "Sortable Title": "Book, The",
            "Sortable Author Name": "Writer, A",
            "Marketplace": " amazon.com ",
            "Series Title": " Series B000000001 ",
            "Position In Collection": " 2 ",
        }
    )
    assert (
        books.CustomerRelationshipIndexSourceRecord
        is CustomerRelationshipIndexSourceRecord
    )
    assert record == CustomerRelationshipIndexSourceRecord(
        asin="B123456789",
        product_name="Book",
        resource_type="ITEM",
        ownership_type="Sample Owner",
        sortable_title="Book, The",
        sortable_author_name="Writer, A",
        marketplace="amazon.com",
        series_title="Series B000000001",
        position_in_collection="2",
    )
    assert record.is_owned_item()
    assert record.is_sample()


def test_parse_relationship_index_keeps_empty_text_for_missing_cells() -> None:
    record = parse_cri(
        {
            "ASIN": None,
            "Product Name": " NOT AVAILABLE ",
            "Sortable Title": "not applicable",
            "Sortable Author Name": "NULL",
            "Series Title": "none",
            "Position In Collection": " ",
        }
    )
    assert record == CustomerRelationshipIndexSourceRecord(*([""] * 9))
    assert not record.is_owned_item()
    assert not record.is_sample()
