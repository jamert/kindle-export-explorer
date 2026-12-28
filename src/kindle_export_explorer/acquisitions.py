"""Reconstruct acquisition events from an Amazon Kindle data export."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from .books import (
    CanonicalKey,
    CanonicalKeyPredicate,
    ExportError,
    ExportFiles,
)
from .dataset import (
    CustomerRelationshipIndexSourceRecord,
    DigitalContentOwnershipSourceRecord,
    DocumentMetadataSourceRecord,
    OriginType,
)

# Canonical acquisition model


class AcquisitionEventType(StrEnum):
    SAMPLE_ACQUIRED = "sample_acquired"
    KINDLE_PURCHASED = "kindle_purchased"
    KINDLE_DEFAULT_ACQUIRED = "kindle_default_acquired"
    PRINT_ACQUIRED = "print_acquired"
    DOCUMENT_CREATED = "document_created"


@dataclass(frozen=True)
class AcquisitionEvent:
    type: AcquisitionEventType
    timestamp: datetime


@dataclass(frozen=True)
class BookAcquisition:
    key: CanonicalKey
    events: list[AcquisitionEvent]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "events",
            sorted(
                self.events,
                key=lambda event: (event.timestamp, event.type.value),
            ),
        )

    @property
    def acquired_sample(self) -> datetime | None:
        return self._first_timestamp(AcquisitionEventType.SAMPLE_ACQUIRED)

    @property
    def acquired_book(self) -> datetime | None:
        return self._first_timestamp(
            AcquisitionEventType.KINDLE_PURCHASED,
            AcquisitionEventType.KINDLE_DEFAULT_ACQUIRED,
            AcquisitionEventType.PRINT_ACQUIRED,
            AcquisitionEventType.DOCUMENT_CREATED,
        )

    def _first_timestamp(
        self,
        *event_types: AcquisitionEventType,
    ) -> datetime | None:
        return next(
            (event.timestamp for event in self.events if event.type in event_types),
            None,
        )


# Public reconstruction pipeline


def reconstruct_acquisitions(
    root: Path,
    *,
    predicate: CanonicalKeyPredicate | None = None,
) -> list[BookAcquisition]:
    """Return timelines selected by a predicate applied while rows are read."""
    root = root.expanduser()
    files = ExportFiles(root)
    if not any(
        files.source(record_type)
        for record_type in (
            DigitalContentOwnershipSourceRecord,
            CustomerRelationshipIndexSourceRecord,
            DocumentMetadataSourceRecord,
        )
    ):
        raise ExportError(f"no recognized Kindle export files found in {root}")

    catalog = AcquisitionCatalog(predicate or _accept_key)
    # Collect digital ownership before deciding which relationships imply print.
    for ownership in files.records(DigitalContentOwnershipSourceRecord):
        catalog.add_digital(ownership)
    for relationship in files.records(CustomerRelationshipIndexSourceRecord):
        catalog.add_print(relationship)
    for document in files.records(DocumentMetadataSourceRecord):
        catalog.add_document(document)

    return sorted(catalog.acquisitions(), key=lambda acquisition: str(acquisition.key))


def _accept_key(key: CanonicalKey) -> bool:
    return True


_ORIGIN_EVENT_TYPES = {
    OriginType.SAMPLE: AcquisitionEventType.SAMPLE_ACQUIRED,
    OriginType.PURCHASE: AcquisitionEventType.KINDLE_PURCHASED,
    OriginType.KINDLE_DICTIONARY: AcquisitionEventType.KINDLE_DEFAULT_ACQUIRED,
    OriginType.KINDLE_USER_GUIDE: AcquisitionEventType.KINDLE_DEFAULT_ACQUIRED,
}


class AcquisitionCatalog:
    """Keep distinct digital events and the earliest print or document event."""

    def __init__(self, predicate: CanonicalKeyPredicate) -> None:
        self._predicate = predicate
        self._digital: dict[CanonicalKey, set[AcquisitionEvent]] = {}
        self._earliest: dict[CanonicalKey, AcquisitionEvent] = {}

    def add_digital(self, record: DigitalContentOwnershipSourceRecord) -> None:
        key = CanonicalKey(asin=record.resource_asin)
        if not self._predicate(key):
            return
        # Digital ownership rules out print even if the origin has no event type.
        events = self._digital.setdefault(key, set())
        event_type = _ORIGIN_EVENT_TYPES.get(record.rights_origin_type)
        if event_type is not None:
            events.add(AcquisitionEvent(event_type, record.rights_acquired_date))

    def add_print(self, record: CustomerRelationshipIndexSourceRecord) -> None:
        key = CanonicalKey(asin=record.asin)
        if record.is_sample() or key in self._digital or not self._predicate(key):
            return
        self._keep_earliest(
            key,
            AcquisitionEvent(
                AcquisitionEventType.PRINT_ACQUIRED, record.relationship_creation_date
            ),
        )

    def add_document(self, record: DocumentMetadataSourceRecord) -> None:
        key = CanonicalKey(document_id=record.document_id)
        if not record.document_id or not self._predicate(key):
            return
        self._keep_earliest(
            key,
            AcquisitionEvent(
                AcquisitionEventType.DOCUMENT_CREATED, record.entry_creation_date
            ),
        )

    def acquisitions(self) -> Iterator[BookAcquisition]:
        for key, events in self._digital.items():
            if events:
                yield BookAcquisition(key, list(events))
        for key, event in self._earliest.items():
            yield BookAcquisition(key, [event])

    def _keep_earliest(self, key: CanonicalKey, event: AcquisitionEvent) -> None:
        existing = self._earliest.get(key)
        if existing is None or event.timestamp < existing.timestamp:
            self._earliest[key] = event
