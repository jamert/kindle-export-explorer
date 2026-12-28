"""
Source record descriptions and parsers definitions for used datasets.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Self, cast

from .parser import (
    ColumnNaming,
    CSVParser,
    JSONParser,
    Rejected,
    RejectionReason,
    col,
    csv_source_record,
    register_source_record,
)


class ASIN(str):
    def __new__(cls, value: str) -> Self:
        if not re.fullmatch(r"[A-Z0-9]{10}", value):
            raise ValueError(f"Invalid ASIN: {value!r}")
        return super().__new__(cls, value)


class AuthorASIN(ASIN):
    """An ASIN identifying an author rather than a book."""


class OwnershipType(StrEnum):
    ITEM_OWNER = "Item Owner"
    SAMPLE_OWNER = "Sample Owner"


@csv_source_record(
    filename_pattern="CustomerRelationshipIndex",
    column_naming=ColumnNaming.CAPITALIZED,
    missing="Not Available",
)
class CustomerRelationshipIndexSourceRecord:
    @staticmethod
    def __prefilter__(row: Mapping[str, str]) -> bool:
        return (
            row.get("Resource Type") == "ITEM"
            and row.get("Ownership Type") in OwnershipType
        )

    asin: ASIN = field(metadata=col("ASIN"))
    product_name: str
    ownership_type: OwnershipType
    # Use the original ownership date for acquisitions. "Created At" can reflect
    # a later update to the ownership record, even years after purchase.
    relationship_creation_date: datetime
    sortable_title: str | None
    sortable_author_name: str | None
    marketplace: str
    series_title: str | None
    position_in_collection: int | None

    def is_sample(self) -> bool:
        return self.ownership_type is OwnershipType.SAMPLE_OWNER


@csv_source_record(
    filename_pattern="CustomerAuthorNameRelationship",
    column_naming=ColumnNaming.CAPITALIZED,
)
class CustomerAuthorNameRelationshipSourceRecord:
    asin: ASIN = field(metadata=col("ASIN"))
    author_name: str


@csv_source_record(filename_pattern="CustomerAuthorIdRelationship")
class CustomerAuthorIdRelationshipSourceRecord:
    asin: ASIN = field(metadata=col("ASIN"))
    author_asin: AuthorASIN = field(metadata=col("Author ID"))


@csv_source_record(
    filename_pattern="BookRelation",
    column_naming=ColumnNaming.CAPITALIZED,
    missing="Not Available",
)
class BookRelationSourceRecord:
    asin: ASIN = field(metadata=col("ASIN"))
    product_name: str


@csv_source_record(
    filename_pattern="CustomerGenres",
    column_naming=ColumnNaming.CAPITALIZED,
)
class CustomerGenresSourceRecord:
    asin: ASIN = field(metadata=col("ASIN"))
    genre: str


@csv_source_record(
    filename_pattern="DocumentMetadata",
    column_naming=ColumnNaming.PASCAL_CASE,
)
class DocumentMetadataSourceRecord:
    document_id: str
    title: str
    document_provider: str
    filename: str
    entry_creation_date: datetime

    def is_default(self) -> bool:
        """Identify Amazon's Cloud Drive notice without relying on an account ID."""
        filename = Path(self.filename).name.casefold()
        return (
            self.document_provider.casefold() == "amazon cloud drive"
            and filename == "notice from amazon cloud drive.docx"
        )


@csv_source_record(
    filename_pattern="CollectionRightsDatastore",
    column_naming=ColumnNaming.KEBAB_CASE,
)
class CollectionRightsDatastoreSourceRecord:
    @staticmethod
    def __prefilter__(row: Mapping[str, str]) -> bool:
        if row.get("record-type") != "Item":
            return False
        # Collection URNs identify nested series, not individual books.
        return not row.get("item-ASIN", "").startswith("urn:collection:1:asin-")

    item_asin: ASIN = field(metadata=col("item-ASIN"))
    item_product_name: str
    item_position_in_series: int
    series_asin: ASIN = field(metadata=col("series-ASIN"))
    series_product_name: str


@csv_source_record(filename_pattern="Kindle.Devices.ReadingSession")
class DeviceReadingSessionSourceRecord:
    @staticmethod
    def __prefilter__(row: Mapping[str, str]) -> bool:
        return row.get("content_type") in {"E-Book", "E-Book Sample"}

    # Drop incomplete sessions: most of their end timestamps fall within
    # complete sessions for the same book, content type and device.
    asin: ASIN = field(metadata=col("ASIN"))
    start: datetime = field(metadata=col("start_timestamp", missing="Not Available"))
    end: datetime = field(metadata=col("end_timestamp"))
    content_type: str
    total_reading_millis: int = field(metadata=col(missing=""))
    number_of_page_flips: int = field(metadata=col(missing=""))


class ReadingAnnotationType(StrEnum):
    LAST_READ = "kindle.last_read"
    MOST_RECENT_READ = "kindle.most_recent_read"


@csv_source_record(
    filename_pattern="whispersync",
    column_naming=ColumnNaming.CAPITALIZED,
)
class WhispersyncSourceRecord:
    @staticmethod
    def __prefilter__(row: Mapping[str, str]) -> bool:
        # Deleted annotations still provide historical reading evidence.
        if row.get("Annotation Type") not in ReadingAnnotationType:
            return False
        if row.get("ASIN") not in (None, "Not Available"):
            return True

        # Only PDOC non-ASIN identifiers correspond to personal documents.
        return row.get("ContentType") == "PDOC" and row.get("Non ASIN") not in (
            None,
            "",
            "Not Available",
        )

    asin: ASIN | None = field(metadata=col("ASIN", missing="Not Available"))
    non_asin: str | None = field(metadata=col("Non ASIN", missing="Not Available"))
    annotation_type: ReadingAnnotationType
    content_type: str = field(metadata=col("ContentType"))
    creation_date: datetime
    customer_modified_date: datetime = field(
        metadata=col("Customer modified date on device"),
    )
    last_updated_date: datetime = field(metadata=col("LastUpdatedDate"))


@csv_source_record(filename_pattern="ReadingActionsContainers")
class ReadingActionContainerSourceRecord:
    asin: ASIN = field(metadata=col("ASIN", missing="Not Available"))
    created_at: datetime = field(metadata=col("created_timestamp"))
    display_start: datetime
    display_end: datetime | None = field(metadata=col(missing="1970-01-01T00:00:00Z"))
    reading_action_display: str
    entry_point: str


@csv_source_record(filename_pattern="reading-insights-sessions_with_adjustments")
class ReadingInsightsSessionSourceRecord:
    asin: ASIN = field(metadata=col("ASIN", missing="Not Available"))
    start: datetime = field(metadata=col("start_time"))
    end: datetime = field(metadata=col("end_time"))
    total_reading_millis: int = field(metadata=col("total_reading_milliseconds"))


@csv_source_record(filename_pattern="autoMarkAsRead")
class AutoMarkAsReadSourceRecord:
    asin: ASIN = field(metadata=col("active_ASIN"))
    created_at: datetime = field(metadata=col("created_timestamp"))
    content_type: str


@dataclass(frozen=True, slots=True)
class TitleCompletionSourceRecord:
    asin: ASIN
    completed_on: date
    completion_type: str


def parse_title_completion(
    row: Mapping[str, str],
) -> TitleCompletionSourceRecord | Rejected:
    value = row.get("asin_date_and_content_type", "").strip()
    try:
        asin_text, date_text, completion_type = value.split("_", 2)
        asin = ASIN(asin_text)
        completed_on = date.fromisoformat(date_text)
    except ValueError:
        return Rejected(RejectionReason.CONVERSION)

    if not completion_type:
        return Rejected(RejectionReason.CONVERSION)

    return TitleCompletionSourceRecord(
        asin=asin,
        completed_on=completed_on,
        completion_type=completion_type,
    )


class ResourceType(StrEnum):
    KINDLE_EBOOK = "KindleEBook"
    KINDLE_EBOOK_SAMPLE = "KindleEBookSample"
    KINDLE_PDOC = "KindlePDoc"


class OriginType(StrEnum):
    PURCHASE = "Purchase"
    SAMPLE = "Sample"
    KINDLE_DICTIONARY = "KindleDictionary"
    KINDLE_USER_GUIDE = "KindleUserGuide"
    PDOCS = "PDocs"


@dataclass(frozen=True, slots=True)
class DigitalContentOwnershipSourceRecord:
    resource_asin: ASIN
    resource_type: ResourceType
    resource_product_name: str
    rights_acquired_date: datetime
    rights_origin_type: OriginType
    content_download_start_date: datetime | None

    def is_sample(self) -> bool:
        return (
            self.resource_type is ResourceType.KINDLE_EBOOK_SAMPLE
            or self.rights_origin_type is OriginType.SAMPLE
        )

    def is_default(self) -> bool:
        return self.rights_origin_type in (
            OriginType.KINDLE_DICTIONARY,
            OriginType.KINDLE_USER_GUIDE,
        )


def parse_digital_content_ownership(
    source: Mapping[str, object],
) -> DigitalContentOwnershipSourceRecord | Rejected:
    """
    Relevant fields:
    `resource.ASIN`
    `resource.resourceType` -> KindleEBook", "KindleEBookSample", "KindlePDoc" (personal document)
    `resource.Product Name` -> book name, repeated in other files
    `rights[].rightType` -> we only need "Download", because it has more information than corresponding "Lending"
      in my data, there was no case where I had Lending but didn't have Download
    `rights[].acquiredDate`
    `rights[].origin.originType` -> allows to separate purchases from default kindle items (and sample)
    `rights[].consumptions[].resourceItemType -> filter on "Content"; the records is optional
    `rights[].consumptions[].startDate` -> possible date when buyer engaged with the content (downloaded)
    """
    try:
        raw_resource = source.get("resource")
        if raw_resource is None:
            return Rejected(RejectionReason.FILTER)
        if not isinstance(raw_resource, dict):
            raise TypeError("expected a resource object")
        resource = cast(dict[str, object], raw_resource)

        # Personal documents without an ASIN are reconstructed from DocumentMetadata.
        asin = convert(resource.get("ASIN"), ASIN)
        resource_type = convert(resource.get("resourceType"), ResourceType)
        product_name = convert(resource.get("Product Name"), str)

        # NOTE: data-based assumption that record always have at least one 'Download' right
        download = first_matching(
            source.get("rights"), key="rightType", value="Download"
        )
        acquired_date = convert(download.get("acquiredDate"), datetime.fromisoformat)
        raw_origin = download.get("origin")
        if raw_origin is None:
            return Rejected(RejectionReason.FILTER)
        if not isinstance(raw_origin, dict):
            raise TypeError("expected an origin object")
        origin = cast(dict[str, object], raw_origin)
        origin_type = convert(origin.get("originType"), OriginType)

        content = first_matching(
            download.get("consumptions"), key="resourceItemType", value="Content"
        )
        content_download_start_date = convert(
            content.get("startDate"), datetime.fromisoformat
        )
    except TypeError, ValueError:
        return Rejected(RejectionReason.CONVERSION)

    if (
        asin is None
        or resource_type is None
        or product_name is None
        or acquired_date is None
        or origin_type is None
    ):
        return Rejected(RejectionReason.FILTER)

    return DigitalContentOwnershipSourceRecord(
        resource_asin=asin,
        resource_type=resource_type,
        resource_product_name=product_name,
        rights_acquired_date=acquired_date,
        rights_origin_type=origin_type,
        content_download_start_date=content_download_start_date,
    )


def convert[T](value: object, converter: Callable[[str], T]) -> T | None:
    """Convert a JSON string, preserving None for absent or null values."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError("expected a JSON string")
    return converter(value)


def first_matching(items: object, *, key: str, value: str) -> Mapping[str, object]:
    """Return the first matching JSON object, or an empty mapping if absent."""
    if items is None:
        return {}
    if not isinstance(items, list):
        raise TypeError("expected a JSON array")
    for item in cast(list[object], items):
        if not isinstance(item, dict):
            raise TypeError("expected a JSON object")
        candidate = cast(dict[str, object], item)
        if candidate.get(key) == value:
            return candidate
    return {}


register_source_record(
    TitleCompletionSourceRecord,
    filename_pattern="UserUniqueTitlesCompleted",
    parser=CSVParser(parse_title_completion),
)

register_source_record(
    DigitalContentOwnershipSourceRecord,
    filename_pattern="Digital.Content.Ownership",
    parser=JSONParser(parse_digital_content_ownership),
)
