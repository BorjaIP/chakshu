"""Tests for the BM25 index: finds the note, ranks by rarity, never serves a stale build.

    python3 -m pytest tests/test_index.py -q
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hermes"))

import index  # noqa: E402

NOTES = {
    "notes/rag.md": "# Chunking\n\nDocuments are split into chunks before embedding. "
                    "Chunk size decides what retrieval can find later.\n",
    "notes/kafka.md": "# Kafka\n\nKafka is a distributed log. Consumers read partitions "
                      "at their own pace and commit offsets.\n",
    "notes/docker.md": "# Docker\n\nDocker compose builds containers from images and "
                       "starts them.\n",
    "notes/sqlite.md": "# SQLite\n\nSQLite stores a single file database with a "
                       "write-ahead log.\n",
    "notes/python.md": "# Python\n\nPython generators yield values lazily and keep "
                       "state between yields.\n",
    "notes/http.md": "# HTTP\n\nHTTP caches answers with ETag headers and conditional "
                     "requests.\n",
    "notes/traefik.md": "# Traefik\n\nTraefik routes HTTP traffic to containers by "
                        "hostname.\n",
    "notes/garden.md": "# Garden\n\nTomatoes need water and sun before they ripen.\n",
}


class Note:
    """The duck-typed page the index accepts: rel, title, name, body, source_hash."""

    def __init__(self, rel: str, title: str, body: str):
        self.rel = rel
        self.title = title
        self.name = Path(rel).stem
        self.body = body
        self.source_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()


def write_notes(root: Path, notes: dict[str, str]) -> None:
    for rel, body in notes.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")


def pages(root: Path, notes: dict[str, str] | None = None) -> list[Note]:
    notes = NOTES if notes is None else notes
    out = []
    for rel in notes:
        body = (root / rel).read_text(encoding="utf-8")
        title = Path(rel).stem.replace("-", " ").title()
        out.append(Note(rel, title, body))
    return out


def hashes(items) -> dict[str, str]:
    return {item.rel: item.source_hash for item in items}


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    write_notes(tmp_path, NOTES)
    return tmp_path


def test_build_then_search_finds_the_note_that_contains_the_term(vault: Path) -> None:
    index.build_index(vault, pages(vault))
    results = index.search_index("kafka offsets", vault / ".chak-index")
    assert results
    assert results[0]["path"] == "notes/kafka.md"
    assert "Kafka" in results[0]["snippet"]


def test_search_is_one_entry_per_section(vault: Path) -> None:
    index.build_index(vault, pages(vault))
    results = index.search_index("chunking retrieval", vault / ".chak-index")
    keys = [(hit["path"], hit["heading"]) for hit in results]
    assert len(keys) == len(set(keys))


def test_bm25_order_favours_the_rarer_term(tmp_path: Path) -> None:
    notes = {
        "alpha.md": "# Alpha\n\nalpha alpha alpha alpha alpha\n",
        "beta.md": "# Beta\n\nalpha\n",
        "gamma.md": "# Gamma\n\nalpha\n",
        "delta.md": "# Delta\n\nalpha\n",
        "zebra.md": "# Zebra\n\nzebra alpha\n",
    }
    write_notes(tmp_path, notes)
    index.build_index(tmp_path, pages(tmp_path, notes))
    results = index.search_index("alpha zebra", tmp_path / ".chak-index")
    assert results[0]["path"] == "zebra.md"
    assert results[0]["score"] > results[1]["score"]


def test_freshness_is_false_after_editing_a_note_and_true_right_after_a_build(vault: Path) -> None:
    index.build_index(vault, pages(vault))
    built = hashes(pages(vault))
    assert index.index_is_fresh(vault / ".chak-index", built) is True
    path = vault / "notes/rag.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nChunks also carry headers.\n",
                    encoding="utf-8")
    assert index.index_is_fresh(vault / ".chak-index", hashes(pages(vault))) is False
    index.build_index(vault, pages(vault))
    assert index.index_is_fresh(vault / ".chak-index", hashes(pages(vault))) is True


def test_search_on_a_missing_index_is_empty_and_does_not_raise(tmp_path: Path) -> None:
    assert index.search_index("anything at all", tmp_path / ".chak-index") == []
    assert index.index_is_fresh(tmp_path / ".chak-index", {}) is False
    assert index.search_index("anything at all", tmp_path / "nope") == []


def test_generation_pruning_leaves_at_most_keep_generations(vault: Path) -> None:
    for round_number in range(6):
        note = Note("notes/rag.md", "Chunking", f"# Chunking\n\nbuild round {round_number} chunk\n")
        index.build_index(vault, [note] + pages(vault, {k: v for k, v in NOTES.items()
                                                       if k != "notes/rag.md"}))
    generations = vault / ".chak-index" / "generations"
    assert len([p for p in generations.iterdir() if p.is_dir()]) <= index.KEEP_GENERATIONS


def test_meta_notes_never_rank(vault: Path) -> None:
    (vault / "wiki").mkdir()
    (vault / "wiki/log.md").write_text("# Log\n\nchunking chunking chunking\n", encoding="utf-8")
    items = pages(vault) + [Note("wiki/log.md", "Log", "# Log\n\nchunking chunking\n")]
    index.build_index(vault, items, meta=("wiki/log.md",))
    results = index.search_index("chunking", vault / ".chak-index")
    assert all(hit["path"] != "wiki/log.md" for hit in results)


def test_index_root_also_works_as_the_argument(vault: Path) -> None:
    index.build_index(vault, pages(vault))
    assert index.search_index("tomatoes", vault)[0]["path"] == "notes/garden.md"
