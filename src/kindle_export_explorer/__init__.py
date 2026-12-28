"""Public API for Kindle export exploration and reconstruction."""

from .acquisitions import (
    AcquisitionEvent,
    AcquisitionEventType,
    BookAcquisition,
    reconstruct_acquisitions,
)
from .books import (
    Authors,
    BookCanonical,
    BookMetadata,
    CanonicalizationService,
    CanonicalKey,
    CanonicalKeyPredicate,
    DigitalOwnership,
    DocumentRecord,
    KindleBookRecord,
    PrintBookRecord,
    Series,
    reconstruct_books,
)
from .dataset import (
    AutoMarkAsReadSourceRecord,
    DeviceReadingSessionSourceRecord,
    ReadingActionContainerSourceRecord,
    ReadingInsightsSessionSourceRecord,
)
from .export import ExportError
from .reading import (
    BookReading,
    DeviceSessionsSummary,
    TitleCompletionRecord,
    WhispersyncRecord,
    WhispersyncRecordSummary,
    reconstruct_reading,
)
from .resolutions import ManualResolution, ReadStatus, ResolutionError

__all__ = [
    "AcquisitionEvent",
    "AcquisitionEventType",
    "Authors",
    "AutoMarkAsReadSourceRecord",
    "BookAcquisition",
    "BookCanonical",
    "BookMetadata",
    "BookReading",
    "CanonicalKey",
    "CanonicalKeyPredicate",
    "CanonicalizationService",
    "DeviceReadingSessionSourceRecord",
    "DeviceSessionsSummary",
    "DigitalOwnership",
    "DocumentRecord",
    "ExportError",
    "KindleBookRecord",
    "ManualResolution",
    "PrintBookRecord",
    "ReadStatus",
    "ReadingActionContainerSourceRecord",
    "ReadingInsightsSessionSourceRecord",
    "ResolutionError",
    "Series",
    "TitleCompletionRecord",
    "WhispersyncRecord",
    "WhispersyncRecordSummary",
    "reconstruct_acquisitions",
    "reconstruct_books",
    "reconstruct_reading",
]
