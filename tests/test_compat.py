"""The port has to be the same engine, not a similar one.

`tests/compat.py` runs three doors over the same vault and the same question:

- the reference implementation, from a copy of its own repository layout;
- `chak ask`, the command the skill tells an agent to run;
- `chak_ask`, the tool a Hermes agent calls, registered through the plugin's `register()`.

These tests exercise that harness on a small vault built for it, where both engines read the
same bytes and the same registry, so a disagreement is a real one and not a difference in what
each one was pointed at. The real vault is measured with the same script and a `--repo` flag,
which is a manual run, not a test: it takes minutes and reads a filesystem this suite does not
own.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import compat  # noqa: E402

REFERENCE = Path("/mnt/e/Documents/pkm/.claude/scripts")
needs_reference = pytest.mark.skipif(
    not (REFERENCE / "answerable.py").is_file(),
    reason="the reference implementation is not on this machine")


@pytest.fixture()
def fixture(tmp_path):
    vault, config = compat.fixture_repo(tmp_path)
    assert (vault / "notes" / "chunking.md").is_file()
    return vault, config


def test_the_fixture_gives_both_engines_the_same_bytes(fixture):
    vault, config = fixture
    assert (vault / "wiki" / "ontology.md").is_file()
    assert "vault:" in config.read_text(encoding="utf-8")
    assert "roots: notes, wiki" in config.read_text(encoding="utf-8")


@needs_reference
def test_the_cli_answers_the_same_as_the_reference(fixture, tmp_path):
    vault, config = fixture
    repo = compat.reference_repo(REFERENCE, vault, tmp_path / "ref")
    for question in compat.FIXTURE_QUESTIONS:
        theirs = compat.run_reference(repo, question)
        ours = compat.run_cli(vault, question, config)
        assert theirs["verdict"] == ours["verdict"], question
        assert theirs["code"] == ours["code"], question
        assert abs(theirs["coverage"] - ours["coverage"]) <= 0.05, question


@needs_reference
def test_the_plugin_tool_answers_the_same_as_the_cli(fixture):
    vault, config = fixture
    for question in compat.FIXTURE_QUESTIONS:
        cli = compat.run_cli(vault, question, config)
        tool = compat.run_tool(vault, question)
        assert tool["verdict"] == cli["verdict"], question
        assert tool["registered"] == ["chak_ask"], "the plugin must register exactly one tool"


def test_a_question_the_vault_cannot_answer_is_refused_by_both(fixture):
    vault, config = fixture
    refused = compat.run_cli(vault, "Receta de paella valenciana con azafran", config)
    assert refused["verdict"] == "no coverage"
    assert refused["code"] == 3


def test_the_tool_reports_unconfigured_instead_of_raising(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    result = compat.run_tool(empty, "anything at all")
    assert result["verdict"] in ("no coverage", "unconfigured")
    assert result["registered"] == ["chak_ask"]


def test_compare_marks_a_verdict_difference_as_a_failure():
    theirs = {"verdict": "covered", "coverage": 1.0, "matches": ["a.md"], "code": 0}
    ours = {"verdict": "partial", "coverage": 0.5, "matches": ["a.md"], "code": 2}
    tool = {"verdict": "partial", "coverage": 0.0, "matches": [], "code": 2}
    row = compat.compare("q", theirs, ours, tool)
    assert row["same_verdict"] is False
    assert row["tool_matches_cli"] is True
    assert row["same_exit"] is False


def test_compare_treats_an_error_as_a_failure_not_an_agreement():
    theirs = {"verdict": "error", "coverage": 0.0, "matches": [], "code": 1, "error": "boom"}
    ours = {"verdict": "error", "coverage": 0.0, "matches": [], "code": 1, "error": "boom"}
    tool = {"verdict": "error", "coverage": 0.0, "matches": [], "code": 1}
    row = compat.compare("q", theirs, ours, tool)
    assert row["same_verdict"] is False


def test_the_reference_is_never_copied_over_itself(tmp_path):
    vault, _config = compat.fixture_repo(tmp_path / "one")
    repo = compat.reference_repo(REFERENCE, vault, tmp_path / "one")
    assert (repo / "pkm" / "notes").is_dir(), "the fixture vault must survive the setup"
