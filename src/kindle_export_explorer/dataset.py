"""
Source record descriptions and parsers definitions for used datasets.
"""

from dataclasses import dataclass, field

from .parser import col, parser_for


@dataclass(frozen=True, slots=True)
class CustomerRelationshipIndexSourceRecord:
    asin: str = field(metadata=col("ASIN", missing="Not Available"))
    product_name: str = field(metadata=col(missing="Not Available"))
    resource_type: str = field(metadata=col(missing="Not Available"))
    ownership_type: str
    sortable_title: str | None = field(metadata=col(missing="Not Available"))
    sortable_author_name: str | None = field(metadata=col(missing="Not Available"))
    marketplace: str
    series_title: str | None = field(metadata=col(missing="Not Available"))
    position_in_collection: int | None = field(metadata=col(missing="Not Available"))

    def is_owned_item(self) -> bool:
        return self.resource_type == "ITEM" and self.ownership_type in {
            "Item Owner",
            "Sample Owner",
        }

    def is_sample(self) -> bool:
        return self.ownership_type == "Sample Owner"


parse_cri = parser_for(CustomerRelationshipIndexSourceRecord)
