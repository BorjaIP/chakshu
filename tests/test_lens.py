"""Tests for the lens: what a lookup searched, what it skipped, and what it never saw.

A verdict computed over half a vault is not a wrong answer, it is an answer about a different
question. These tests hold `lens_report` to naming the gap instead of leaving it implicit.

    python3 -m pytest tests/test_lens.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hermes"))

import cli  # noqa: E402
import vault  # noqa: E402

EXIT = {"covered": 0, "partial": 2, "no coverage": 3}


def write(root, relative, body="# note\n\nbody\n"):
    path = Path(root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


@pytest.fixture
def store(tmp_path):
    write(tmp_path, "notes/chunking.md", """---
title: Chunking for retrieval
aliases: [chunking, document splitting]
tags: [rag]
---

# TL;DR

Documents are split before they are embedded, so the chunk decides what retrieval can find
later from the same text.
""")
    write(tmp_path, "notes/chunking.sync-conflict-20240101-ABC.md", "# Chunking\n\nsame note twice\n")
    write(tmp_path, "notes/.draft.md")
    write(tmp_path, "private/heating.md", "---\ntitle: Heating\n---\n\nThe thermostat runs.\n")
    write(tmp_path, "wiki/log.md")
    write(tmp_path, "wiki/logs/2026-01.md")
    write(tmp_path, "templates/x.md")
    write(tmp_path, ".chak-index/chunk.md")
    return tmp_path


@pytest.fixture
def config(store):
    return vault.Config(
        root=store,
        meta=("wiki/log.md",),
        meta_prefix=("wiki/logs/",),
        private_prefixes=("private/",),
        page_roots=("notes", "wiki", "templates", "medha"),
        skip_dirs=(".git", ".obsidian", "templates", ".chak-index"),
    )


def reasons(report):
    return {row["path"]: row["reason"] for row in report["excluded"]}


def test_searched_is_what_the_settings_permit(store, config):
    assert vault.lens_report(store, config)["searched"] == ["notes", "private", "templates", "wiki"]


def test_excluded_names_the_rule_that_fires_for_each_path(store, config):
    found = reasons(vault.lens_report(store, config))
    assert found["wiki/log.md"] == "meta"
    assert found["wiki/logs"] == "meta_prefix"
    assert found["private"] == "private"
    assert found["templates"] == "skip_dir"
    assert found["notes/chunking.sync-conflict-20240101-ABC.md"] == "duplicate"
    assert found["notes/.draft.md"] == "hidden"


def test_a_configured_root_that_does_not_exist_is_missing(store, config):
    report = vault.lens_report(store, config)
    assert report["missing"] == ["medha"]
    assert "medha" not in report["searched"]


def test_passed_roots_replace_the_configured_ones(store, config):
    report = vault.lens_report(store, config, roots=("notes",))
    assert report["searched"] == ["notes", "private"]
    assert report["missing"] == []


def test_without_settings_the_whole_vault_is_one_lens(store):
    report = vault.lens_report(store, vault.Config(root=store))
    assert report["searched"] == ["."]
    assert report["missing"] == []
    assert reasons(report) == {
        ".chak-index": "index",
        "notes/.draft.md": "hidden",
        "notes/chunking.sync-conflict-20240101-ABC.md": "duplicate",
    }


def test_duplicates_read_keeps_the_second_copy(store):
    report = vault.lens_report(store, vault.Config(root=store, duplicates="read"))
    assert "duplicate" not in reasons(report).values()


def test_a_vault_that_does_not_exist_reports_missing_instead_of_raising(tmp_path, config):
    report = vault.lens_report(tmp_path / "gone", config)
    assert report["searched"] == []
    assert report["excluded"] == []
    assert report["missing"] == ["medha", "notes", "private", "templates", "wiki"]


def test_a_missing_root_warns_on_stderr_and_the_answer_still_comes(tmp_path, store, capsys):
    settings = tmp_path / "settings" / "config.md"
    settings.parent.mkdir()
    settings.write_text("vault: %s\nroots: notes, medha\n" % store, encoding="utf-8")

    code = cli.main(["ask", "chunking for retrieval", "--config", str(settings),
                     "--json", "--no-cache"])
    out, err = capsys.readouterr()
    payload = json.loads(out)

    assert payload["verdict"] == "covered"
    assert code == EXIT[payload["verdict"]]
    assert out.lstrip().startswith("{") and out.rstrip().endswith("}")
    assert "medha" in err and "not searched" in err
    assert len(err.strip().splitlines()) == 1
    assert "not searched" not in out
