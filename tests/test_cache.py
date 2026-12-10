"""Tests for the content-addressed answer cache: a hit, a miss, and a corrupt file.

    python3 -m pytest tests/test_cache.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hermes"))

import cache  # noqa: E402

NOTES = {
    "notes/rag.md": "# Chunking\n\nDocuments are split into chunks before embedding.\n",
    "notes/kafka.md": "# Kafka\n\nKafka is a distributed log with partitions.\n",
}
PAYLOAD = {"query": "how does chunking work", "verdict": "covered", "coverage": 0.67}


def write_notes(root: Path) -> None:
    for rel, body in NOTES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    write_notes(tmp_path)
    return tmp_path


def inputs(root: Path, rels=("notes/rag.md",)) -> dict[str, str]:
    return cache.cited_hashes(rels, root)


def test_a_hit_returns_the_same_payload_and_nothing_else(vault: Path) -> None:
    cited = inputs(vault)
    target = cache.write_cached("how does chunking work", cited, PAYLOAD, cited=cited)
    assert target.is_file()
    assert cache.read_cached("how does chunking work", cited) == PAYLOAD
    entry = cache.read_entry("how does chunking work", cited)
    assert entry["answer"] == PAYLOAD
    assert set(entry) == {"question", "inputs", "answer", "cited"}


def test_entry_is_current_right_after_writing(vault: Path) -> None:
    cited = inputs(vault)
    cache.write_cached("how does chunking work", cited, PAYLOAD, cited=cited)
    entry = cache.read_entry("how does chunking work", cited)
    assert cache.entry_is_current(entry, vault) is True


def test_editing_a_cited_note_is_a_miss(vault: Path) -> None:
    cited = inputs(vault)
    cache.write_cached("how does chunking work", cited, PAYLOAD, cited=cited)
    path = vault / "notes/rag.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nChunks carry headers.\n",
                    encoding="utf-8")
    old_entry = cache.read_entry("how does chunking work", cited)
    assert cache.entry_is_current(old_entry, vault) is False
    assert cache.read_cached("how does chunking work", inputs(vault)) is None


def test_editing_an_uncited_note_is_still_a_hit(vault: Path) -> None:
    cited = inputs(vault)
    cache.write_cached("how does chunking work", cited, PAYLOAD, cited=cited)
    path = vault / "notes/kafka.md"
    path.write_text("# Kafka\n\nKafka is a log.\n", encoding="utf-8")
    assert cache.read_cached("how does chunking work", cited) == PAYLOAD


def test_corrupt_entry_is_a_miss_not_an_error(vault: Path) -> None:
    cited = inputs(vault)
    target = cache.write_cached("how does chunking work", cited, PAYLOAD, cited=cited)
    target.write_text("{not json", encoding="utf-8")
    assert cache.read_entry("how does chunking work", cited) is None
    assert cache.read_cached("how does chunking work", cited) is None


def test_entry_with_other_inputs_is_a_miss(vault: Path) -> None:
    first = inputs(vault)
    second = inputs(vault, ("notes/kafka.md",))
    cache.write_cached("how does chunking work", first, PAYLOAD, cited=first)
    assert cache.read_cached("how does chunking work", second) is None


def test_answer_key_is_stable_across_accents_and_case(vault: Path) -> None:
    cited = inputs(vault)
    assert cache.answer_key("Diseño de RAG", cited) == cache.answer_key("diseno de rag", cited)
    assert cache.answer_key("HOW  does chunking work", cited) == \
        cache.answer_key(" how does chunking work ", cited)


def test_answer_key_changes_when_inputs_change(vault: Path) -> None:
    assert cache.answer_key("q", inputs(vault)) != cache.answer_key("q", inputs(vault, ("notes/kafka.md",)))


def test_cache_directory_is_parameterisable_and_under_the_root(vault: Path) -> None:
    assert cache.cache_dir(vault) == vault / ".chak-index" / "cache"
    directory = vault / "elsewhere"
    target = cache.write_cached("q", {}, PAYLOAD, directory=directory)
    assert target.parent == directory
    assert cache.read_cached("q", {}, directory=directory) == PAYLOAD


def test_missing_entry_is_none_without_creating_anything(tmp_path: Path) -> None:
    missing = tmp_path / ".chak-index" / "cache"
    assert cache.read_cached("q", {}, directory=missing) is None
    assert not missing.exists()
