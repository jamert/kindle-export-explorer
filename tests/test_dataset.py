from datetime import UTC, datetime

import pytest

from kindle_export_explorer import books
from kindle_export_explorer.dataset import (
    ASIN,
    AuthorASIN,
    BookRelationSourceRecord,
    CollectionRightsDatastoreSourceRecord,
    CustomerAuthorIdRelationshipSourceRecord,
    CustomerAuthorNameRelationshipSourceRecord,
    CustomerGenresSourceRecord,
    CustomerRelationshipIndexSourceRecord,
    DigitalContentOwnershipSourceRecord,
    DocumentMetadataSourceRecord,
    OriginType,
    OwnershipType,
    ResourceType,
    parse_digital_content_ownership,
)
from kindle_export_explorer.parser import Rejected, RejectionReason, parser_for

parse_cri = parser_for(CustomerRelationshipIndexSourceRecord)


def test_parse_relationship_index_maps_and_normalizes_cells() -> None:
    record = parse_cri(
        {
            "ASIN": " BOOK000001 ",
            "Product Name": " Book ",
            "Resource Type": " ITEM ",
            "Ownership Type": " Sample Owner ",
            "Created At": "ignored",
            "Relationship Creation Date": " 2024-01-02T09:30:00Z ",
            "Sortable Title": "Book, The",
            "Sortable Author Name": "Writer, A",
            "Marketplace": " amazon.com ",
            "Series Title": " Series SERIES0001 ",
            "Position In Collection": " 2 ",
        }
    )
    assert (
        books.CustomerRelationshipIndexSourceRecord
        is CustomerRelationshipIndexSourceRecord
    )
    assert isinstance(record, CustomerRelationshipIndexSourceRecord)
    assert record == CustomerRelationshipIndexSourceRecord(
        asin=ASIN("BOOK000001"),
        product_name="Book",
        ownership_type=OwnershipType.SAMPLE_OWNER,
        relationship_creation_date=datetime(2024, 1, 2, 9, 30, tzinfo=UTC),
        sortable_title="Book, The",
        sortable_author_name="Writer, A",
        marketplace="amazon.com",
        series_title="Series SERIES0001",
        position_in_collection=2,
    )
    assert isinstance(record.asin, ASIN)
    assert record.ownership_type is OwnershipType.SAMPLE_OWNER
    assert record.is_sample()


_ITEM = {
    "ASIN": "BOOK000001",
    "Product Name": "Book",
    "Resource Type": "ITEM",
    "Ownership Type": "Item Owner",
    "Relationship Creation Date": "2024-01-02T09:30:00Z",
    "Marketplace": "amazon.com",
}


def test_asin_preserves_leading_zeros() -> None:
    assert ASIN("0151003696") == "0151003696"


@pytest.mark.parametrize(
    "value", ["", "BOOK00001", "BOOK0000001", "book000001", "BOOK00000-"]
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
    parse = parser_for(CustomerAuthorNameRelationshipSourceRecord)
    record = parse(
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


def test_parse_author_name_relationship_rejects_invalid_book_asin() -> None:
    parse = parser_for(CustomerAuthorNameRelationshipSourceRecord)
    result = parse({"ASIN": "WRONG", "Author Name": "Writer"})
    assert result == Rejected(RejectionReason.CONVERSION)


def test_parse_author_id_relationship_maps_and_validates_ids() -> None:
    parse = parser_for(CustomerAuthorIdRelationshipSourceRecord)
    record = parse({"ASIN": " 0151003696 ", "Author ID": " AUTHOR0001 "})
    assert isinstance(record, CustomerAuthorIdRelationshipSourceRecord)
    assert type(record.asin) is ASIN
    assert record.asin == "0151003696"
    assert isinstance(record.author_asin, AuthorASIN)
    assert record.author_asin == "AUTHOR0001"


@pytest.mark.parametrize("author_id", ["", "AUTHOR-001"])
def test_parse_author_id_relationship_rejects_bad_author_ids(author_id: str) -> None:
    parse = parser_for(CustomerAuthorIdRelationshipSourceRecord)
    result = parse({"ASIN": "BOOK000001", "Author ID": author_id})
    assert result == Rejected(RejectionReason.CONVERSION)


def test_parse_book_relation_uses_only_asin_and_product_name() -> None:
    parse = parser_for(BookRelationSourceRecord)
    record = parse(
        {
            "ASIN": " BOOK000001 ",
            "Product Name": " A Book ",
            "Creation Date": "ignored",
        }
    )
    assert isinstance(record, BookRelationSourceRecord)
    assert isinstance(record.asin, ASIN)
    assert record.asin == "BOOK000001"
    assert record.product_name == "A Book"


def test_parse_book_relation_filters_unavailable_titles() -> None:
    parse = parser_for(BookRelationSourceRecord)
    result = parse({"ASIN": "BOOK000001", "Product Name": " Not Available "})
    assert result == Rejected(RejectionReason.FILTER)


def test_parse_customer_genres_maps_and_normalizes_cells() -> None:
    parse = parser_for(CustomerGenresSourceRecord)
    record = parse(
        {"ASIN": " BOOK000001 ", "Genre": " Science & Math ", "Product Name": "A Book"}
    )
    assert isinstance(record, CustomerGenresSourceRecord)
    assert isinstance(record.asin, ASIN)
    assert record.asin == "BOOK000001"
    assert record.genre == "Science & Math"


def test_parse_document_metadata_maps_pascal_case_columns() -> None:
    parse = parser_for(DocumentMetadataSourceRecord)
    record = parse(
        {
            "DocumentId": " DOC-123 ",
            "Title": " My Document ",
            "DocumentProvider": " Amazon Cloud Drive ",
            "Filename": " docs/My Document.pdf ",
            "EntryCreationDate": " 2024-01-02T09:30:00.505Z ",
        }
    )
    assert isinstance(record, DocumentMetadataSourceRecord)
    assert record == DocumentMetadataSourceRecord(
        document_id="DOC-123",
        title="My Document",
        document_provider="Amazon Cloud Drive",
        filename="docs/My Document.pdf",
        entry_creation_date=datetime(2024, 1, 2, 9, 30, 0, 505000, tzinfo=UTC),
    )
    assert not record.is_default()


def test_parse_collection_rights_datastore_book_item() -> None:
    parse = parser_for(CollectionRightsDatastoreSourceRecord)
    record = parse(
        {
            "record-type": "Item",
            "item-ASIN": "BOOK000001",
            "item-product-name": "Book",
            "item-position-in-series": "0",
            "series-ASIN": "SERIES0001",
            "series-product-name": "Series",
        }
    )
    assert isinstance(record, CollectionRightsDatastoreSourceRecord)
    assert isinstance(record.item_asin, ASIN)
    assert isinstance(record.series_asin, ASIN)
    assert record == CollectionRightsDatastoreSourceRecord(
        item_asin=ASIN("BOOK000001"),
        item_product_name="Book",
        item_position_in_series=0,
        series_asin=ASIN("SERIES0001"),
        series_product_name="Series",
    )


@pytest.mark.parametrize(
    ("record_type", "item_asin"),
    [("Series", "Not Applicable"), ("Item", "urn:collection:1:asin-SERIES0001")],
)
def test_collection_rights_datastore_filters_series(
    record_type: str, item_asin: str
) -> None:
    parse = parser_for(CollectionRightsDatastoreSourceRecord)
    result = parse({"record-type": record_type, "item-ASIN": item_asin})
    assert result == Rejected(RejectionReason.FILTER)


def test_digital_ownership_uses_first_download_and_first_content_consumption() -> None:
    record = parse_digital_content_ownership(
        {
            "resource": {
                "ASIN": "BOOK000001",
                "resourceType": "KindleEBook",
                "Product Name": "Book",
            },
            "rights": [
                {"rightType": "Lending"},
                {
                    "rightType": "Download",
                    "acquiredDate": "2024-01-01T10:00:00.123Z",
                    "origin": {"originType": "Purchase"},
                    "consumptions": [
                        {"resourceItemType": "Cover"},
                        {
                            "resourceItemType": "Content",
                            "startDate": "2024-01-02T10:00:00Z",
                        },
                        {
                            "resourceItemType": "Content",
                            "startDate": "2024-01-03T10:00:00Z",
                        },
                    ],
                },
                {
                    "rightType": "Download",
                    "acquiredDate": "2024-01-04T10:00:00Z",
                    "origin": {"originType": "Sample"},
                },
            ],
        }
    )
    assert isinstance(record, DigitalContentOwnershipSourceRecord)
    assert isinstance(record.resource_asin, ASIN)
    assert record.resource_type is ResourceType.KINDLE_EBOOK
    assert record.rights_origin_type is OriginType.PURCHASE
    assert record == DigitalContentOwnershipSourceRecord(
        resource_asin=ASIN("BOOK000001"),
        resource_type=ResourceType.KINDLE_EBOOK,
        resource_product_name="Book",
        rights_acquired_date=datetime(2024, 1, 1, 10, 0, 0, 123000, tzinfo=UTC),
        rights_origin_type=OriginType.PURCHASE,
        content_download_start_date="2024-01-02T10:00:00Z",
    )


def test_digital_ownership_without_consumptions_preserves_defaults() -> None:
    record = parse_digital_content_ownership(
        {
            "resource": {"ASIN": "BOOK000001", "resourceType": "KindleEBookSample"},
            "rights": [
                {
                    "rightType": "Download",
                    "acquiredDate": "2024-01-01T10:00:00Z",
                    "origin": {"originType": "Sample"},
                }
            ],
        }
    )
    assert isinstance(record, DigitalContentOwnershipSourceRecord)
    assert record.resource_type is ResourceType.KINDLE_EBOOK_SAMPLE
    assert record.content_download_start_date is None
    assert record.resource_product_name == ""
    assert record.rights_origin_type is OriginType.SAMPLE
    assert record.is_sample()


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({}, RejectionReason.FILTER),
        ({"acquiredDate": None}, RejectionReason.FILTER),
        ({"acquiredDate": ""}, RejectionReason.CONVERSION),
        ({"acquiredDate": "invalid"}, RejectionReason.CONVERSION),
        ({"acquiredDate": 123}, RejectionReason.CONVERSION),
    ],
)
def test_digital_ownership_rejects_missing_or_invalid_acquired_date(
    fields: dict[str, object],
    reason: RejectionReason,
) -> None:
    result = parse_digital_content_ownership(
        {
            "resource": {"ASIN": "BOOK000001", "resourceType": "KindleEBook"},
            "rights": [
                {
                    "rightType": "Download",
                    "origin": {"originType": "Purchase"},
                    **fields,
                }
            ],
        }
    )
    assert result == Rejected(reason)


@pytest.mark.parametrize(
    "fields",
    [{}, {"origin": {}}, {"origin": {"originType": "Unknown"}}],
)
def test_digital_ownership_rejects_invalid_origin(fields: dict[str, object]) -> None:
    result = parse_digital_content_ownership(
        {
            "resource": {"ASIN": "BOOK000001", "resourceType": "KindleEBook"},
            "rights": [
                {
                    "rightType": "Download",
                    "acquiredDate": "2024-01-01T10:00:00Z",
                    **fields,
                }
            ],
        }
    )
    assert result == Rejected(RejectionReason.CONVERSION)


@pytest.mark.parametrize(
    "resource",
    [
        {"ASIN": "INVALID", "resourceType": "KindleEBook"},
        {"ASIN": "BOOK000001", "resourceType": "Unknown"},
        {"ASIN": "BOOK000001"},
    ],
)
def test_digital_ownership_rejects_invalid_resource(resource: dict[str, str]) -> None:
    result = parse_digital_content_ownership(
        {
            "resource": resource,
            "rights": [
                {
                    "rightType": "Download",
                    "acquiredDate": "2024-01-01T10:00:00Z",
                    "origin": {"originType": "Purchase"},
                }
            ],
        }
    )
    assert result == Rejected(RejectionReason.CONVERSION)


def test_digital_ownership_filters_personal_documents_without_asin() -> None:
    result = parse_digital_content_ownership(
        {
            "resource": {"resourceType": "KindlePDoc"},
            "rights": [
                {
                    "rightType": "Download",
                    "acquiredDate": "2024-01-01T10:00:00Z",
                    "origin": {"originType": "PDocs"},
                }
            ],
        }
    )
    assert result == Rejected(RejectionReason.FILTER)


def test_digital_ownership_filters_records_without_download_rights() -> None:
    result = parse_digital_content_ownership(
        {
            "resource": {"ASIN": "BOOK000001", "resourceType": "KindleEBook"},
            "rights": [{"rightType": "Lending"}],
        }
    )
    assert result == Rejected(RejectionReason.FILTER)
