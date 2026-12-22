"""
Source record descriptions and parsers definitions for used datasets.
"""

from dataclasses import dataclass, field
from typing import ClassVar

from .parser import col, parser_for


@dataclass(frozen=True, slots=True)
class CustomerRelationshipIndexSourceRecord:
    MISSING: ClassVar[str] = "Not Available"

    asin: str = field(metadata=col("ASIN"))
    product_name: str
    resource_type: str
    ownership_type: str
    sortable_title: str | None
    sortable_author_name: str | None
    marketplace: str
    series_title: str | None
    position_in_collection: int | None

    def is_owned_item(self) -> bool:
        return self.resource_type == "ITEM" and self.ownership_type in {
            "Item Owner",
            "Sample Owner",
        }

    def is_sample(self) -> bool:
        return self.ownership_type == "Sample Owner"


parse_cri = parser_for(CustomerRelationshipIndexSourceRecord)
