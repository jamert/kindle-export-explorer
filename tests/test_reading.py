import csv
import json
from datetime import UTC, date, datetime
from pathlib import Path

from click.testing import CliRunner

from kindle_export_explorer import (
    AutoMarkAsReadSourceRecord,
    DeviceReadingSessionSourceRecord,
    ReadingActionContainerSourceRecord,
    ReadingInsightsSessionSourceRecord,
    TitleCompletionSourceRecord,
    WhispersyncSourceRecord,
    reconstruct_reading,
)
from kindle_export_explorer.cli import overview as overview_main
from kindle_export_explorer.cli import reading as reading_main


def write_csv(
    root: Path,
    relative: str,
    headers: list[str],
    rows: list[list[str]],
) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows(rows)


def test_collects_source_records_by_canonical_key(tmp_path: Path) -> None:
    ownership = tmp_path / "Digital.Content.Ownership"
    ownership.mkdir()
    (ownership / "Digital.Content.Ownership.1.json").write_text(
        json.dumps(
            {
                "resource": {
                    "ASIN": "BOOK000001",
                    "Product Name": "The Book Title",
                    "resourceType": "KindleEBook",
                },
                "rights": [
                    {
                        "rightType": "Download",
                        "acquiredDate": "2024-01-02T00:00:00Z",
                        "origin": {"originType": "Purchase"},
                    },
                ],
            },
        ),
        encoding="utf-8",
    )
    (ownership / "Digital.Content.Ownership.2.json").write_text(
        json.dumps(
            {
                "resource": {
                    "ASIN": "SAMPLE0001",
                    "Product Name": "Sample Only",
                    "resourceType": "KindleEBookSample",
                },
                "rights": [
                    {
                        "rightType": "Download",
                        "acquiredDate": "2024-01-01T00:00:00Z",
                        "origin": {"originType": "Sample"},
                    },
                ],
            },
        ),
        encoding="utf-8",
    )
    (ownership / "Digital.Content.Ownership.3.json").write_text(
        json.dumps(
            {
                "resource": {
                    "ASIN": "DEFAULT001",
                    "Product Name": "Dictionary",
                    "resourceType": "KindleEBook",
                },
                "rights": [
                    {
                        "rightType": "Download",
                        "acquiredDate": "2020-01-01T00:00:00Z",
                        "origin": {"originType": "KindleDictionary"},
                    },
                ],
            },
        ),
        encoding="utf-8",
    )
    write_csv(
        tmp_path,
        "Kindle.Devices.ReadingSession/Kindle.Devices.ReadingSession.csv",
        [
            "ASIN",
            "start_timestamp",
            "end_timestamp",
            "content_type",
            "total_reading_millis",
            "number_of_page_flips",
        ],
        [
            [
                "BOOK000001",
                "2024-01-01T10:00:00Z",
                "2024-01-01T10:05:00Z",
                "E-Book Sample",
                "299500",
                "12",
            ],
            [
                "BOOK000001",
                "2024-01-01T10:06:00Z",
                "2024-01-01T10:07:00Z",
                "E-Book",
                "0",
                "0",
            ],
            [
                "BOOK000001",
                "Not Available",
                "2024-01-01T10:08:00Z",
                "E-Book",
                "",
                "",
            ],
            ["Not Available", "", "2024-01-01T11:00:00Z", "SIDE", "", ""],
        ],
    )
    write_csv(
        tmp_path,
        "Kindle.ReadingInsights/Kindle.reading-insights-sessions_with_adjustments.csv",
        [
            "ASIN",
            "start_time",
            "end_time",
            "total_reading_milliseconds",
            "product_name",
        ],
        [
            [
                "BOOK000001",
                "2024-01-01T10:00:00.500Z",
                "2024-01-01T10:05:00Z",
                "299500",
                "Book",
            ],
        ],
    )
    write_csv(
        tmp_path,
        "Digital.Content.Whispersync/whispersync.csv",
        [
            "ASIN",
            "Non ASIN",
            "Annotation Type",
            "ContentType",
            "Creation Date",
            "Customer modified date on device",
            "LastUpdatedDate",
            "Is Deleted",
        ],
        [
            [
                "BOOK000001",
                "Not Available",
                "kindle.last_read",
                "EBSP",
                "2024-01-01T10:05:00Z",
                "2024-01-01T10:05:01Z",
                "2024-01-01T10:05:02Z",
                "No",
            ],
            [
                "BOOK000001",
                "Not Available",
                "kindle.most_recent_read",
                "EBSP",
                "2023-12-31T12:00:00Z",
                "2024-01-02T12:00:00Z",
                "2024-01-02T12:00:01Z",
                "No",
            ],
            [
                "BOOK000001",
                "Not Available",
                "kindle.most_recent_read",
                "EBOK",
                "2024-01-01T12:00:00Z",
                "2024-01-02T13:00:00Z",
                "2024-01-02T13:00:01Z",
                "No",
            ],
            [
                "BOOK000001",
                "Not Available",
                "kindle.highlight",
                "EBSP",
                "2024-01-01T10:03:00Z",
                "2024-01-01T10:03:01Z",
                "2024-01-01T10:03:02Z",
                "No",
            ],
            [
                "Not Available",
                "DOC-ID",
                "kindle.last_read",
                "PDOC",
                "2023-01-01T00:00:00Z",
                "2023-01-02T00:00:00Z",
                "2023-01-02T00:00:01Z",
                "Yes",
            ],
            [
                "Not Available",
                "unmatched-uuid",
                "kindle.last_read",
                "EBOK",
                "",
                "",
                "",
                "No",
            ],
        ],
    )
    write_csv(
        tmp_path,
        "Kindle.Devices.ReadingActionsContainers/Kindle.Devices.ReadingActionsContainers.csv",
        [
            "ASIN",
            "created_timestamp",
            "display_start",
            "display_end",
            "reading_action_display",
            "entry_point",
        ],
        [
            [
                "BOOK000001",
                "2024-01-01T10:05:03Z",
                "2024-01-01T10:05:00Z",
                "2024-01-01T10:05:03Z",
                "Before you go BSE",
                "Reach end of book",
            ],
        ],
    )
    write_csv(
        tmp_path,
        "Kindle.Devices.autoMarkAsRead/Kindle.Devices.autoMarkAsRead.csv",
        [
            "active_ASIN",
            "created_timestamp",
            "content_type",
            "file_auto_marked_as_read",
        ],
        [["BOOK000001", "2024-01-01T10:05:05Z", "E-Book", "BOOK000001"]],
    )
    write_csv(
        tmp_path,
        "Kindle.ReadingInsights/Kindle.UserUniqueTitlesCompleted.csv",
        ["asin_date_and_content_type", "product_name", "personal_document_id"],
        [
            ["BOOK000001_2024-01-01_AUTOMATIC", "Book", ""],
            ["invalid", "Ignored", ""],
        ],
    )

    readings = reconstruct_reading(tmp_path)
    by_key = {str(reading.key): reading for reading in readings}
    selected = reconstruct_reading(
        tmp_path,
        predicate=lambda key: key.document_id == "DOC-ID",
    )

    assert set(by_key) == {"asin:BOOK000001", "document:DOC-ID"}
    assert [str(reading.key) for reading in selected] == ["document:DOC-ID"]
    book = by_key["asin:BOOK000001"]
    assert len(book.device_sessions) == 2
    assert isinstance(book.device_sessions[0], DeviceReadingSessionSourceRecord)
    assert book.device_sessions[0].content_type == "E-Book Sample"
    assert book.device_sessions[0].start == datetime(
        2024,
        1,
        1,
        10,
        tzinfo=UTC,
    )
    assert book.device_sessions[0].total_reading_millis == 299500
    assert book.device_sessions[0].number_of_page_flips == 12
    device_summary = book.device_sessions_summary
    assert device_summary is not None
    assert device_summary.start == datetime(2024, 1, 1, 10, tzinfo=UTC)
    assert device_summary.end == datetime(2024, 1, 1, 10, 7, tzinfo=UTC)
    assert device_summary.total_reading_millis == 299500
    assert device_summary.total_reading_humanized == "5m"
    assert device_summary.total_page_flips == 12
    assert device_summary.total_count == 1
    assert len(book.insights_sessions) == 1
    session = book.insights_sessions[0]
    assert isinstance(session, ReadingInsightsSessionSourceRecord)
    assert session.start == datetime(
        2024,
        1,
        1,
        10,
        0,
        0,
        500000,
        tzinfo=UTC,
    )
    assert len(book.whispersync_records) == 3
    assert isinstance(book.whispersync_records[0], WhispersyncSourceRecord)
    assert [r.content_type for r in book.whispersync_records] == [
        "EBSP",
        "EBSP",
        "EBOK",
    ]
    assert book.whispersync_record_summary.start == datetime(
        2023,
        12,
        31,
        12,
        tzinfo=UTC,
    )
    assert book.whispersync_record_summary.end == datetime(
        2024,
        1,
        2,
        13,
        tzinfo=UTC,
    )
    assert book.whispersync_record_summary.dates_unique == 2
    assert len(book.reading_action_containers) == 1
    action = book.reading_action_containers[0]
    assert isinstance(action, ReadingActionContainerSourceRecord)
    assert action.entry_point == "Reach end of book"
    assert action.display_end == datetime(2024, 1, 1, 10, 5, 3, tzinfo=UTC)
    assert len(book.auto_mark_as_read_records) == 1
    assert isinstance(book.auto_mark_as_read_records[0], AutoMarkAsReadSourceRecord)
    assert len(book.completion_records) == 1
    assert isinstance(book.completion_records[0], TitleCompletionSourceRecord)
    assert book.completion_records[0].completed_on == date(2024, 1, 1)
    assert book.completion_records[0].completion_type == "AUTOMATIC"

    document = by_key["document:DOC-ID"]
    assert len(document.whispersync_records) == 1
    assert document.whispersync_record_summary.start is None
    assert document.whispersync_record_summary.end is None
    assert document.whispersync_record_summary.dates_unique == 0
    assert not document.device_sessions
    assert document.device_sessions_summary is None

    result = CliRunner().invoke(
        reading_main,
        ["asin:BOOK000001", str(tmp_path)],
    )
    assert result.exit_code == 0
    output = json.loads(result.output)
    assert output["key"] == "asin:BOOK000001"
    assert output["title"] == "The Book Title"
    assert output["device_sessions"][0]["start"] == "2024-01-01T10:00:00Z"
    assert output["device_sessions"][0]["content_type"] == "E-Book Sample"
    assert output["device_sessions_summary"] == {
        "start": "2024-01-01T10:00:00Z",
        "end": "2024-01-01T10:07:00Z",
        "total_reading_millis": 299500,
        "total_reading_humanized": "5m",
        "total_page_flips": 12,
        "total_count": 1,
    }
    assert "asin" not in output["device_sessions"][0]
    assert "preferred_marketplace" not in output["device_sessions"][0]
    assert "purchased_marketplace" not in output["device_sessions"][0]
    assert "device_family" not in output["device_sessions"][0]
    assert "device_serial_number" not in output["device_sessions"][0]
    assert "device_software_version" not in output["device_sessions"][0]
    assert output["insights_sessions"] == [
        {
            "start": "2024-01-01T10:00:00.500000Z",
            "end": "2024-01-01T10:05:00Z",
            "total_reading_millis": 299500,
        }
    ]
    assert output["whispersync_record_summary"] == {
        "start": "2023-12-31T12:00:00Z",
        "end": "2024-01-02T13:00:00Z",
        "dates_unique": 2,
    }
    assert len(output["whispersync_records"]) == 3
    assert output["whispersync_records"][0] == {
        "annotation_type": "kindle.last_read",
        "content_type": "EBSP",
        "creation_date": "2024-01-01T10:05:00Z",
        "customer_modified_date": "2024-01-01T10:05:01Z",
        "last_updated_date": "2024-01-01T10:05:02Z",
    }
    assert output["reading_action_containers"] == [
        {
            "created_at": "2024-01-01T10:05:03Z",
            "display_start": "2024-01-01T10:05:00Z",
            "display_end": "2024-01-01T10:05:03Z",
            "reading_action_display": "Before you go BSE",
            "entry_point": "Reach end of book",
        }
    ]
    assert output["auto_mark_as_read_records"] == [
        {"created_at": "2024-01-01T10:05:05Z", "content_type": "E-Book"}
    ]
    assert output["completion_records"] == [
        {"completed_on": "2024-01-01", "completion_type": "AUTOMATIC"}
    ]

    overview_result = CliRunner().invoke(overview_main, [str(tmp_path)])
    assert overview_result.exit_code == 0
    overview_rows = list(
        csv.DictReader(overview_result.output.splitlines(), dialect="excel-tab"),
    )
    assert [row["key"] for row in overview_rows] == [
        "asin:SAMPLE0001",
        "asin:BOOK000001",
    ]
    assert overview_rows[0]["acquired_sample"] == "2024-01-01T00:00:00Z"
    assert overview_rows[0]["acquired_book"] == ""
    assert overview_rows[0]["reading_ds_total_reading_humanized"] == ""
    assert overview_rows[0]["reading_ws_dates_unique"] == "0"
    assert overview_rows[1]["acquired_book"] == "2024-01-02T00:00:00Z"
    assert overview_rows[1]["reading_ds_start"] == "2024-01-01T10:00:00Z"
    assert overview_rows[1]["reading_ds_end"] == "2024-01-01T10:07:00Z"
    assert overview_rows[1]["reading_ds_total_reading_humanized"] == "5m"
    assert overview_rows[1]["reading_ws_start"] == "2023-12-31T12:00:00Z"
    assert overview_rows[1]["reading_ws_end"] == "2024-01-02T13:00:00Z"
    assert overview_rows[1]["reading_ws_dates_unique"] == "2"

    overview_json_result = CliRunner().invoke(
        overview_main,
        [
            "--json",
            "--include",
            "BOOK000001,SAMPLE0001",
            "--exclude",
            "SAMPLE0001",
            str(tmp_path),
        ],
    )
    assert overview_json_result.exit_code == 0
    overview_json = json.loads(overview_json_result.output)
    assert overview_json["key"] == "asin:BOOK000001"
    assert overview_json["acquired_sample"] is None
    assert overview_json["acquired_book"] == "2024-01-02T00:00:00Z"
    assert overview_json["reading_ds_total_reading_humanized"] == "5m"
    assert overview_json["reading_ws_start"] == "2023-12-31T12:00:00Z"
    assert overview_json["reading_ws_end"] == "2024-01-02T13:00:00Z"
    assert overview_json["reading_ws_dates_unique"] == 2
