"""The rule this tool lives under: it knows Markdown, not somebody's vault.

Every custom rule — which folders are page roots, which pages are generated, which are
private, where the registry lives, whether duplicated files rank — belongs to the settings
file of the person running it. These tests fail the build if a single one of them creeps back
into the package as a default, and they prove that the same folder answers differently only
because a settings file said so.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "hermes"
CLI = PACKAGE / "cli.py"
sys.path.insert(0, str(PACKAGE))

import vault  # noqa: E402

FORBIDDEN = (
    "wiki/",
    "private/",
    "medha",
    "ontology",
    "catalog.md",
    "tag-index",
    "hermes-jev-skills",
)


def sources():
    return sorted(PACKAGE.glob("*.py"))


def test_no_folder_of_any_particular_vault_is_a_default():
    offenders = {}
    for path in sources():
        text = path.read_text(encoding="utf-8")
        for needle in FORBIDDEN:
            for match in re.finditer(re.escape(needle), text):
                line = text.count("\n", 0, match.start()) + 1
                offenders.setdefault(path.name, []).append((line, needle))
    assert not offenders, offenders


def test_no_absolute_path_of_any_machine_is_a_default():
    pattern = re.compile(r"(/mnt/[a-z]/|/home/[a-z]+/|C:\\\\Users)")
    offenders = {path.name: pattern.findall(path.read_text(encoding="utf-8"))
                 for path in sources()}
    assert not {name: hits for name, hits in offenders.items() if hits}


def test_the_config_object_starts_empty(tmp_path):
    config = vault.Config(root=tmp_path)
    assert config.meta == ()
    assert config.meta_prefix == ()
    assert config.private_prefixes == ()
    assert config.page_roots == ()
    assert config.registry == ".chak-registry.md"
    assert config.duplicates == "skip"


def build(root: Path) -> None:
    (root / "notes").mkdir(parents=True)
    (root / "private").mkdir()
    (root / "logs").mkdir()
    (root / "notes" / "rag.md").write_text(
        "---\ntitle: Chunking for retrieval\naliases: [chunk size]\n---\n\n# Chunking\n\n"
        "The chunk size decides what the model can retrieve later, and the header travels "
        "with the chunk.\n", encoding="utf-8")
    (root / "private" / "heating.md").write_text(
        "---\ntitle: Heating schedule\n---\n\n# Heating\n\nThe thermostat lowers the setpoint "
        "at midnight on a schedule.\n", encoding="utf-8")
    (root / "logs" / "log.md").write_text(
        "---\ntitle: Log\n---\n\nchunk size heating schedule thermostat\n", encoding="utf-8")
    (root / "notes" / "rag.sync-conflict-20260101-000000-AAAA.md").write_text(
        "---\ntitle: Chunking duplicate\n---\n\nchunk size duplicate copy\n", encoding="utf-8")


def run(home, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith("CHAK")}
    env["HOME"] = str(home)
    return subprocess.run([sys.executable, str(CLI)] + list(args), capture_output=True,
                          text=True, env=env, timeout=300)


def ask(home, root, question, *extra):
    result = run(home, "ask", question, "--root", str(root), "--json", "--no-cache", *extra)
    assert result.returncode in (0, 2, 3), result.stderr
    return json.loads(result.stdout)


def test_without_rules_every_folder_is_the_same_kind_of_folder(tmp_path):
    root = tmp_path / "vault"
    build(root)
    home = tmp_path / "home"
    home.mkdir()
    private = ask(home, root, "thermostat schedule midnight")
    assert private["matches"][0]["note"] == "private/heating.md"
    log = ask(home, root, "chunk size thermostat schedule")
    assert log["matches"], "nothing matched, so the walk read nothing"
    assert any(match["note"].startswith("logs/") for match in log["matches"])


def test_duplicates_rank_unless_the_settings_say_otherwise(tmp_path):
    root = tmp_path / "vault"
    build(root)
    home = tmp_path / "home"
    home.mkdir()
    default = ask(home, root, "duplicate copy chunk")
    notes = [match["note"] for match in default["matches"]]
    assert not any("sync-conflict" in note for note in notes)

    settings = tmp_path / "rules.md"
    settings.write_text(f"vault: {root}\nduplicates: read\n", encoding="utf-8")
    loose = ask(home, root, "duplicate copy chunk", "--config", str(settings))
    assert any("sync-conflict" in match["note"] for match in loose["matches"])


def test_the_same_folder_answers_differently_only_because_a_rule_says_so(tmp_path):
    root = tmp_path / "vault"
    build(root)
    home = tmp_path / "home"
    home.mkdir()
    question = "chunk size thermostat schedule"

    shape_a = ask(home, root, question)
    assert any(match["note"] == "logs/log.md" for match in shape_a["matches"])

    settings = tmp_path / "rules.md"
    settings.write_text(f"vault: {root}\nmeta: logs/log.md\nroots: notes\n", encoding="utf-8")
    shape_b = ask(home, root, question, "--config", str(settings))
    assert not any(match["note"] == "logs/log.md" for match in shape_b["matches"])
    assert not any(match["note"].startswith("private/") for match in shape_b["matches"])
    assert all(match["note"].startswith("notes/") for match in shape_b["matches"])

    declared = tmp_path / "declared.md"
    declared.write_text(f"vault: {root}\nprivate: private/\n", encoding="utf-8")
    shape_c = ask(home, root, question, "--config", str(declared))
    assert any(match["note"].startswith("private/") for match in shape_c["matches"])


def test_a_registry_is_a_setting_not_a_location(tmp_path):
    root = tmp_path / "vault"
    build(root)
    home = tmp_path / "home"
    home.mkdir()
    assert run(home, "registry", "build", "--root", str(root)).returncode == 0
    assert (root / ".chak-registry.md").exists()

    settings = tmp_path / "rules.md"
    settings.write_text(f"vault: {root}\nregistry: house/words.md\n", encoding="utf-8")
    assert run(home, "registry", "build", "--config", str(settings)).returncode == 0
    assert (root / "house" / "words.md").exists()


def test_a_certified_registry_is_never_overwritten_silently(tmp_path):
    root = tmp_path / "vault"
    build(root)
    home = tmp_path / "home"
    home.mkdir()
    certified = root / ".chak-registry.md"
    certified.write_text("a hand-certified table", encoding="utf-8")
    result = run(home, "registry", "build", "--root", str(root))
    assert result.returncode == 1
    assert "--force" in result.stderr
    assert certified.read_text(encoding="utf-8") == "a hand-certified table"
    assert run(home, "registry", "build", "--root", str(root), "--force").returncode == 0
