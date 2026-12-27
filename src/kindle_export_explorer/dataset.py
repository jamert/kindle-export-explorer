"""
Source record descriptions and parsers definitions for used datasets.
"""

import re
from collections.abc import Mapping
from dataclasses import field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Self

from .parser import ColumnNaming, col, source_record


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
