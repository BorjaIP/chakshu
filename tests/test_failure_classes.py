"""The four ways a real vault broke this reader, frozen as fixtures.

Each case is a port of an incident: a note outside the lens, duplicated files that
ranked, a question made of words every note already has, and a long question with no
owner note. The assertion is the record; a green run means the incident cannot come
back silently.

    python -m pytest tests/test_failure_classes.py -q
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / "hermes"
CLI = PACKAGE / "cli.py"
sys.path.insert(0, str(PACKAGE))

import answer
import vault


def write(root, relative, body):
    path = Path(root) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def run(home, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith("CHAK")}
    env["HOME"] = str(home)
    return subprocess.run([sys.executable, str(CLI)] + list(args), capture_output=True,
                          text=True, env=env, timeout=300)


PROJECT_GUIDE = """---
title: Storage guide
---

# Storage

The storage engine keeps every document on disk and this guide explains it.
"""

PROJECT_DECISION = """---
title: Storage engine decision
aliases: [storage engine decision]
---

# Decision

The alpha review chose the storage engine, and the decision is final.
"""


@pytest.fixture()
def project_tree(tmp_path):
    root = tmp_path / "vault"
    write(root, "notes/guide.md", PROJECT_GUIDE)
    write(root, "projects/alpha/notes/decision.md", PROJECT_DECISION)
    home = tmp_path / "home"
    home.mkdir()
    return root, home


def test_a_project_note_is_found_when_the_whole_vault_is_walked(project_tree):
    root, _home = project_tree
    payload, _code = answer.solve(root, vault.Config(root=root), "storage engine decision")
    assert "projects/alpha/notes/decision.md" in [match["note"] for match in payload["matches"]]


def test_a_configured_root_hides_the_project_note_and_the_answer_says_so(tmp_path, project_tree):
    """The note is not in the answer, and the answer says which folder it did not look at."""
    root, _home = project_tree
    settings = tmp_path / "rules.md"
    settings.write_text("vault: %s\nroots: notes\n" % root, encoding="utf-8")
    config = vault.load_config(root, settings)
    payload, _code = answer.solve(root, config, "storage engine decision")
    notes = [match["note"] for match in payload["matches"]]
    assert "projects/alpha/notes/decision.md" not in notes

    report = vault.lens_report(root, config)
    assert report["searched"] == ["notes"]
    assert "projects" in report["outside"]


SYNC_SENTENCE = "the canary rollout restarted twice before the deploy passed"
REAL_LOG = "the canary rollout passed on the third attempt after the deploy"


@pytest.fixture()
def duplicated_logs(tmp_path):
    root = tmp_path / "vault"
    write(root, "logs/log.md", "---\ntitle: Log\n---\n\n%s\n" % REAL_LOG)
    for hour in range(8):
        name = "logs/log.sync-conflict-20260101-%06d-AAAA.md" % (100000 + hour)
        write(root, name, "---\ntitle: Log\n---\n\n%s\n" % SYNC_SENTENCE)
    home = tmp_path / "home"
    home.mkdir()
    return root, home


def test_duplicated_files_never_rank_by_default(duplicated_logs):
    root, _home = duplicated_logs
    payload, _code = answer.solve(root, vault.Config(root=root), "canary rollout deploy")
    notes = [match["note"] for match in payload["matches"]]
    assert notes
    assert not any("sync-conflict" in note for note in notes)
    assert "logs/log.md" in notes


def test_duplicates_rank_when_the_settings_say_read(tmp_path, duplicated_logs):
    root, home = duplicated_logs
    settings = tmp_path / "rules.md"
    settings.write_text("vault: %s\nduplicates: read\n" % root, encoding="utf-8")
    result = run(home, "ask", "canary rollout deploy", "--root", str(root),
                 "--config", str(settings), "--json", "--no-cache")
    assert result.returncode in (0, 2, 3), result.stderr
    payload = json.loads(result.stdout)
    assert any("sync-conflict" in match["note"] for match in payload["matches"])


TRANSCRIPT = """---
title: Transcript %d
---

# Transcript

dos sola en la casa que es de la familia, dos sola otra vez, dos sola siempre.
dos sola en la casa que es de la familia, dos sola otra vez, dos sola siempre.
dos sola en la casa que es de la familia, dos sola otra vez, dos sola siempre.
"""


@pytest.fixture()
def transcripts(tmp_path):
    root = tmp_path / "vault"
    for number in range(6):
        write(root, "transcripts/t%02d.md" % number, TRANSCRIPT % number)
    home = tmp_path / "home"
    home.mkdir()
    return root, home


def test_a_short_word_every_note_has_cannot_decide_an_answer(transcripts):
    """`dos sola` must not be answered from transcripts that all contain the words."""
    root, _home = transcripts
    payload, _code = answer.solve(root, vault.Config(root=root), "dos sola")
    top_three = [match["note"] for match in payload["matches"][:3]]
    assert payload["verdict"] == "no coverage" or not any(
        note.startswith("transcripts/") for note in top_three)


def test_a_question_of_only_stopwords_refuses_to_answer(transcripts):
    root, _home = transcripts
    config = vault.Config(root=root)
    for question in ("de la", "que es"):
        payload, _code = answer.solve(root, config, question)
        assert payload["verdict"] == "no coverage", question
        assert payload["matches"] == [], question


COOKING = {
    "recipes/bread.md": """---
title: Sourdough bread
---

# Sourdough bread

Flour, water, salt and a live starter rest overnight, then the dough bakes in a hot oven.
""",
    "recipes/stock.md": """---
title: Chicken stock
---

# Chicken stock

Bones, onion and water simmer for hours until the stock tastes of the bird.
""",
}

QUESTION = ("how do i configure the kubernetes ingress controller with cert manager and "
            "automatic lets encrypt certificates for the staging cluster")


@pytest.fixture()
def cooking_vault(tmp_path):
    root = tmp_path / "vault"
    for relative, body in COOKING.items():
        write(root, relative, body)
    home = tmp_path / "home"
    home.mkdir()
    return root, home


def test_a_twenty_word_question_with_no_owner_is_never_covered(cooking_vault):
    root, home = cooking_vault
    assert len(QUESTION.split()) == 20

    payload, _code = answer.solve(root, vault.Config(root=root), QUESTION)
    assert payload["verdict"] != "covered"
    assert payload["coverage"] < 0.6
    assert payload["matches"] == []
    assert payload["cost"]["matched_sections"] == 0
    assert payload["cost"]["estimated_tokens"] == 0

    result = run(home, "ask", QUESTION, "--root", str(root), "--json", "--no-cache")
    assert result.returncode == 3, result.stderr
    cli = json.loads(result.stdout)
    assert cli["verdict"] == "no coverage"
    assert cli["cost"]["matched_sections"] == 0
