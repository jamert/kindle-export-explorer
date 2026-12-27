from datetime import UTC, datetime

import pytest

from kindle_export_explorer import books
from kindle_export_explorer.dataset import (
    ASIN,
    CustomerAuthorNameRelationshipSourceRecord,
    CustomerRelationshipIndexSourceRecord,
    OwnershipType,
    parse_author_name_relationship,
    parse_cri,
)
from kindle_export_explorer.parser import Rejected, RejectionReason


def test_parse_relationship_index_maps_and_normalizes_cells() -> None:
    record = parse_cri(
        {
            "ASIN": " B123456789 ",
            "Product Name": " Book ",
            "Resource Type": " ITEM ",
            "Ownership Type": " Sample Owner ",
            "Created At": " 2024-01-03T12:00:01Z ",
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
    assert isinstance(record, CustomerRelationshipIndexSourceRecord)
    assert record == CustomerRelationshipIndexSourceRecord(
        asin=ASIN("B123456789"),
        product_name="Book",
        ownership_type=OwnershipType.SAMPLE_OWNER,
        created_at=datetime(2024, 1, 3, 12, 0, 1, tzinfo=UTC),
        sortable_title="Book, The",
        sortable_author_name="Writer, A",
        marketplace="amazon.com",
        series_title="Series B000000001",
        position_in_collection=2,
    )
    assert isinstance(record.asin, ASIN)
    assert record.ownership_type is OwnershipType.SAMPLE_OWNER
    assert record.is_sample()


_ITEM = {
    "ASIN": "B123456789",
    "Product Name": "Book",
    "Resource Type": "ITEM",
    "Ownership Type": "Item Owner",
    "Created At": "2024-01-03T12:00:01Z",
    "Marketplace": "amazon.com",
}


def test_asin_preserves_leading_zeros() -> None:
    assert ASIN("0151003696") == "0151003696"


@pytest.mark.parametrize(
    "value", ["", "B12345678", "B1234567890", "b123456789", "B12345678-"]
)
def test_parse_cri_rejects_invalid_asins(value: str) -> None:
    result = parse_cri({**_ITEM, "ASIN": value, "Position In Collection": "2"})
    assert result == Rejected(RejectionReason.CONVERSION)


def test_parse_cri_filters_non_items() -> None:
    result = parse_cri(
        {**_ITEM, "Resource Type": "LIST", "Position In Collection": "2"}
    )
    assert result == Rejected(RejectionReason.FILTER)


@pytest.mark.parametrize("value", ["Not Interested", "Unknown"])
def test_parse_cri_filters_unsupported_ownership_types(value: str) -> None:
    result = parse_cri(
        {**_ITEM, "Ownership Type": value, "Position In Collection": "2"}
    )
    assert result == Rejected(RejectionReason.FILTER)


def test_parse_cri_accepts_missing_sort_and_series_fields() -> None:
    record = parse_cri(
        {
            **_ITEM,
            "Sortable Title": "Not Available",
            "Sortable Author Name": "Not Available",
            "Series Title": "Not Available",
            "Position In Collection": "Not Available",
        }
    )
    assert isinstance(record, CustomerRelationshipIndexSourceRecord)
    assert record.ownership_type is OwnershipType.ITEM_OWNER
    assert not record.is_sample()
    assert record.sortable_title is None
    assert record.sortable_author_name is None
    assert record.series_title is None
    assert record.position_in_collection is None


@pytest.mark.parametrize("column", list(_ITEM))
def test_parse_cri_filters_unavailable_required_values(column: str) -> None:
    result = parse_cri(
        {**_ITEM, "Position In Collection": "Not Available", column: "Not Available"}
    )
    assert result == Rejected(RejectionReason.FILTER)


@pytest.mark.parametrize("value", ["", "Not Applicable"])
def test_parse_cri_rejects_unrecognized_position_marker(value: str) -> None:
    result = parse_cri({**_ITEM, "Position In Collection": value})
    assert result == Rejected(RejectionReason.CONVERSION)


def test_parse_author_name_relationship_maps_and_normalizes_cells() -> None:
    record = parse_author_name_relationship(
        {
            "ASIN": " 0151003696 ",
            "Author Name": " Jullien, François ",
            "Product Name": "Unused title",
        }
    )
    assert isinstance(record, CustomerAuthorNameRelationshipSourceRecord)
    assert isinstance(record.asin, ASIN)
    assert record.asin == "0151003696"
    assert record.author_name == "Jullien, François"


@pytest.mark.parametrize(
    "value", ["", " ", "NOT AVAILABLE", "Not Applicable", "Null", "none"]
)
def test_parse_author_name_relationship_filters_missing_names(value: str) -> None:
    result = parse_author_name_relationship(
        {"ASIN": "B123456789", "Author Name": value}
    )
    assert result == Rejected(RejectionReason.FILTER)


def test_parse_author_name_relationship_rejects_invalid_book_asin() -> None:
    result = parse_author_name_relationship({"ASIN": "WRONG", "Author Name": "Writer"})
    assert result == Rejected(RejectionReason.CONVERSION)
