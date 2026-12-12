"""
Source record descriptions and parsers definitions for used datasets.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, fields

from .parser import col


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
    position_in_collection: str

    def is_owned_item(self) -> bool:
        return self.resource_type == "ITEM" and self.ownership_type in {
            "Item Owner",
            "Sample Owner",
        }

    def is_sample(self) -> bool:
        return self.ownership_type == "Sample Owner"


def parse_cri(row: Mapping[str, str]) -> CustomerRelationshipIndexSourceRecord:
    kwargs = {}
    for f in fields(CustomerRelationshipIndexSourceRecord):
        key_override: str | None = f.metadata.get("column")
        key = key_override or " ".join(map(str.capitalize, f.name.split("_")))
        if value := row.get(key):
            value = value.strip()
        kwargs[f.name] = value
    return CustomerRelationshipIndexSourceRecord(
        **kwargs,  # pyright: ignore[reportUnknownArgumentType]
    )
