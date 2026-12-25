"""
Source record descriptions and parsers definitions for used datasets.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import ClassVar

from .parser import col, parser_for


class OwnershipType(StrEnum):
    ITEM_OWNER = "Item Owner"
    SAMPLE_OWNER = "Sample Owner"


@dataclass(frozen=True, slots=True)
class CustomerRelationshipIndexSourceRecord:
    MISSING: ClassVar[str] = "Not Available"

    @staticmethod
    def __prefilter__(row: Mapping[str, str]) -> bool:
        return (
            row.get("Resource Type") == "ITEM"
            and row.get("Ownership Type") in OwnershipType
        )

    asin: str = field(metadata=col("ASIN"))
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
