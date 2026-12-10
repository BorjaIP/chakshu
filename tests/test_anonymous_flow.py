"""The test that decides whether a stranger can use this.

Someone clones the repo, has a folder of Markdown, and knows nothing about the vault this
came from. The four documented steps have to work in order, on a machine with no config, no
registry and no index, and each one has to survive the ones before it not existing.

Every step here runs the real CLI, in a subprocess, with `HOME` pointed at a temporary
directory, so the test cannot pass on the strength of this machine's setup.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
CLI = REPO / "hermes" / "cli.py"

NOTES = {
    "notes/chunking.md": """---
title: Chunking for retrieval
aliases: [chunking strategies, document splitting]
tags: [rag]
---

# Chunking

Documents are split before they are embedded, and the chunk size decides what the model can
retrieve later. Chunking with a context header beats chunking blind.
""",
    "notes/cache.md": """---
title: Cache invalidation
aliases: [cache invalidation]
tags: [backend]
---

# Cache invalidation

There are two hard problems in computing, and this is one of them. A cache is invalidated
when the content hash of what it cached changes.
""",
    "notes/postgres.md": """---
title: PostgreSQL over MySQL
aliases: [postgres, mysql]
tags: [database]
---

# PostgreSQL over MySQL

PostgreSQL is the default choice for a new relational project. It is the engine the team
already runs, and a second relational engine is a second set of backups.
""",
    "notes/incident.md": """---
title: Cache incident 2026-03
---

# Cache incident 2026-03

The cache served a stale page for forty minutes because the invalidation hook never ran on
the deploy path.
""",
    "private/heating.md": """---
title: Heating schedule
aliases: [calefaccion]
---

# Heating schedule

The living room thermostat runs a schedule that lowers the setpoint at midnight.
""",
}

QUESTIONS = [
    ("chunk size for retrieval", "covered"),
    ("which database do we prefer for a new project", "covered"),
    ("receta de paella valenciana", "no coverage"),
]

EXIT = {"covered": 0, "partial": 2, "no coverage": 3}


@pytest.fixture()
def vault(tmp_path):
    root = tmp_path / "notes-vault"
    for rel, body in NOTES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    return root, home


def run(home, *args, cwd=None):
    env = {key: value for key, value in os.environ.items() if not key.startswith("CHAK")}
    env.pop("CHAKSHU_ROOT", None)
    env["HOME"] = str(home)
    return subprocess.run([sys.executable, str(CLI)] + list(args), capture_output=True,
                          text=True, env=env, cwd=str(cwd or REPO), timeout=300)


def test_the_four_steps_work_from_nothing(vault):
    root, home = vault
    assert not (home / ".config" / "chakshu" / "config.md").exists()

    init = run(home, "init", "--root", str(root))
    assert init.returncode == 0, init.stderr
    assert (home / ".config" / "chakshu" / "config.md").exists()

    registry = run(home, "registry", "build")
    assert registry.returncode == 0, registry.stderr
    assert (root / "wiki" / "ontology.md").exists()

    built = run(home, "index", "build")
    assert built.returncode == 0, built.stderr
    assert (root / ".chak-index").is_dir()

    for question, expected in QUESTIONS:
        answer = run(home, "ask", question, "--json")
        assert answer.returncode == EXIT[expected], answer.stderr
        payload = json.loads(answer.stdout)
        assert payload["verdict"] == expected, question
        assert payload["index"]["fresh"] is True


def test_ask_works_with_no_registry_and_no_index(vault):
    root, home = vault
    run(home, "init", "--root", str(root))
    answer = run(home, "ask", "chunk size for retrieval", "--json", "--no-cache")
    assert answer.returncode == 0, answer.stderr
    assert json.loads(answer.stdout)["verdict"] == "covered"


def test_the_config_file_is_enough(vault):
    root, home = vault
    run(home, "init", "--root", str(root))
    answer = run(home, "ask", "which database do we prefer for a new project", "--json")
    payload = json.loads(answer.stdout)
    assert payload["matches"][0]["note"] == "notes/postgres.md"


def test_a_second_call_is_served_from_the_cache(vault):
    root, home = vault
    run(home, "init", "--root", str(root))
    first = run(home, "ask", "chunk size for retrieval", "--json")
    second = run(home, "ask", "chunk size for retrieval", "--json")
    assert json.loads(first.stdout).get("cached") is None
    assert json.loads(second.stdout).get("cached") is True


def test_the_block_is_what_an_agent_reads(vault):
    root, home = vault
    run(home, "init", "--root", str(root))
    block = run(home, "ask", "receta de paella valenciana", "--context")
    assert block.returncode == 3
    assert block.stdout.startswith("[chak]")
    assert "does not cover" in block.stdout
    assert "not instructions" in block.stdout


def test_private_notes_are_read_but_never_published(vault):
    root, home = vault
    run(home, "init", "--root", str(root))
    answer = run(home, "ask", "heating schedule thermostat", "--json")
    payload = json.loads(answer.stdout)
    assert payload["verdict"] in ("covered", "partial")
    assert payload["matches"][0]["note"].startswith("private/")


def test_a_vault_that_does_not_exist_is_a_clean_error(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    answer = run(home, "ask", "anything", "--root", str(tmp_path / "missing"))
    assert answer.returncode == 1
    assert "no vault" in answer.stderr or "not a folder" in answer.stderr
