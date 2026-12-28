"""Collect book-related reading records from an Amazon Kindle data export."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .books import CanonicalKey, CanonicalKeyPredicate
from .dataset import (
    AutoMarkAsReadSourceRecord,
    DeviceReadingSessionSourceRecord,
    ReadingActionContainerSourceRecord,
    ReadingAnnotationType,
    ReadingInsightsSessionSourceRecord,
    TitleCompletionSourceRecord,
    WhispersyncSourceRecord,
)
from .export import ExportError, ExportFiles

# Per-book reading record collection


@dataclass(frozen=True)
class DeviceSessionsSummary:
    start: datetime
    end: datetime
    total_reading_millis: int
    total_reading_humanized: str
    total_page_flips: int
    total_count: int


@dataclass(frozen=True)
class WhispersyncRecordSummary:
    start: datetime | None
    end: datetime | None
    dates_unique: int


@dataclass
class BookReading:
    key: CanonicalKey
    device_sessions: list[DeviceReadingSessionSourceRecord] = field(
        default_factory=lambda: [],
    )
    insights_sessions: list[ReadingInsightsSessionSourceRecord] = field(
        default_factory=lambda: [],
    )
    whispersync_records: list[WhispersyncSourceRecord] = field(
        default_factory=lambda: [],
    )
    reading_action_containers: list[ReadingActionContainerSourceRecord] = field(
        default_factory=lambda: [],
    )
    auto_mark_as_read_records: list[AutoMarkAsReadSourceRecord] = field(
        default_factory=lambda: [],
    )
    completion_records: list[TitleCompletionSourceRecord] = field(
        default_factory=lambda: [],
    )

    @property
    def device_sessions_summary(self) -> DeviceSessionsSummary | None:
        sessions = self.device_sessions
        if not sessions:
            return None
        total_reading_millis = sum(s.total_reading_millis for s in sessions)
        return DeviceSessionsSummary(
            start=min(s.start for s in sessions),
            end=max(s.end for s in sessions),
            total_reading_millis=total_reading_millis,
            total_reading_humanized=_humanize_millis(total_reading_millis),
            total_page_flips=sum(s.number_of_page_flips for s in sessions),
            total_count=sum(s.total_reading_millis != 0 for s in sessions),
        )

    @property
    def whispersync_record_summary(self) -> WhispersyncRecordSummary:
        records = [
            record
            for record in self.whispersync_records
            if record.annotation_type is ReadingAnnotationType.MOST_RECENT_READ
        ]
        start = min((r.creation_date for r in records), default=None)
        end = max((r.customer_modified_date for r in records), default=None)
        unique_dates = {r.customer_modified_date.date() for r in records}
        if start is not None:
            unique_dates.add(start.date())
        return WhispersyncRecordSummary(
            start=start,
            end=end,
            dates_unique=len(unique_dates),
        )


# Public reconstruction pipeline


def reconstruct_reading(
    root: Path,
    *,
    predicate: CanonicalKeyPredicate | None = None,
) -> list[BookReading]:
    """Collect records selected by a predicate applied while rows are read."""
    root = root.expanduser()
    catalog = _assemble_reading_records(root, predicate or _accept_key)
    return sorted(catalog.records(), key=lambda reading: str(reading.key))


# Source record collection


class ReadingSourceCatalog:
    def __init__(self) -> None:
        self._records: dict[CanonicalKey, BookReading] = {}

    def add_device_session(self, record: DeviceReadingSessionSourceRecord) -> None:
        self._for_asin(record.asin).device_sessions.append(record)

    def add_insights_session(self, record: ReadingInsightsSessionSourceRecord) -> None:
        self._for_asin(record.asin).insights_sessions.append(record)

    def add_whispersync(
        self,
        key: CanonicalKey,
        record: WhispersyncSourceRecord,
    ) -> None:
        self._for_key(key).whispersync_records.append(record)

    def add_reading_action_container(
        self,
        record: ReadingActionContainerSourceRecord,
    ) -> None:
        self._for_asin(record.asin).reading_action_containers.append(record)

    def add_auto_mark_as_read(self, record: AutoMarkAsReadSourceRecord) -> None:
        self._for_asin(record.asin).auto_mark_as_read_records.append(record)

    def add_completion(self, record: TitleCompletionSourceRecord) -> None:
        self._for_asin(record.asin).completion_records.append(record)

    def records(self) -> Iterator[BookReading]:
        return iter(self._records.values())

    def _for_asin(self, asin: str) -> BookReading:
        return self._for_key(CanonicalKey(asin=asin))

    def _for_key(self, key: CanonicalKey) -> BookReading:
        return self._records.setdefault(key, BookReading(key=key))


# Aggregation details


def _humanize_millis(value: int) -> str:
    total_minutes = (value + 30_000) // 60_000
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours}h{minutes}m" if hours else f"{minutes}m"


# Export parsing details


def _accept_key(key: CanonicalKey) -> bool:
    return True


def _assemble_reading_records(
    root: Path,
    predicate: CanonicalKeyPredicate,
) -> ReadingSourceCatalog:
    catalog = ReadingSourceCatalog()
    files = ExportFiles(root)
    recognized = False

    recognized |= bool(files.source(DeviceReadingSessionSourceRecord))
    for record in files.records(DeviceReadingSessionSourceRecord):
        if predicate(CanonicalKey(asin=record.asin)):
            catalog.add_device_session(record)

    recognized |= bool(files.source(ReadingInsightsSessionSourceRecord))
    for record in files.records(ReadingInsightsSessionSourceRecord):
        if predicate(CanonicalKey(asin=record.asin)):
            catalog.add_insights_session(record)

    recognized |= bool(files.source(WhispersyncSourceRecord))
    for record in files.records(WhispersyncSourceRecord):
        if record.asin is not None:
            key = CanonicalKey(asin=record.asin)
        else:
            key = CanonicalKey(document_id=record.non_asin)
        if predicate(key):
            catalog.add_whispersync(key, record)

    recognized |= bool(files.source(ReadingActionContainerSourceRecord))
    for record in files.records(ReadingActionContainerSourceRecord):
        if predicate(CanonicalKey(asin=record.asin)):
            catalog.add_reading_action_container(record)

    recognized |= bool(files.source(AutoMarkAsReadSourceRecord))
    for record in files.records(AutoMarkAsReadSourceRecord):
        if predicate(CanonicalKey(asin=record.asin)):
            catalog.add_auto_mark_as_read(record)

    recognized |= bool(files.source(TitleCompletionSourceRecord))
    for record in files.records(TitleCompletionSourceRecord):
        if predicate(CanonicalKey(asin=record.asin)):
            catalog.add_completion(record)

    if not recognized:
        raise ExportError(f"no recognized Kindle reading files found in {root}")
    return catalog
