"""Tests for the store: config resolution, pages, and what is allowed to be read.

    python3 -m pytest tests/test_vault.py -q
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hermes"))

import vault  # noqa: E402


def write(root, relative, body):
    path = Path(root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


@pytest.fixture
def store(tmp_path):
    write(tmp_path, "notes/rag.md", """---
title: Chunking for retrieval
aliases: [chunk, chunking]
tags: [rag, retrieval]
---

# TL;DR

Documents are split before they are embedded, so the chunk decides what a model can
retrieve later from the same text.
""")
    write(tmp_path, "notes/kafka.md", "# Kafka\n\nKafka is a distributed log.\n")
    write(tmp_path, "notes/rag.sync-conflict-20240101-ABC.md",
          "---\ntitle: Chunking for retrieval\n---\n\nthe same note, twice\n")
    write(tmp_path, "notes/list.md", """---
title: List form
aliases:
  - first alias
  - second alias
tags:
  - #topic
---
body
""")
    write(tmp_path, ".obsidian/plugin.md", "# Plugin\n\nnever read\n")
    write(tmp_path, ".chak-index/chunk.md", "# Chunk\n\nnever read, it is the index itself\n")
    write(tmp_path, "templates/tpl.md", "# Template\n\nnever read\n")
    write(tmp_path, "private/heating.md", "---\ntitle: Heating\n---\n\nBoiler service booked.\n")
    write(tmp_path, "wiki/log.md", "# Log\n\ngenerated, answers nothing\n")
    write(tmp_path, "index.md", "# Vault\n\nroot index\n")
    return tmp_path


@pytest.fixture
def config(store):
    return vault.Config(
        root=store,
        registry="wiki/ontology.md",
        meta=("wiki/log.md", "wiki/catalog.md", "wiki/tag-index.md", "wiki/ontology.md"),
        meta_prefix=("wiki/logs/",),
        private_prefixes=("private/",),
        skip_dirs=(".git", ".obsidian", "templates", ".chak-index"),
    )


def page(pages, rel):
    return next(p for p in pages if p.rel == rel)


def isolate(monkeypatch, tmp_path, text=None):
    config_path = tmp_path / "settings" / "config.md"
    if text is not None:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(vault, "CONFIG_PATH", config_path)
    monkeypatch.delenv("CHAKSHU_ROOT", raising=False)
    return config_path


def test_explicit_root_beats_every_other_source(monkeypatch, tmp_path, store):
    isolate(monkeypatch, tmp_path, f"vault: {tmp_path / 'from-file'}\n")
    monkeypatch.setenv("CHAKSHU_ROOT", str(tmp_path / "from-env"))
    assert vault.load_config(store).root == store


def test_environment_beats_the_settings_file(monkeypatch, tmp_path):
    isolate(monkeypatch, tmp_path, f"vault: {tmp_path / 'from-file'}\n")
    env_root = tmp_path / "from-env"
    monkeypatch.setenv("CHAKSHU_ROOT", str(env_root))
    assert vault.load_config().root == env_root


def test_settings_file_beats_the_working_directory(monkeypatch, tmp_path):
    isolate(monkeypatch, tmp_path, f"vault: {tmp_path / 'from-file'}\n")
    monkeypatch.chdir(tmp_path)
    assert vault.load_config().root == tmp_path / "from-file"


def test_working_directory_is_the_last_resort(monkeypatch, tmp_path):
    isolate(monkeypatch, tmp_path)
    monkeypatch.chdir(tmp_path)
    assert vault.load_config().root.resolve() == tmp_path.resolve()


def test_settings_file_carries_the_other_fields(monkeypatch, tmp_path):
    isolate(monkeypatch, tmp_path, "\n".join([
        f"vault: {tmp_path}",
        "registry: concept/registry.md",
        "meta: a/log.md, a/catalog.md",
        "private: private/, work/",
        "index: .cache",
        "roots: notes, wiki",
        "",
    ]))
    cfg = vault.load_config()
    assert cfg.registry == "concept/registry.md"
    assert cfg.meta == ("a/log.md", "a/catalog.md")
    assert cfg.private_prefixes == ("private/", "work/")
    assert cfg.index_dir == ".cache"
    assert cfg.page_roots == ("notes", "wiki")


def test_no_rule_belongs_to_any_particular_vault(monkeypatch, tmp_path):
    isolate(monkeypatch, tmp_path, f"vault: {tmp_path}\n")
    cfg = vault.load_config()
    assert cfg.registry == ".chak-registry.md"
    assert cfg.meta == ()
    assert cfg.meta_prefix == ()
    assert cfg.private_prefixes == ()
    assert cfg.page_roots == ()
    assert cfg.duplicates == "skip"
    assert cfg.skip_dirs == (".git", ".obsidian", ".trash", ".chak-index")


def test_every_vault_rule_comes_from_the_settings_file(monkeypatch, tmp_path):
    isolate(monkeypatch, tmp_path, "\n".join([
        f"vault: {tmp_path}",
        "registry: house/registry.md",
        "meta: house/log.md, house/index.md",
        "meta_prefix: house/logs/",
        "private: secret/",
        "roots: notes, house",
        "duplicates: read",
        "",
    ]))
    cfg = vault.load_config()
    assert cfg.registry == "house/registry.md"
    assert cfg.meta == ("house/log.md", "house/index.md")
    assert cfg.meta_prefix == ("house/logs/",)
    assert cfg.private_prefixes == ("secret/",)
    assert cfg.page_roots == ("notes", "house")
    assert cfg.duplicates == "read"


def test_write_config_round_trips(tmp_path, store, monkeypatch):
    original = vault.Config(root=store, registry="reg.md", meta=("one.md",),
                            meta_prefix=("logs/",), private_prefixes=("secret/",),
                            index_dir=".idx", page_roots=("notes",), duplicates="read")
    target = tmp_path / "written" / "config.md"
    assert vault.write_config(original, target) == target
    monkeypatch.setattr(vault, "CONFIG_PATH", target)
    monkeypatch.delenv("CHAKSHU_ROOT", raising=False)
    assert vault.load_config() == original


def test_frontmatter_is_split_into_title_aliases_tags_and_body(store, config):
    rag = page(vault.iter_pages(store, config), "notes/rag.md")
    assert rag.title == "Chunking for retrieval"
    assert rag.aliases == ["chunk", "chunking"]
    assert rag.tags == ["rag", "retrieval"]
    assert rag.name == "rag"
    assert rag.fm.startswith("title:")
    assert rag.body.lstrip().startswith("# TL;DR")


def test_frontmatter_lists_may_be_indented(store, config):
    listed = page(vault.iter_pages(store, config), "notes/list.md")
    assert listed.aliases == ["first alias", "second alias"]
    assert listed.tags == ["topic"]


def test_title_falls_back_to_the_stem(store, config):
    kafka = page(vault.iter_pages(store, config), "notes/kafka.md")
    assert kafka.title == "kafka"
    assert kafka.fm == ""
    assert kafka.body.startswith("# Kafka")


def test_page_hash_is_the_sha256_of_the_file(store, config):
    rag = page(vault.iter_pages(store, config), "notes/rag.md")
    expected = hashlib.sha256(rag.path.read_bytes()).hexdigest()
    assert rag.source_hash == expected == vault.content_hash(rag.path)
    assert rag.mtime == rag.path.stat().st_mtime


def test_sync_conflict_copies_are_skipped(store, config):
    rels = [p.rel for p in vault.iter_pages(store, config)]
    assert "notes/rag.md" in rels
    assert not any("sync-conflict" in rel for rel in rels)
    assert vault.is_sync_conflict(store / "notes/rag.sync-conflict-20240101-ABC.md")


def test_hidden_generated_and_template_dirs_are_skipped(store, config):
    rels = {p.rel for p in vault.iter_pages(store, config)}
    assert ".obsidian/plugin.md" not in rels
    assert ".chak-index/chunk.md" not in rels
    assert "templates/tpl.md" not in rels


def test_the_root_index_is_included(store, config):
    assert "index.md" in {p.rel for p in vault.iter_pages(store, config)}


def test_page_roots_restrict_the_walk(store):
    config = vault.Config(root=store, page_roots=("notes",))
    rels = {p.rel for p in vault.iter_pages(store, config)}
    assert "notes/rag.md" in rels
    assert "private/heating.md" not in rels
    assert "index.md" in rels


def test_explicit_roots_override_the_configuration(store):
    config = vault.Config(root=store, page_roots=("notes",))
    rels = {p.rel for p in vault.iter_pages(store, config, roots=("wiki",))}
    assert "wiki/log.md" in rels
    assert "notes/rag.md" not in rels


def test_private_pages_ignore_meta_filtering(store, config):
    rels = {p.rel for p in vault.iter_private(store, config)}
    assert rels == {"private/heating.md"}


def test_the_two_walks_do_not_overlap(store, config):
    public = {p.rel for p in vault.iter_pages(store, config)}
    private = {p.rel for p in vault.iter_private(store, config)}
    assert "private/heating.md" not in public
    assert not public & private


def test_a_page_can_be_read_without_the_root(tmp_path):
    path = write(tmp_path, "notes/lonely.md", "---\ntitle: Lonely\n---\n\nbody text\n")
    page = vault.Page(path)
    assert page.rel == "lonely.md"
    assert page.title == "Lonely"
    assert page.body.strip() == "body text"


def test_meta_covers_exact_files_and_prefixes(config):
    assert vault.is_meta("wiki/log.md", config)
    assert vault.is_meta("wiki/ontology.md", config)
    assert vault.is_meta("wiki/logs/2026-01.md", config)
    assert not vault.is_meta("notes/rag.md", config)


def test_summary_prefers_the_tldr(store, config):
    rag = page(vault.iter_pages(store, config), "notes/rag.md")
    assert vault.summary_of(rag) == (
        "Documents are split before they are embedded, so the chunk decides what a model "
        "can retrieve later from the same text.")


def test_summary_falls_back_to_the_first_prose_paragraph(tmp_path):
    write(tmp_path, "notes/prose.md", """# Heading

| a | b |

A paragraph long enough to be a summary, because it says what the note is about in one
plain sentence without any markup around it.

Second paragraph.
""")
    prose = page(vault.iter_pages(tmp_path, vault.Config(root=tmp_path)), "notes/prose.md")
    assert vault.summary_of(prose).startswith("A paragraph long enough")
    assert not vault.summary_of(prose).startswith("|")


def test_summary_is_cut_to_the_requested_length(store, config):
    rag = page(vault.iter_pages(store, config), "notes/rag.md")
    assert len(vault.summary_of(rag, n=40)) <= 43


def test_short_note_has_no_summary(tmp_path):
    write(tmp_path, "notes/tiny.md", "too short\n")
    tiny = page(vault.iter_pages(tmp_path, vault.Config(root=tmp_path)), "notes/tiny.md")
    assert vault.summary_of(tiny) == "(no summary)"
