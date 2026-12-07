"""
Source record descriptions and parsers definitions for used datasets.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from .parser import field


def clean(value: object) -> str:
    text = "" if value is None else str(value).strip()
    missing = ("not available", "not applicable", "null", "none")
    return "" if text.casefold() in missing else text


@dataclass(frozen=True, slots=True)
class CustomerRelationshipIndexSourceRecord:
    asin: str
    product_name: str
    resource_type: str
    ownership_type: str
    sortable_title: str
    sortable_author_name: str
    marketplace: str
    series_title: str
    position_in_collection: str

    def is_owned_item(self) -> bool:
        return self.resource_type == "ITEM" and self.ownership_type in {
            "Item Owner",
            "Sample Owner",
        }

    def is_sample(self) -> bool:
        return self.ownership_type == "Sample Owner"


def parse_cri(row: Mapping[str, object]) -> CustomerRelationshipIndexSourceRecord:
    text = field(row, clean)
    return CustomerRelationshipIndexSourceRecord(
        asin=text("ASIN"),
        product_name=text("Product Name"),
        resource_type=text("Resource Type"),
        ownership_type=text("Ownership Type"),
        sortable_title=text("Sortable Title"),
        sortable_author_name=text("Sortable Author Name"),
        marketplace=text("Marketplace"),
        series_title=text("Series Title"),
        position_in_collection=text("Position In Collection"),
    )
