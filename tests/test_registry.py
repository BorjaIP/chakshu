"""Tests for the concept registry: parsing, owners, boosting and the bootstrap.

    python3 -m pytest tests/test_registry.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hermes"))

import registry  # noqa: E402
import vault  # noqa: E402

TABLE = """# Concepts

| concept | aliases | owner note | related | certified |
| --- | --- | --- | --- | --- |
| RAG | rag, retrieval augmented generation | notes/rag | [[chunking]] | 2026-01-01 |
| Chunking notes | chunking, chunk notes | notes/chunking |  | 2026-01-01 |
| Docker Compose | docker compose, compose | notes/docker-compose |  | 2026-01-01 |
| Docker | docker | notes/docker-compose |  | 2026-01-01 |
| Vector store | vector database index | notes/rag |  | 2026-01-01 |
"""


def write(root, relative, body):
    path = Path(root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


@pytest.fixture
def store(tmp_path):
    write(tmp_path, "notes/rag.md", """---
title: Chunking for retrieval
aliases: [rag, retrieval augmented generation]
---

Documents are split before they are embedded, and the chunk decides what a model can
retrieve later from the same text.
""")
    write(tmp_path, "notes/chunking.md", """---
title: Chunking notes
aliases: [chunking, chunk notes]
---

Chunk notes into pieces small enough to embed, then keep their headers.
""")
    write(tmp_path, "notes/docker-compose.md", """---
title: Docker Compose
aliases: [compose]
---

Compose runs multi-container applications from one file.
""")
    write(tmp_path, "notes/pipe.md", """---
title: Pipes | bars
aliases: [a|b, c, d]
---
body
""")
    write(tmp_path, "wiki/ontology.md", TABLE)
    return tmp_path


@pytest.fixture
def config(store):
    return vault.Config(
        root=store,
        registry="wiki/ontology.md",
        meta=("wiki/log.md",),
        private_prefixes=("private/",),
    )


@pytest.fixture
def pages(store, config):
    return vault.iter_pages(store, config)


def test_missing_registry_is_not_an_error(tmp_path):
    config = vault.Config(root=tmp_path, registry="wiki/ontology.md")
    assert registry.load_registry(tmp_path, config) == []


def test_registry_rows_resolve_owner_and_related(store, config):
    concepts = registry.load_registry(store, config)
    by_name = {c["concept"]: c for c in concepts}
    assert set(by_name) == {"RAG", "Chunking notes", "Docker Compose", "Docker", "Vector store"}
    assert by_name["RAG"]["owner"] == "notes/rag"
    assert by_name["RAG"]["related"] == ["notes/chunking"]
    assert by_name["RAG"]["aliases"] == ["rag", "retrieval augmented generation"]


def test_rows_without_a_concept_are_skipped(tmp_path):
    write(tmp_path, "wiki/ontology.md", """| concept | aliases | owner note | related | certified |
| --- | --- | --- | --- | --- |
|  | nothing | notes/x |  |  |
| RAG | rag | notes/x |  |  |
""")
    write(tmp_path, "notes/x.md", "body\n")
    concepts = registry.load_registry(tmp_path, vault.Config(root=tmp_path, registry="wiki/ontology.md"))
    assert [c["concept"] for c in concepts] == ["RAG"]


def test_broken_rows_are_skipped_gracefully(tmp_path):
    write(tmp_path, "wiki/ontology.md", """| concept | aliases | owner note |
| --- | --- | --- |
| RAG | rag | notes/x | extra cell |
| Chunking | chunk | notes/x |
""")
    write(tmp_path, "notes/x.md", "body\n")
    concepts = registry.load_registry(tmp_path, vault.Config(root=tmp_path, registry="wiki/ontology.md"))
    assert [c["concept"] for c in concepts] == ["Chunking"]


def test_resolve_owner_by_relative_path_and_by_stem(store):
    index = registry.note_index(store)
    assert registry.resolve_owner("notes/rag", index, store) == "notes/rag"
    assert registry.resolve_owner("`notes/docker-compose`", index, store) == "notes/docker-compose"
    assert registry.resolve_owner("Chunking", index, store) == "notes/chunking"
    assert registry.resolve_owner("nowhere/at/all", index, store) == ""
    assert registry.resolve_owner("", index, store) == ""


def test_split_aliases_keeps_commas_inside_parentheses():
    assert registry.split_aliases("Fresh, not frozen (kept, cold), cold") == [
        "fresh", "not frozen (kept, cold)", "cold"]


def test_expand_boosts_the_owner_of_a_long_alias(store, config, pages):
    concepts = registry.load_registry(store, config, pages)
    hits, boost = registry.expand("how do I use retrieval augmented generation", concepts, pages)
    assert hits == ["RAG"]
    assert boost["notes/rag"] == 5.0
    assert boost["notes/chunking"] == pytest.approx(1.25)


def test_expand_weights_a_short_alias_low(store, config, pages):
    concepts = registry.load_registry(store, config, pages)
    hits, boost = registry.expand("what is rag", concepts, pages)
    assert hits == ["RAG"]
    assert boost["notes/rag"] == 1.5


def test_expand_weights_a_medium_alias_at_four(store, config, pages):
    concepts = registry.load_registry(store, config, pages)
    hits, boost = registry.expand("docker basics", concepts, pages)
    assert hits == ["Docker"]
    assert boost["notes/docker-compose"] == 4.0


def test_the_specific_concept_beats_the_general_one(store, config, pages):
    concepts = registry.load_registry(store, config, pages)
    hits, boost = registry.expand("how do I run docker compose for two services", concepts, pages)
    assert hits == ["Docker Compose"]
    assert boost == {"notes/docker-compose": 5.0}


def test_an_alias_matches_on_terms_with_half_the_overlap(store, config, pages):
    concepts = registry.load_registry(store, config, pages)
    hits, boost = registry.expand("chunk the notes into pieces", concepts, pages)
    assert hits == ["Chunking notes"]
    assert boost == {"notes/chunking": 4.0}


def test_an_alias_needs_two_terms_and_half_of_them(store, config, pages):
    concepts = registry.load_registry(store, config, pages)
    hits, boost = registry.expand("vector search quality", concepts, pages)
    assert hits == []
    assert boost == {}


def test_expand_ignores_a_question_that_touches_nothing(store, config, pages):
    concepts = registry.load_registry(store, config, pages)
    assert registry.expand("paella valenciana", concepts, pages) == ([], {})


def test_build_registry_round_trips_through_parse_rows(pages):
    document = registry.build_registry(pages)
    rows = registry.parse_rows(document)
    assert len(rows) == sum(1 for page in pages if vault.has_title(page))
    assert all(set(row) >= {"concept", "aliases", "owner note", "related", "certified"}
               for row in rows)
    titles = {row["concept"] for row in rows}
    assert "Pipes | bars" in titles
    assert all(row["certified"] == "no" for row in rows)


def test_build_registry_is_loadable_and_owner_paths_are_naked(pages, store, config):
    document = registry.build_registry(pages)
    path = write(store, "built.md", document)
    config = vault.Config(root=store, registry="built.md")
    concepts = registry.load_registry(store, config, pages)
    rag = next(c for c in concepts if c["concept"] == "Chunking for retrieval")
    assert rag["owner"] == "notes/rag"
    assert rag["aliases"] == ["rag", "retrieval augmented generation"]
    assert rag["related"] == []
    assert "owner note" in document and "| --- |" in document
    assert path.is_file()


def test_build_registry_mentions_that_a_human_certifies(pages):
    document = registry.build_registry(pages, certified="2026-01-01")
    assert "human" in document.lower()
    assert all(row["certified"] == "2026-01-01" for row in registry.parse_rows(document))


def test_validate_flags_an_owner_that_does_not_exist(store):
    rows = registry.parse_rows(TABLE.replace("notes/rag", "notes/missing", 1))
    rows = [row for row in rows if "concept" in row]
    problems, concepts, aliases = registry.validate(rows, store)
    assert any("does not exist" in problem for problem in problems)
    assert concepts == 5
    assert aliases >= 5
