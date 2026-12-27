"""
Source record descriptions and parsers definitions for used datasets.
"""

import re
from collections.abc import Mapping
from dataclasses import field
from datetime import datetime
from enum import StrEnum
from typing import Self

from .parser import ColumnNaming, col, parser_for, source_record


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
    created_at: datetime
    sortable_title: str | None
    sortable_author_name: str | None
    marketplace: str
    series_title: str | None
    position_in_collection: int | None

    def is_sample(self) -> bool:
        return self.ownership_type is OwnershipType.SAMPLE_OWNER


parse_cri = parser_for(CustomerRelationshipIndexSourceRecord)


@source_record(
    filename_pattern="CustomerAuthorNameRelationship",
    column_naming=ColumnNaming.CAPITALIZED,
    missing="",
)
class CustomerAuthorNameRelationshipSourceRecord:
    @staticmethod
    def __prefilter__(row: Mapping[str, str]) -> bool:
        return row.get("Author Name", "").casefold() not in (
            "not available",
            "not applicable",
            "null",
            "none",
        )

    asin: ASIN = field(metadata=col("ASIN"))
    author_name: str


parse_author_name_relationship = parser_for(CustomerAuthorNameRelationshipSourceRecord)


@source_record(filename_pattern="CustomerAuthorIdRelationship", missing="")
class CustomerAuthorIdRelationshipSourceRecord:
    asin: ASIN = field(metadata=col("ASIN"))
    author_asin: AuthorASIN = field(metadata=col("Author ID"))


parse_author_id_relationship = parser_for(CustomerAuthorIdRelationshipSourceRecord)


@source_record(
    filename_pattern="BookRelation",
    column_naming=ColumnNaming.CAPITALIZED,
    missing={"", "Not Available"},
)
class BookRelationSourceRecord:
    asin: ASIN = field(metadata=col("ASIN"))
    product_name: str


parse_book_relation = parser_for(BookRelationSourceRecord)
