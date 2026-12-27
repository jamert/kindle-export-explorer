import csv
import json
from pathlib import Path

from click.testing import CliRunner

from kindle_export_explorer import (
    BookMetadata,
    CanonicalizationService,
    CanonicalKey,
    DocumentRecord,
    KindleBookRecord,
    PrintBookRecord,
)
from kindle_export_explorer.books import (
    BooksSelector,
    normalize_sharded_path,
    reconstruct_books,
)
from kindle_export_explorer.cli import books as main


def write_csv(
    root: Path, relative: str, headers: list[str], rows: list[list[str]]
) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows(rows)


def test_canonical_key_string_forms() -> None:
    assert str(CanonicalKey(asin="BOOK")) == "asin:BOOK"
    assert str(CanonicalKey(document_id="DOC")) == "document:DOC"


def test_canonicalization_service_keeps_source_record_types_separate() -> None:
    ebook = KindleBookRecord(
        asin="BOOK",
        metadata=BookMetadata(title="Full Book"),
    )
    sample = KindleBookRecord(
        asin="BOOK",
        metadata=BookMetadata(title="Sample"),
        sample=True,
    )
    printed = PrintBookRecord(
        asin="PRINT",
        metadata=BookMetadata(title="Printed", series_title="Series Without ASIN"),
    )
    document = DocumentRecord(
        document_id="DOC",
        title="Document",
        provider="Provider",
    )

    kindle = CanonicalizationService.convert_kindle(ebook, sample)
    assert [str(book.key) for book in kindle] == ["asin:BOOK"]
    assert kindle[0].ownership_digital == "kindle_ebook"
    canonical_print = CanonicalizationService.convert_print(printed)
    assert str(canonical_print.key) == "asin:PRINT"
    assert canonical_print.series is not None
    assert canonical_print.series.asin is None
    assert canonical_print.series.position is None
    canonical_document = CanonicalizationService.convert_document(document)
    assert str(canonical_document.key) == "document:DOC"
    assert canonical_document.authors.names == ["Provider"]
    assert not hasattr(document, "genres")
    assert not hasattr(document, "marketplaces")


def test_normalize_sharded_path_only_collapses_real_shard_groups(
    tmp_path: Path,
) -> None:
    shards = tmp_path / "Digital.Content.Ownership"
    shards.mkdir()
    first = shards / "Digital.Content.Ownership.1.json"
    second = shards / "Digital.Content.Ownership.2.json"
    first.touch()
    second.touch()

    versioned = tmp_path / "dataset" / "CustomerGenres.17.42.csv"
    versioned.parent.mkdir()
    versioned.touch()

    assert normalize_sharded_path(tmp_path, first) == (
        "Digital.Content.Ownership/shard.json"
    )
    assert normalize_sharded_path(tmp_path, second) == (
        "Digital.Content.Ownership/shard.json"
    )
    assert normalize_sharded_path(tmp_path, versioned) == (
        "dataset/CustomerGenres.17.42.csv"
    )

    datasets = tmp_path / "datasets"
    partition_paths: list[Path] = []
    versions = (f"{major}.{minor}" for major, minor in zip(range(3), range(10, 13)))
    for version in versions:
        directory = datasets / f"CustomerAuthor.{version}"
        directory.mkdir(parents=True)
        partition = directory / f"CustomerAuthor.{version}.csv"
        partition.touch()
        partition_paths.append(partition)
    for partition in partition_paths:
        assert normalize_sharded_path(tmp_path, partition) == (
            "datasets/CustomerAuthor.*/*.csv"
        )


def test_default_kindle_content_is_hidden_unless_requested(tmp_path: Path) -> None:
    ownership = tmp_path / "Digital.Content.Ownership"
    ownership.mkdir()
    records = [
        ("DICT000001", "Kindle Dictionary", "KindleDictionary"),
        ("GUIDE00001", "Kindle User Guide", "KindleUserGuide"),
        (
            "BALLET0001",
            "Technical Manual and Dictionary of Classical Ballet",
            "Purchase",
        ),
    ]
    for number, (asin, title, origin) in enumerate(records):
        (ownership / f"Digital.Content.Ownership.{number}.json").write_text(
            json.dumps(
                {
                    "resource": {
                        "ASIN": asin,
                        "Product Name": title,
                        "resourceType": "KindleEBook",
                    },
                    "rights": [
                        {
                            "rightType": "Download",
                            "acquiredDate": "2024-01-01T00:00:00Z",
                            "origin": {"originType": origin},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

    assert [
        book.asin for book in reconstruct_books(tmp_path, selector=BooksSelector())
    ] == ["BALLET0001"]
    assert {
        book.asin
        for book in reconstruct_books(
            tmp_path, selector=BooksSelector(show_default=True)
        )
    } == {
        "BALLET0001",
        "DICT000001",
        "GUIDE00001",
    }

    runner = CliRunner()
    default_result = runner.invoke(main, [str(tmp_path)])
    shown_result = runner.invoke(main, ["--show-default", str(tmp_path)])
    assert default_result.exit_code == 0
    assert "DICT000001" not in default_result.output
    assert "GUIDE00001" not in default_result.output
    assert "BALLET0001" in default_result.output
    assert "DICT000001" in shown_result.output
    assert "GUIDE00001" in shown_result.output


def test_samples_are_hidden_unless_requested_and_have_a_column(tmp_path: Path) -> None:
    ownership = tmp_path / "Digital.Content.Ownership"
    ownership.mkdir()
    records = [
        ("BOOK000001", "A Full Book", "KindleEBook", "Purchase"),
        ("SAMPLE0001", "A Book Sample", "KindleEBookSample", "Sample"),
    ]
    for number, (asin, title, resource_type, origin) in enumerate(records):
        (ownership / f"Digital.Content.Ownership.{number}.json").write_text(
            json.dumps(
                {
                    "resource": {
                        "ASIN": asin,
                        "Product Name": title,
                        "resourceType": resource_type,
                    },
                    "rights": [
                        {
                            "rightType": "Download",
                            "acquiredDate": "2024-01-01T00:00:00Z",
                            "origin": {"originType": origin},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

    assert [
        book.asin for book in reconstruct_books(tmp_path, selector=BooksSelector())
    ] == ["BOOK000001"]
    books = reconstruct_books(tmp_path, selector=BooksSelector(show_samples=True))
    assert {book.asin: book.ownership_digital for book in books} == {
        "BOOK000001": "kindle_ebook",
        "SAMPLE0001": "kindle_sample",
    }

    runner = CliRunner()
    default_result = runner.invoke(main, [str(tmp_path)])
    shown_result = runner.invoke(main, ["--show-samples", str(tmp_path)])
    assert default_result.exit_code == 0
    assert "SAMPLE0001" not in default_result.output
    assert "SAMPLE0001" in shown_result.output
    rows = list(csv.DictReader(shown_result.output.splitlines(), dialect="excel-tab"))
    sample = next(row for row in rows if row["key"] == "asin:SAMPLE0001")
    assert sample["ownership_digital"] == "kindle_sample"


def test_sample_and_ebook_are_merged_by_asin(tmp_path: Path) -> None:
    ownership = tmp_path / "Digital.Content.Ownership"
    ownership.mkdir()
    records = [
        ("KindleEBookSample", "Sample", "2024-01-01T00:00:00Z"),
        ("KindleEBook", "Purchase", "2024-01-02T00:00:00Z"),
    ]
    for number, (resource_type, origin_type, acquired) in enumerate(records, 1):
        (ownership / f"Digital.Content.Ownership.{number}.json").write_text(
            json.dumps(
                {
                    "resource": {
                        "ASIN": "BOTHBOTH12",
                        "Product Name": "Both Editions",
                        "resourceType": resource_type,
                    },
                    "rights": [
                        {
                            "rightType": "Download",
                            "origin": {"originType": origin_type},
                            "acquiredDate": acquired,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

    write_csv(
        tmp_path,
        "uli/CustomerRelationshipIndex.csv",
        [
            "ASIN",
            "Product Name",
            "Resource Type",
            "Ownership Type",
            "Relationship Creation Date",
            "Sortable Author Name",
            "Marketplace",
            "Position In Collection",
        ],
        [
            [
                "BOTHBOTH12",
                "Both Editions",
                "ITEM",
                "Item Owner",
                "2024-01-03T12:00:01Z",
                "Writer, Primary",
                "amazon.com",
                "Not Available",
            ]
        ],
    )
    write_csv(
        tmp_path,
        "uli/CustomerAuthorNameRelationship.csv",
        ["ASIN", "Author Name"],
        [
            ["BOTHBOTH12", "Writer, Primary"],
            [" BOTHBOTH12 ", " Writer, Second "],
            ["BOTHBOTH12", "Writer, Second"],
            ["UNOWNED001", "Unowned Author"],
        ],
    )
    write_csv(
        tmp_path,
        "uli/CustomerAuthorIdRelationship.csv",
        ["ASIN", "Author ID"],
        [
            ["BOTHBOTH12", " AUTHOR0001 "],
            ["BOTHBOTH12", "AUTHOR0002"],
            ["BOTHBOTH12", "AUTHOR0001"],
            ["BOTHBOTH12", "AUTHOR-001"],
        ],
    )

    default_books = reconstruct_books(tmp_path, selector=BooksSelector())
    assert [str(book.key) for book in default_books] == ["asin:BOTHBOTH12"]

    all_books = reconstruct_books(tmp_path, selector=BooksSelector(show_samples=True))
    # TODO: clarify whether this test should exercise the CRI merge. It passes
    # even if the CRI row is rejected: digital ownership supplies the book and
    # title, the author CSVs supply names and IDs, and no assertion checks the
    # marketplace supplied only by CRI.
    assert [str(book.key) for book in all_books] == ["asin:BOTHBOTH12"]
    assert all_books[0].ownership_digital == "kindle_ebook"
    assert tuple(all_books[0].authors.names) == (
        "Writer, Primary",
        "Writer, Second",
    )
    assert tuple(all_books[0].authors.asins) == ("AUTHOR0001", "AUTHOR0002")

    result = CliRunner().invoke(main, ["--show-samples", str(tmp_path)])
    rows = list(csv.DictReader(result.output.splitlines(), dialect="excel-tab"))
    assert [row["key"] for row in rows] == ["asin:BOTHBOTH12"]


def test_reconstruction_skips_invalid_positions_and_continues(tmp_path: Path) -> None:
    write_csv(
        tmp_path,
        "uli/CustomerRelationshipIndex.1.csv",
        [
            "ASIN",
            "Product Name",
            "Resource Type",
            "Ownership Type",
            "Relationship Creation Date",
            "Series Title",
            "Position In Collection",
            "Marketplace",
        ],
        [
            [
                "BOOKA12345",
                "Invalid",
                "ITEM",
                "Item Owner",
                "2024-01-03T12:00:01Z",
                "Series",
                "invalid",
                "amazon.com",
            ],
            [
                "BOOKB12345",
                "Valid",
                "ITEM",
                "Item Owner",
                "2024-01-03T12:00:01Z",
                "Series",
                "2",
                "amazon.com",
            ],
        ],
    )

    books = reconstruct_books(tmp_path, selector=BooksSelector(format="all"))
    assert [book.asin for book in books] == ["BOOKB12345"]
    assert books[0].series is not None
    assert books[0].series.position == 2


def test_extra_adds_series_genres_and_link(tmp_path: Path) -> None:
    write_csv(
        tmp_path,
        "uli/CustomerRelationshipIndex.1.csv",
        [
            "ASIN",
            "Product Name",
            "Resource Type",
            "Ownership Type",
            "Relationship Creation Date",
            "Series Title",
            "Position In Collection",
            "Marketplace",
        ],
        [
            [
                "PRINTPRINT",
                "Print Book",
                "ITEM",
                "Item Owner",
                "2024-01-03T12:00:01Z",
                "Series",
                "2",
                "www.amazon.com",
            ],
            [
                "BOOK000001",
                "Another Book",
                "ITEM",
                "Item Owner",
                "2024-01-03T12:00:01Z",
                "Not Available",
                "Not Available",
                "www.amazon.com",
            ],
        ],
    )
    write_csv(
        tmp_path,
        "uli/CustomerGenres.1.csv",
        ["ASIN", "Genre"],
        [[" PRINTPRINT ", " History "]],
    )
    write_csv(
        tmp_path,
        "saga/CollectionRightsDatastore.csv",
        [
            "record-type",
            "series-ASIN",
            "series-product-name",
            "item-ASIN",
            "item-product-name",
            "item-position-in-series",
        ],
        [
            ["Item", "SERIES0001", "Saga Series", "PRINTPRINT", "Print Book", "3"],
            ["Item", "SERIES0001", "Saga Series", "BOOK000001", "Another Book", "0"],
            ["Item", "SERIES0001", "Saga Series", "BOOK000002", "Unowned Book", "1"],
        ],
    )

    runner = CliRunner()
    plain = runner.invoke(main, ["--format", "all", str(tmp_path)])
    extra = runner.invoke(main, ["--extra", "--format", "all", str(tmp_path)])
    assert plain.exit_code == 0
    assert extra.exit_code == 0
    assert plain.output.splitlines()[0].split("\t") == [
        "key",
        "asin",
        "document_id",
        "title",
        "author",
        "ownership_digital",
        "ownership_print",
    ]
    rows = {
        row["asin"]: row
        for row in csv.DictReader(extra.output.splitlines(), dialect="excel-tab")
    }
    assert set(rows) == {"PRINTPRINT", "BOOK000001"}

    # CRI wins as a whole even when it lacks a series ASIN.
    row = rows["PRINTPRINT"]
    assert row["series_title"] == "Series"
    assert row["series_asin"] == ""
    assert row["series_position"] == "2"
    assert row["series_link"] == ""
    assert row["genres"] == "History"
    assert "marketplace" not in row
    assert row["link"] == "https://www.amazon.com/dp/PRINTPRINT"

    # Saga supplies the series when CRI has no series title.
    fallback = rows["BOOK000001"]
    assert fallback["series_title"] == "Saga Series"
    assert fallback["series_asin"] == "SERIES0001"
    assert fallback["series_position"] == "0"
    assert fallback["series_link"] == "https://www.amazon.com/dp/SERIES0001"

    removed_raw = runner.invoke(main, ["--raw", str(tmp_path)])
    assert removed_raw.exit_code != 0
    assert "No such option '--raw'" in removed_raw.output


def test_canonical_uses_sortable_author_only_as_fallback(
    tmp_path: Path,
) -> None:
    write_csv(
        tmp_path,
        "uli/CustomerRelationshipIndex.1.csv",
        [
            "ASIN",
            "Product Name",
            "Resource Type",
            "Ownership Type",
            "Relationship Creation Date",
            "Sortable Title",
            "Sortable Author Name",
            "Marketplace",
            "Position In Collection",
        ],
        [
            [
                "PRINTPRINT",
                "The Example",
                "ITEM",
                "Item Owner",
                "2024-01-03T12:00:01Z",
                "Example, The",
                "Writer, Ada",
                "www.amazon.co.uk",
                "Not Available",
            ],
            [
                "PRINTPRINT",
                "The Example",
                "ITEM",
                "Item Owner",
                "2024-01-03T12:00:01Z",
                "Example, The",
                "Writer, Ada",
                "www.amazon.com",
                "Not Available",
            ],
        ],
    )

    result = CliRunner().invoke(main, ["--extra", "--format", "all", str(tmp_path)])
    assert result.exit_code == 0
    row = next(csv.DictReader(result.output.splitlines(), dialect="excel-tab"))
    assert row["title"] == "Example, The"
    assert row["author"] == "Writer, Ada"
    assert "marketplace" not in row
    assert row["link"] == "https://www.amazon.com/dp/PRINTPRINT"
    assert row["series_link"] == ""
    assert "multiple marketplaces" in result.stderr
    assert "using www.amazon.com" in result.stderr


def test_format_filters_kindle_and_print_from_provenance_not_asin(
    tmp_path: Path,
) -> None:
    ownership = tmp_path / "Digital.Content.Ownership"
    ownership.mkdir()
    (ownership / "Digital.Content.Ownership.1.json").write_text(
        json.dumps(
            {
                "resource": {
                    "ASIN": "1234567890",
                    "Product Name": "Numeric Kindle Book",
                    "resourceType": "KindleEBook",
                },
                "rights": [
                    {
                        "rightType": "Download",
                        "acquiredDate": "2024-01-01T00:00:00Z",
                        "origin": {"originType": "Purchase"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    write_csv(
        tmp_path,
        "uli/CustomerRelationshipIndex.1.csv",
        [
            "ASIN",
            "Product Name",
            "Resource Type",
            "Ownership Type",
            "Relationship Creation Date",
            "Marketplace",
            "Position In Collection",
        ],
        [
            [
                "1234567890",
                "Numeric Kindle Book",
                "ITEM",
                "Item Owner",
                "2024-01-03T12:00:01Z",
                "amazon.com",
                "Not Available",
            ],
            [
                "B0PRINT123",
                "Everything Fat Loss",
                "ITEM",
                "Item Owner",
                "2024-01-03T12:00:01Z",
                "amazon.com",
                "Not Available",
            ],
        ],
    )

    kindle = reconstruct_books(tmp_path, selector=BooksSelector())
    printed = reconstruct_books(tmp_path, selector=BooksSelector(format="print"))
    all_books = reconstruct_books(tmp_path, selector=BooksSelector(format="all"))
    selected_books = reconstruct_books(
        tmp_path,
        selector=BooksSelector(
            format="all",
            included=frozenset({"b0print123"}),
            has_include=True,
        ),
    )
    assert [(book.asin, book.ownership_digital) for book in kindle] == [
        ("1234567890", "kindle_ebook")
    ]
    assert [(book.asin, book.ownership_print) for book in printed] == [
        ("B0PRINT123", True)
    ]
    assert len(all_books) == 2
    assert [book.asin for book in selected_books] == ["B0PRINT123"]

    result = CliRunner().invoke(main, ["--format", "print", str(tmp_path)])
    assert result.exit_code == 0
    assert "Everything Fat Loss" in result.output
    assert "Numeric Kindle Book" not in result.output


def test_book_relation_enriches_books_but_unrelated_tables_are_ignored(
    tmp_path: Path,
) -> None:
    ownership = tmp_path / "Digital.Content.Ownership"
    ownership.mkdir()
    (ownership / "Digital.Content.Ownership.1.json").write_text(
        json.dumps(
            {
                "resource": {
                    "ASIN": "BOOK000001",
                    "Product Name": "Ownership Title",
                    "resourceType": "KindleEBook",
                },
                "rights": [
                    {
                        "rightType": "Download",
                        "acquiredDate": "2024-01-01T00:00:00Z",
                        "origin": {"originType": "Purchase"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    write_csv(
        tmp_path,
        "Digital.SeriesContent.Relation.2/BookRelation.csv",
        ["ASIN", "Product Name", "Creation Date"],
        [
            ["BOOK000001", "Real Book", "2025-01-01T00:00:00Z"],
            ["BOOK000001", "Not Available", "2025-01-01T00:00:00Z"],
            ["UNOWNED001", "Unowned Book", "2025-01-01T00:00:00Z"],
        ],
    )
    write_csv(
        tmp_path,
        "Digital.Content.Whispersync/whispersync.csv",
        ["ASIN", "Product Name", "ContentType", "Format"],
        [["ACTIVITY", "Activity Book", "EBOK", "Mobi8"]],
    )
    write_csv(
        tmp_path,
        "Kindle.KindleContentUpdate/Kindle.KindleContentUpdate.ContentUpdates.csv",
        ["ASIN", "Product Name", "Current Book Format", "New Book Format"],
        [["UPDATE", "Updated Book", "Mobi", "Enhanced TypeSetting"]],
    )
    write_csv(
        tmp_path,
        "Kindle.ReadingInsights/Kindle.UserUniqueTitlesCompleted.csv",
        ["asin_date_and_content_type", "personal_document_id", "product_name"],
        [["COMPLETED_2025-01-01_AUTOMATIC", "", "Completed Book"]],
    )

    result = CliRunner().invoke(main, ["--extra", str(tmp_path)])
    assert result.exit_code == 0
    rows = list(csv.DictReader(result.output.splitlines(), dialect="excel-tab"))
    assert [(row["key"], row["title"]) for row in rows] == [
        ("asin:BOOK000001", "Real Book")
    ]
    assert "ACTIVITY" not in result.output
    assert "UPDATE" not in result.output
    assert "COMPLETED" not in result.output


def test_json_and_jsonl_aliases_print_json_lines_with_native_types(
    tmp_path: Path,
) -> None:
    ownership = tmp_path / "Digital.Content.Ownership"
    ownership.mkdir()
    (ownership / "Digital.Content.Ownership.1.json").write_text(
        json.dumps(
            {
                "resource": {
                    "ASIN": "SAMPLE0001",
                    "Product Name": "Échantillon",
                    "resourceType": "KindleEBookSample",
                },
                "rights": [
                    {
                        "rightType": "Download",
                        "acquiredDate": "2024-01-01T00:00:00Z",
                        "origin": {"originType": "Sample"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    runner = CliRunner()
    for option in ("--json", "--jsonl"):
        result = runner.invoke(
            main, [option, "--show-samples", "--extra", str(tmp_path)]
        )
        assert result.exit_code == 0
        lines = result.output.splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["key"] == "asin:SAMPLE0001"
        assert record["asin"] == "SAMPLE0001"
        assert record["document_id"] is None
        assert record["title"] == "Échantillon"
        assert record["author"] == {"names": [], "asins": []}
        assert record["ownership_digital"] == "kindle_sample"
        assert record["ownership_print"] is False
        assert record["series"] is None
        assert record["genres"] == []
        assert record["link"] is None
        assert record["series_link"] is None


def test_include_filter_accepts_asins_and_document_ids(tmp_path: Path) -> None:
    ownership = tmp_path / "Digital.Content.Ownership"
    ownership.mkdir()
    for number, asin in enumerate(("BOOK000001", "BOOK000002", "BOOK000003"), 1):
        (ownership / f"Digital.Content.Ownership.{number}.json").write_text(
            json.dumps(
                {
                    "resource": {
                        "ASIN": asin,
                        "Product Name": f"Title {number}",
                        "resourceType": "KindleEBook",
                    },
                    "rights": [
                        {
                            "rightType": "Download",
                            "acquiredDate": "2024-01-01T00:00:00Z",
                            "origin": {"originType": "Purchase"},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

    (ownership / "Digital.Content.Ownership.4.json").write_text(
        json.dumps(
            {
                "resource": {
                    "ASIN": "SAMPLE0001",
                    "Product Name": "Sample Book",
                    "resourceType": "KindleEBookSample",
                },
                "rights": [
                    {
                        "rightType": "Download",
                        "acquiredDate": "2024-01-01T00:00:00Z",
                        "origin": {"originType": "Sample"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    write_csv(
        tmp_path,
        "Kindle.KindleDocs.DocumentMetadata.csv",
        ["DocumentId", "Title", "Filename", "EntryCreationDate"],
        [["DOC-123", "Personal Document", "document.pdf", "2024-01-01T10:00:00Z"]],
    )
    write_csv(
        tmp_path,
        "uli/CustomerRelationshipIndex.csv",
        [
            "ASIN",
            "Product Name",
            "Resource Type",
            "Ownership Type",
            "Relationship Creation Date",
            "Marketplace",
            "Position In Collection",
        ],
        [
            [
                "PRINTPRINT",
                "Print Book",
                "ITEM",
                "Item Owner",
                "2024-01-03T12:00:01Z",
                "amazon.com",
                "Not Available",
            ]
        ],
    )

    runner = CliRunner()
    tsv_result = runner.invoke(
        main,
        ["--include", " book000001,DOC-123,SAMPLE0001,PRINTPRINT ", str(tmp_path)],
    )
    assert tsv_result.exit_code == 0
    tsv_rows = list(csv.DictReader(tsv_result.output.splitlines(), dialect="excel-tab"))
    assert {row["key"] for row in tsv_rows} == {
        "asin:BOOK000001",
        "asin:SAMPLE0001",
        "asin:PRINTPRINT",
        "document:DOC-123",
    }
    sample = next(row for row in tsv_rows if row["key"] == "asin:SAMPLE0001")
    assert sample["ownership_digital"] == "kindle_sample"
    printed = next(row for row in tsv_rows if row["key"] == "asin:PRINTPRINT")
    assert printed["ownership_digital"] == "unknown"
    assert printed["ownership_print"] == "true"

    json_result = runner.invoke(
        main, ["--jsonl", "--include", "BOOK000002,missing", str(tmp_path)]
    )
    assert json_result.exit_code == 0
    json_rows = [json.loads(line) for line in json_result.output.splitlines()]
    assert [row["key"] for row in json_rows] == ["asin:BOOK000002"]

    empty_result = runner.invoke(main, ["--include", " , ", str(tmp_path)])
    assert empty_result.exit_code != 0
    assert "provide at least one key, ASIN, or document ID" in empty_result.output

    removed_result = runner.invoke(main, ["--asin", "BOOK000001", str(tmp_path)])
    assert removed_result.exit_code != 0
    assert "No such option '--asin'" in removed_result.output


def test_exclude_filter_accepts_asins_and_document_ids(tmp_path: Path) -> None:
    ownership = tmp_path / "Digital.Content.Ownership"
    ownership.mkdir()
    for number, asin in enumerate(("BOOK000001", "BOOK000002", "BOOK000003"), 1):
        (ownership / f"Digital.Content.Ownership.{number}.json").write_text(
            json.dumps(
                {
                    "resource": {
                        "ASIN": asin,
                        "Product Name": f"Title {number}",
                        "resourceType": "KindleEBook",
                    },
                    "rights": [
                        {
                            "rightType": "Download",
                            "acquiredDate": "2024-01-01T00:00:00Z",
                            "origin": {"originType": "Purchase"},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
    write_csv(
        tmp_path,
        "Kindle.KindleDocs.DocumentMetadata.csv",
        ["DocumentId", "Title", "Filename", "EntryCreationDate"],
        [["DOC-123", "Personal Document", "document.pdf", "2024-01-01T10:00:00Z"]],
    )

    runner = CliRunner()
    tsv_result = runner.invoke(
        main, ["--exclude", " book000001,DOC-123,missing ", str(tmp_path)]
    )
    assert tsv_result.exit_code == 0
    tsv_rows = list(csv.DictReader(tsv_result.output.splitlines(), dialect="excel-tab"))
    assert {row["key"] for row in tsv_rows} == {
        "asin:BOOK000002",
        "asin:BOOK000003",
    }

    json_result = runner.invoke(
        main,
        [
            "--jsonl",
            "--include",
            "BOOK000001,BOOK000002,DOC-123",
            "--exclude",
            "BOOK000002,DOC-123",
            str(tmp_path),
        ],
    )
    assert json_result.exit_code == 0
    json_rows = [json.loads(line) for line in json_result.output.splitlines()]
    assert [row["key"] for row in json_rows] == ["asin:BOOK000001"]

    unknown_result = runner.invoke(main, ["--exclude", "missing", str(tmp_path)])
    assert unknown_result.exit_code == 0
    unknown_rows = list(
        csv.DictReader(unknown_result.output.splitlines(), dialect="excel-tab")
    )
    assert len(unknown_rows) == 4

    empty_result = runner.invoke(main, ["--exclude", " , ", str(tmp_path)])
    assert empty_result.exit_code != 0
    assert "provide at least one key, ASIN, or document ID" in empty_result.output


def test_cloud_drive_notice_is_default_content_by_portable_metadata(
    tmp_path: Path,
) -> None:
    write_csv(
        tmp_path,
        "Kindle.KindleDocs.DocumentMetadata.csv",
        ["DocumentId", "Title", "DocumentProvider", "Filename", "EntryCreationDate"],
        [
            [
                "NOTICE-ID",
                "Notice From Amazon Cloud Drive",
                "Amazon Cloud Drive",
                "docs/Notice From Amazon Cloud Drive.DOCX",
                "2024-01-01T10:00:00Z",
            ],
            [
                "USER-ID",
                "My Document",
                "Amazon Cloud Drive",
                "my-document.docx",
                "2024-01-02T10:00:00Z",
            ],
        ],
    )

    default_books = reconstruct_books(tmp_path, selector=BooksSelector())
    assert [str(book.key) for book in default_books] == ["document:USER-ID"]

    shown_books = reconstruct_books(tmp_path, selector=BooksSelector(show_default=True))
    assert {str(book.key) for book in shown_books} == {
        "document:NOTICE-ID",
        "document:USER-ID",
    }
    assert all(book.genres == [] for book in shown_books)

    runner = CliRunner()
    included = runner.invoke(main, ["--include", "NOTICE-ID", str(tmp_path)])
    assert included.exit_code == 0
    assert "Notice From Amazon Cloud Drive" in included.output
    included_row = next(
        csv.DictReader(included.output.splitlines(), dialect="excel-tab")
    )
    assert included_row["author"] == "Amazon Cloud Drive"
    assert included_row["ownership_digital"] == "default"

    excluded = runner.invoke(
        main,
        ["--include", "NOTICE-ID", "--exclude", "NOTICE-ID", str(tmp_path)],
    )
    assert excluded.exit_code == 0
    assert "Notice From Amazon Cloud Drive" not in excluded.output


def test_cli_prints_tsv_and_personal_documents(tmp_path: Path) -> None:
    write_csv(
        tmp_path,
        "Kindle.KindleDocs/datasets/Kindle.KindleDocs.DocumentMetadata.csv",
        ["DocumentId", "Title", "EntryCreationDate"],
        [
            ["DOC1", "My Document", "2020-01-01"],
            ["DOC2", "Missing Date"],
            ["", "Missing ID", "2020-01-01"],
        ],
    )

    result = CliRunner().invoke(main, [str(tmp_path)])

    assert result.exit_code == 0
    rows = list(csv.reader(result.output.splitlines(), dialect="excel-tab"))
    assert len(rows) == 2
    assert rows[0] == [
        "key",
        "asin",
        "document_id",
        "title",
        "author",
        "ownership_digital",
        "ownership_print",
    ]
    assert rows[1] == [
        "document:DOC1",
        "",
        "DOC1",
        "My Document",
        "",
        "personal_document",
        "false",
    ]
