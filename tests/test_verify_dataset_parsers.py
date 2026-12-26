from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

import pytest

from kindle_export_explorer import dataset
from kindle_export_explorer.books import ExportFiles
from kindle_export_explorer.parser import parser_for
from scripts.verify_dataset_parsers import declared_parsers, verify_dataset


def test_discovery_uses_name_pattern_across_shards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    @dataclass
    class Session:
        NAME_PATTERN: ClassVar[str] = "reading-sessions"
        pages: int

    parse = parser_for(Session)
    parse.__module__ = dataset.__name__
    monkeypatch.setattr(dataset, "parse_session", parse, raising=False)
    for name in ("Kindle.Reading-Sessions.1.csv", "reading-sessions.2.csv"):
        (tmp_path / name).write_text("pages\n42\n")
    (tmp_path / "Session.csv").write_text("pages\ninvalid\n")

    parsers = dict(declared_parsers())
    assert verify_dataset(ExportFiles(tmp_path), Session, parsers[Session])
    assert capsys.readouterr().out == (
        "reading-sessions: 2 checked / 2 passed / 0 filtered / 0 failed\n"
    )


def test_discovery_requires_name_pattern(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(dataset.CustomerRelationshipIndexSourceRecord, "NAME_PATTERN")
    with pytest.raises(
        TypeError, match=r"CustomerRelationshipIndexSourceRecord\.NAME_PATTERN"
    ):
        list(declared_parsers())


@pytest.mark.parametrize("pattern", ["", "  ", 42])
def test_discovery_rejects_invalid_name_pattern(
    monkeypatch: pytest.MonkeyPatch, pattern: object
) -> None:
    monkeypatch.setattr(
        dataset.CustomerRelationshipIndexSourceRecord, "NAME_PATTERN", pattern
    )
    with pytest.raises(TypeError, match=r"NAME_PATTERN must be a non-empty string"):
        list(declared_parsers())
