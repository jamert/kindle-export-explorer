"""
Source record descriptions and parsers definitions for used datasets.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Self, cast

from .parser import ColumnNaming, Rejected, RejectionReason, col, source_record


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


@source_record(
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


@source_record(
    filename_pattern="CustomerAuthorNameRelationship",
    column_naming=ColumnNaming.CAPITALIZED,
)
class CustomerAuthorNameRelationshipSourceRecord:
    asin: ASIN = field(metadata=col("ASIN"))
    author_name: str


@source_record(filename_pattern="CustomerAuthorIdRelationship")
class CustomerAuthorIdRelationshipSourceRecord:
    asin: ASIN = field(metadata=col("ASIN"))
    author_asin: AuthorASIN = field(metadata=col("Author ID"))


@source_record(
    filename_pattern="BookRelation",
    column_naming=ColumnNaming.CAPITALIZED,
    missing="Not Available",
)
class BookRelationSourceRecord:
    asin: ASIN = field(metadata=col("ASIN"))
    product_name: str


@source_record(
    filename_pattern="CustomerGenres",
    column_naming=ColumnNaming.CAPITALIZED,
)
class CustomerGenresSourceRecord:
    asin: ASIN = field(metadata=col("ASIN"))
    genre: str


@source_record(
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


@source_record(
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


class _MissingValue(Exception):
    """A required JSON value is absent or null."""


def required[T](value: object, convert: Callable[[str], T]) -> T:
    """Convert a required JSON string without treating empty strings as missing."""
    if value is None:
        raise _MissingValue
    if not isinstance(value, str):
        raise TypeError("expected a JSON string")
    return convert(value)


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
            raise _MissingValue
        if not isinstance(raw_resource, dict):
            raise TypeError("expected a resource object")
        resource = cast(dict[str, object], raw_resource)

        # Personal documents without an ASIN are reconstructed from DocumentMetadata.
        asin = required(resource.get("ASIN"), ASIN)
        resource_type = required(resource.get("resourceType"), ResourceType)
        product_name = required(resource.get("Product Name"), str)

        # NOTE: data-based assumption that record always have at least one 'Download' right
        rights = source.get("rights")
        if rights is None:
            raise _MissingValue
        if not isinstance(rights, list):
            raise TypeError("expected a list of rights")
        for right in cast(list[object], rights):  # always non-empty in practice
            if not isinstance(right, dict):
                raise TypeError("expected a right object")
            download_right = cast(dict[str, object], right)
            if download_right.get("rightType") == "Download":
                break
        else:
            raise _MissingValue

        acquired_date = required(
            download_right.get("acquiredDate"), datetime.fromisoformat
        )
        raw_origin = download_right.get("origin")
        if raw_origin is None:
            raise _MissingValue
        if not isinstance(raw_origin, dict):
            raise TypeError("expected an origin object")
        origin = cast(dict[str, object], raw_origin)
        origin_type = required(origin.get("originType"), OriginType)
    except _MissingValue:
        return Rejected(RejectionReason.FILTER)
    except TypeError, ValueError:
        return Rejected(RejectionReason.CONVERSION)

    content_download_start_date = _parse_content_download_start_date(
        download_right.get("consumptions")
    )
    if isinstance(content_download_start_date, Rejected):
        return content_download_start_date

    return DigitalContentOwnershipSourceRecord(
        resource_asin=asin,
        resource_type=resource_type,
        resource_product_name=product_name,
        rights_acquired_date=acquired_date,
        rights_origin_type=origin_type,
        content_download_start_date=content_download_start_date,
    )


def _parse_content_download_start_date(
    consumptions: object,
) -> datetime | None | Rejected:
    """Read the first Content consumption, even if it has no start date."""
    if consumptions is None:
        return None
    if not isinstance(consumptions, list):
        return Rejected(RejectionReason.CONVERSION)
    for item in cast(list[object], consumptions):
        if not isinstance(item, dict):
            return Rejected(RejectionReason.CONVERSION)
        consumption = cast(dict[str, object], item)
        if consumption.get("resourceItemType") != "Content":
            continue
        start_date = consumption.get("startDate")
        if start_date is None:
            return None
        if not isinstance(start_date, str):
            return Rejected(RejectionReason.CONVERSION)
        try:
            return datetime.fromisoformat(start_date)
        except ValueError:
            return Rejected(RejectionReason.CONVERSION)
    return None
