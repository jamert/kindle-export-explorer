"""
Source record descriptions and parsers definitions for used datasets.
"""

from dataclasses import dataclass, field

from .parser import col, parser_for


@dataclass(frozen=True, slots=True)
class CustomerRelationshipIndexSourceRecord:
    asin: str = field(metadata=col("ASIN"))
    product_name: str
    resource_type: str
    ownership_type: str
    sortable_title: str
    sortable_author_name: str
    marketplace: str
    series_title: str
    position_in_collection: int | None = field(metadata=col(missing="Not Available"))

    def is_owned_item(self) -> bool:
        return self.resource_type == "ITEM" and self.ownership_type in {
            "Item Owner",
            "Sample Owner",
        }

    def is_sample(self) -> bool:
        return self.ownership_type == "Sample Owner"


parse_cri = parser_for(CustomerRelationshipIndexSourceRecord)
