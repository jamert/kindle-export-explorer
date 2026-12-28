from datetime import UTC, date, datetime

import pytest

from kindle_export_explorer import books
from kindle_export_explorer.dataset import (
    ASIN,
    AuthorASIN,
    AutoMarkAsReadSourceRecord,
    BookRelationSourceRecord,
    CollectionRightsDatastoreSourceRecord,
    CustomerAuthorIdRelationshipSourceRecord,
    CustomerAuthorNameRelationshipSourceRecord,
    CustomerGenresSourceRecord,
    CustomerRelationshipIndexSourceRecord,
    DeviceReadingSessionSourceRecord,
    DigitalContentOwnershipSourceRecord,
    DocumentMetadataSourceRecord,
    OriginType,
    OwnershipType,
    ReadingActionContainerSourceRecord,
    ReadingAnnotationType,
    ReadingInsightsSessionSourceRecord,
    ResourceType,
    TitleCompletionSourceRecord,
    WhispersyncSourceRecord,
)
from kindle_export_explorer.parser import Rejected, RejectionReason
from tests.parser_helpers import csv_parser_for, json_parser_for

parse_cri = csv_parser_for(CustomerRelationshipIndexSourceRecord)
parse_digital_content_ownership = json_parser_for(DigitalContentOwnershipSourceRecord)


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
    parse = csv_parser_for(CustomerAuthorNameRelationshipSourceRecord)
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
    parse = csv_parser_for(CustomerAuthorNameRelationshipSourceRecord)
    result = parse({"ASIN": "WRONG", "Author Name": "Writer"})
    assert result == Rejected(RejectionReason.CONVERSION)


def test_parse_author_id_relationship_maps_and_validates_ids() -> None:
    parse = csv_parser_for(CustomerAuthorIdRelationshipSourceRecord)
    record = parse({"ASIN": " 0151003696 ", "Author ID": " AUTHOR0001 "})
    assert isinstance(record, CustomerAuthorIdRelationshipSourceRecord)
    assert type(record.asin) is ASIN
    assert record.asin == "0151003696"
    assert isinstance(record.author_asin, AuthorASIN)
    assert record.author_asin == "AUTHOR0001"


@pytest.mark.parametrize("author_id", ["", "AUTHOR-001"])
def test_parse_author_id_relationship_rejects_bad_author_ids(author_id: str) -> None:
    parse = csv_parser_for(CustomerAuthorIdRelationshipSourceRecord)
    result = parse({"ASIN": "BOOK000001", "Author ID": author_id})
    assert result == Rejected(RejectionReason.CONVERSION)


def test_parse_book_relation_uses_only_asin_and_product_name() -> None:
    parse = csv_parser_for(BookRelationSourceRecord)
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
    parse = csv_parser_for(BookRelationSourceRecord)
    result = parse({"ASIN": "BOOK000001", "Product Name": " Not Available "})
    assert result == Rejected(RejectionReason.FILTER)


def test_parse_customer_genres_maps_and_normalizes_cells() -> None:
    parse = csv_parser_for(CustomerGenresSourceRecord)
    record = parse(
        {"ASIN": " BOOK000001 ", "Genre": " Science & Math ", "Product Name": "A Book"}
    )
    assert isinstance(record, CustomerGenresSourceRecord)
    assert isinstance(record.asin, ASIN)
    assert record.asin == "BOOK000001"
    assert record.genre == "Science & Math"


def test_parse_document_metadata_maps_pascal_case_columns() -> None:
    parse = csv_parser_for(DocumentMetadataSourceRecord)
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
    parse = csv_parser_for(CollectionRightsDatastoreSourceRecord)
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
    parse = csv_parser_for(CollectionRightsDatastoreSourceRecord)
    result = parse({"record-type": record_type, "item-ASIN": item_asin})
    assert result == Rejected(RejectionReason.FILTER)


def test_device_reading_session_preserves_zero_duration_and_page_flips() -> None:
    parse = csv_parser_for(DeviceReadingSessionSourceRecord)
    record = parse(
        {
            "ASIN": "BOOK000001",
            "start_timestamp": "2024-01-01T10:00:00Z",
            "end_timestamp": "2024-01-01T10:00:04Z",
            "content_type": "E-Book Sample",
            "total_reading_millis": "0",
            "number_of_page_flips": "0",
        }
    )
    assert record == DeviceReadingSessionSourceRecord(
        asin=ASIN("BOOK000001"),
        start=datetime(2024, 1, 1, 10, tzinfo=UTC),
        end=datetime(2024, 1, 1, 10, 0, 4, tzinfo=UTC),
        content_type="E-Book Sample",
        total_reading_millis=0,
        number_of_page_flips=0,
    )


@pytest.mark.parametrize(
    ("content_type", "start", "millis", "flips"),
    [
        ("Personal Letter", "2024-01-01T10:00:00Z", "300000", "12"),
        ("E-Book", "Not Available", "", ""),
    ],
)
def test_device_reading_session_filters_unsupported_or_incomplete_rows(
    content_type: str, start: str, millis: str, flips: str
) -> None:
    parse = csv_parser_for(DeviceReadingSessionSourceRecord)
    record = parse(
        {
            "ASIN": "BOOK000001",
            "start_timestamp": start,
            "end_timestamp": "2024-01-01T10:05:00Z",
            "content_type": content_type,
            "total_reading_millis": millis,
            "number_of_page_flips": flips,
        }
    )
    assert record == Rejected(RejectionReason.FILTER)


@pytest.fixture
def whispersync_row() -> dict[str, str]:
    return {
        "ASIN": "BOOK000001",
        "Non ASIN": "Not Available",
        "Annotation Type": "kindle.most_recent_read",
        "ContentType": "EBOK",
        "Creation Date": "2024-01-01T10:00:00Z",
        "Customer modified date on device": "2024-01-02T10:05:00Z",
        "LastUpdatedDate": "2024-01-02T10:05:02Z",
        "Is Deleted": "No",
    }


def test_whispersync_keeps_deleted_reading_history(
    whispersync_row: dict[str, str],
) -> None:
    parse = csv_parser_for(WhispersyncSourceRecord)
    record = parse({**whispersync_row, "Is Deleted": "Yes"})
    assert record == WhispersyncSourceRecord(
        asin=ASIN("BOOK000001"),
        non_asin=None,
        annotation_type=ReadingAnnotationType.MOST_RECENT_READ,
        content_type="EBOK",
        creation_date=datetime(2024, 1, 1, 10, tzinfo=UTC),
        customer_modified_date=datetime(2024, 1, 2, 10, 5, tzinfo=UTC),
        last_updated_date=datetime(2024, 1, 2, 10, 5, 2, tzinfo=UTC),
    )


def test_whispersync_accepts_personal_document_ids(
    whispersync_row: dict[str, str],
) -> None:
    parse = csv_parser_for(WhispersyncSourceRecord)
    record = parse(
        {
            **whispersync_row,
            "ASIN": "Not Available",
            "Non ASIN": "DOC-ID",
            "ContentType": "PDOC",
            "Annotation Type": "kindle.last_read",
        }
    )
    assert isinstance(record, WhispersyncSourceRecord)
    assert record.asin is None
    assert record.non_asin == "DOC-ID"
    assert record.annotation_type is ReadingAnnotationType.LAST_READ


@pytest.mark.parametrize(
    "overrides",
    [
        {"Annotation Type": "kindle.continuous_read"},
        {"Annotation Type": "kindle.highlight"},
        {"ASIN": "Not Available", "Non ASIN": "unmatched-uuid", "ContentType": "EBOK"},
        {"ASIN": "Not Available", "Non ASIN": "unmatched-uuid", "ContentType": "PSNL"},
        {"ASIN": "Not Available", "ContentType": "PDOC"},
    ],
)
def test_whispersync_filters_unrelated_or_unidentified_rows(
    whispersync_row: dict[str, str], overrides: dict[str, str]
) -> None:
    parse = csv_parser_for(WhispersyncSourceRecord)
    assert parse({**whispersync_row, **overrides}) == Rejected(RejectionReason.FILTER)


def test_whispersync_rejects_malformed_asin(whispersync_row: dict[str, str]) -> None:
    parse = csv_parser_for(WhispersyncSourceRecord)
    assert parse({**whispersync_row, "ASIN": "SHORT"}) == Rejected(
        RejectionReason.CONVERSION
    )


def test_reading_action_container_maps_creation_and_missing_display_end() -> None:
    parse = csv_parser_for(ReadingActionContainerSourceRecord)
    record = parse(
        {
            "ASIN": "BOOK000001",
            "created_timestamp": "2024-01-01T10:05:03Z",
            "display_start": "2024-01-01T10:05:00Z",
            "display_end": "1970-01-01T00:00:00Z",
            "reading_action_display": "About this book BSE",
            "entry_point": "Open the book",
        }
    )
    assert record == ReadingActionContainerSourceRecord(
        asin=ASIN("BOOK000001"),
        created_at=datetime(2024, 1, 1, 10, 5, 3, tzinfo=UTC),
        display_start=datetime(2024, 1, 1, 10, 5, tzinfo=UTC),
        display_end=None,
        reading_action_display="About this book BSE",
        entry_point="Open the book",
    )


def test_reading_action_container_filters_unavailable_asin() -> None:
    parse = csv_parser_for(ReadingActionContainerSourceRecord)
    assert parse({"ASIN": "Not Available"}) == Rejected(RejectionReason.FILTER)


def test_reading_insights_session_preserves_zero_duration_and_fractional_seconds() -> (
    None
):
    parse = csv_parser_for(ReadingInsightsSessionSourceRecord)
    record = parse(
        {
            "ASIN": "BOOK000001",
            "start_time": "2024-01-01T10:00:00.500Z",
            "end_time": "2024-01-01T10:00:00.500Z",
            "total_reading_milliseconds": "0",
        }
    )
    timestamp = datetime(2024, 1, 1, 10, 0, 0, 500000, tzinfo=UTC)
    assert record == ReadingInsightsSessionSourceRecord(
        asin=ASIN("BOOK000001"),
        start=timestamp,
        end=timestamp,
        total_reading_millis=0,
    )


def test_reading_insights_session_filters_unavailable_asin() -> None:
    parse = csv_parser_for(ReadingInsightsSessionSourceRecord)
    assert parse({"ASIN": "Not Available"}) == Rejected(RejectionReason.FILTER)


def test_auto_mark_as_read_maps_active_asin_and_creation_timestamp() -> None:
    parse = csv_parser_for(AutoMarkAsReadSourceRecord)
    record = parse(
        {
            "active_ASIN": "BOOK000001",
            "created_timestamp": "2024-01-01T10:05:05Z",
            "content_type": "E-Book",
        }
    )
    assert record == AutoMarkAsReadSourceRecord(
        asin=ASIN("BOOK000001"),
        created_at=datetime(2024, 1, 1, 10, 5, 5, tzinfo=UTC),
        content_type="E-Book",
    )


def test_title_completion_splits_only_the_first_two_underscores() -> None:
    parse = csv_parser_for(TitleCompletionSourceRecord)
    record = parse({"asin_date_and_content_type": " BOOK000001_2024-01-01_TEST_TYPE "})
    assert record == TitleCompletionSourceRecord(
        asin=ASIN("BOOK000001"),
        completed_on=date(2024, 1, 1),
        completion_type="TEST_TYPE",
    )


@pytest.mark.parametrize(
    "value",
    [
        "invalid",
        "SHORT_2024-01-01_AUTOMATIC",
        "BOOK000001_2024-02-30_AUTOMATIC",
        "BOOK000001_2024-01-01_",
    ],
)
def test_title_completion_rejects_invalid_compound_values(value: str) -> None:
    parse = csv_parser_for(TitleCompletionSourceRecord)
    assert parse({"asin_date_and_content_type": value}) == Rejected(
        RejectionReason.CONVERSION
    )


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
        content_download_start_date=datetime(2024, 1, 2, 10, tzinfo=UTC),
    )


_RESOURCE = {
    "ASIN": "BOOK000001",
    "resourceType": "KindleEBook",
    "Product Name": "Book",
}
_DOWNLOAD = {
    "rightType": "Download",
    "acquiredDate": "2024-01-01T10:00:00Z",
    "origin": {"originType": "Purchase"},
}


def test_digital_ownership_preserves_blank_title_without_consumptions() -> None:
    record = parse_digital_content_ownership(
        {
            "resource": {
                **_RESOURCE,
                "resourceType": "KindleEBookSample",
                "Product Name": "",
            },
            "rights": [{**_DOWNLOAD, "origin": {"originType": "Sample"}}],
        }
    )
    assert isinstance(record, DigitalContentOwnershipSourceRecord)
    assert record.resource_type is ResourceType.KINDLE_EBOOK_SAMPLE
    assert record.content_download_start_date is None
    assert record.resource_product_name == ""
    assert record.rights_origin_type is OriginType.SAMPLE
    assert record.is_sample()


@pytest.mark.parametrize(
    "consumptions",
    [
        None,
        [],
        [{"resourceItemType": "Cover", "startDate": "2024-01-01T10:00:00Z"}],
        [{"resourceItemType": "Content", "startDate": None}],
        [
            {"resourceItemType": "Content"},
            {"resourceItemType": "Content", "startDate": "2024-01-02T10:00:00Z"},
        ],
    ],
)
def test_digital_ownership_allows_missing_download_start_date(
    consumptions: object,
) -> None:
    record = parse_digital_content_ownership(
        {"resource": _RESOURCE, "rights": [{**_DOWNLOAD, "consumptions": consumptions}]}
    )
    assert isinstance(record, DigitalContentOwnershipSourceRecord)
    assert record.content_download_start_date is None


@pytest.mark.parametrize("start_date", ["", "invalid", 123])
def test_digital_ownership_rejects_invalid_download_start_date(
    start_date: object,
) -> None:
    consumption = {"resourceItemType": "Content", "startDate": start_date}
    result = parse_digital_content_ownership(
        {
            "resource": _RESOURCE,
            "rights": [{**_DOWNLOAD, "consumptions": [consumption]}],
        }
    )
    assert result == Rejected(RejectionReason.CONVERSION)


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
            "resource": _RESOURCE,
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
    ("fields", "reason"),
    [
        ({}, RejectionReason.FILTER),
        ({"origin": None}, RejectionReason.FILTER),
        ({"origin": {}}, RejectionReason.FILTER),
        ({"origin": {"originType": None}}, RejectionReason.FILTER),
        ({"origin": "Purchase"}, RejectionReason.CONVERSION),
        ({"origin": {"originType": ""}}, RejectionReason.CONVERSION),
        ({"origin": {"originType": "Unknown"}}, RejectionReason.CONVERSION),
    ],
)
def test_digital_ownership_rejects_missing_or_invalid_origin(
    fields: dict[str, object],
    reason: RejectionReason,
) -> None:
    result = parse_digital_content_ownership(
        {
            "resource": _RESOURCE,
            "rights": [
                {
                    "rightType": "Download",
                    "acquiredDate": "2024-01-01T10:00:00Z",
                    **fields,
                }
            ],
        }
    )
    assert result == Rejected(reason)


@pytest.mark.parametrize("field", list(_RESOURCE))
def test_digital_ownership_filters_missing_resource_fields(field: str) -> None:
    resource = {key: value for key, value in _RESOURCE.items() if key != field}
    for fields in (resource, {**resource, field: None}):
        result = parse_digital_content_ownership(
            {"resource": fields, "rights": [_DOWNLOAD]}
        )
        assert result == Rejected(RejectionReason.FILTER)


@pytest.mark.parametrize(
    "fields",
    [
        {"ASIN": "INVALID"},
        {"ASIN": ""},
        {"ASIN": 123},
        {"resourceType": "Unknown"},
        {"resourceType": ""},
        {"Product Name": 123},
    ],
)
def test_digital_ownership_rejects_invalid_resource(fields: dict[str, object]) -> None:
    result = parse_digital_content_ownership(
        {"resource": {**_RESOURCE, **fields}, "rights": [_DOWNLOAD]}
    )
    assert result == Rejected(RejectionReason.CONVERSION)


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"resource": None}, RejectionReason.FILTER),
        ({"resource": "Book"}, RejectionReason.CONVERSION),
        ({"rights": None}, RejectionReason.FILTER),
        ({"rights": "Download"}, RejectionReason.CONVERSION),
        ({"rights": [123]}, RejectionReason.CONVERSION),
        ({"rights": [{**_DOWNLOAD, "consumptions": {}}]}, RejectionReason.CONVERSION),
        (
            {"rights": [{**_DOWNLOAD, "consumptions": [123]}]},
            RejectionReason.CONVERSION,
        ),
    ],
)
def test_digital_ownership_rejects_missing_or_invalid_containers(
    fields: dict[str, object], reason: RejectionReason
) -> None:
    result = parse_digital_content_ownership(
        {"resource": _RESOURCE, "rights": [_DOWNLOAD], **fields}
    )
    assert result == Rejected(reason)


def test_digital_ownership_filters_personal_documents_without_asin() -> None:
    result = parse_digital_content_ownership(
        {
            "resource": {"resourceType": "KindlePDoc", "Product Name": "Document"},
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
            "resource": _RESOURCE,
            "rights": [{"rightType": "Lending"}],
        }
    )
    assert result == Rejected(RejectionReason.FILTER)
