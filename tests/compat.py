#!/usr/bin/env python3
"""Is the port the same engine as the one already running against a vault?

Two doors are compared against the reference implementation, on the same bytes and the same
questions:

| Door | What it is |
|---|---|
| `chak ask` | the CLI the skill tells an agent to run |
| `chak_ask` | the tool a Hermes agent calls, through the plugin's own `register()` |

The reference is `answerable.py`, run from a copy of its own repository layout, read-only. A
verdict that differs is a failure; a coverage difference inside the tolerance and a different
top note are printed as findings, because the two engines do not walk identical folders.

    python3 tests/compat.py --vault /path/to/vault --scripts /path/to/repo/.claude/scripts
    python3 tests/compat.py --fixture            # a temp vault both engines can read equally
    python3 tests/compat.py --vault V --scripts S --config ~/.config/chakshu/config.md --json
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
CLI = REPO / "hermes" / "cli.py"
QUESTIONS = HERE / "eval" / "queries.jsonl"
FIXTURE_QUESTIONS = (
    "How should documents be chunked before embedding?",
    "How do we back up the database?",
    "How does the hiring loop work?",
    "What is the heating schedule?",
    "Receta de paella valenciana con azafran",
)
TOLERANCE = 0.05
SCRIPT_FILES = ("answerable.py", "pkmlib.py", "ontology.py", "index.py", "cache.py", "briefs.py")
VERDICTS = {"none": "no coverage", "no coverage": "no coverage", "partial": "partial",
            "covered": "covered"}
EXIT = {"covered": 0, "partial": 2, "no coverage": 3}


def questions(path=QUESTIONS, limit=None):
    """The tuning questions, held-back rows excluded: a compat run is not a tuning run."""
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("held_back"):
            continue
        rows.append(row["q"])
    return rows[:limit] if limit else rows


def reference_repo(scripts: Path, vault: Path, workdir=None) -> Path:
    """A repository layout the reference recognises: its scripts, and the vault under `pkm/`."""
    repo = Path(workdir) if workdir else Path(tempfile.mkdtemp(prefix="chak-compat-"))
    (repo / ".claude" / "scripts").mkdir(parents=True, exist_ok=True)
    for name in SCRIPT_FILES:
        shutil.copy(Path(scripts) / name, repo / ".claude" / "scripts" / name)
    target = repo / "pkm"
    if vault.resolve() == target.resolve():
        return repo
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(vault, target, ignore=shutil.ignore_patterns(".chak-index", ".git"))
    return repo


def run_reference(repo: Path, question: str) -> dict:
    proc = subprocess.run([sys.executable, ".claude/scripts/answerable.py", "--json", "--no-cache",
                           question], cwd=str(repo), capture_output=True, text=True, timeout=900)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"verdict": "error", "coverage": 0.0, "matches": [], "code": proc.returncode,
                "error": (proc.stderr or proc.stdout)[-300:]}
    return {"verdict": VERDICTS.get(payload.get("verdict"), payload.get("verdict")),
            "coverage": float(payload.get("coverage") or 0.0),
            "matches": [match.get("note") for match in payload.get("matches") or []],
            "code": proc.returncode}


def run_cli(vault: Path, question: str, config=None) -> dict:
    command = [sys.executable, str(CLI), "ask", question, "--root", str(vault), "--json",
               "--no-cache"]
    if config:
        command += ["--config", str(config)]
    proc = subprocess.run(command, capture_output=True, text=True, timeout=900)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"verdict": "error", "coverage": 0.0, "matches": [], "code": proc.returncode,
                "error": (proc.stderr or proc.stdout)[-300:]}
    return {"verdict": payload.get("verdict"), "coverage": float(payload.get("coverage") or 0.0),
            "matches": [match.get("note") for match in payload.get("matches") or []],
            "code": proc.returncode, "payload": payload}


def run_tool(vault: Path, question: str) -> dict:
    """The Hermes tool, through the plugin's own register(), as an agent would call it."""
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / "hermes"))
    import importlib

    hermes = importlib.import_module("hermes")

    class Context:
        def __init__(self):
            self.tools = {}
            self.hooks = []

        def register_tool(self, name, toolset, schema, handler, description):
            self.tools[name] = handler

        def register_hook(self, name, handler):
            self.hooks.append(name)

        def get_config(self, key, default=None):
            return {"vault": str(vault), "auto_hook": False, "min_coverage": 0.6}.get(key, default)

    context = Context()
    hermes.register(context)
    raw = context.tools["chak_ask"]({"question": question})
    payload = json.loads(raw) if isinstance(raw, str) else raw
    verdict = payload.get("verdict")
    return {"verdict": VERDICTS.get(verdict, verdict), "coverage": 0.0, "matches": [],
            "code": EXIT.get(verdict, 1), "payload": payload, "registered": sorted(context.tools)}


def compare(question: str, theirs: dict, ours: dict, tool: dict) -> dict:
    failed = "error" in (theirs["verdict"], ours["verdict"], tool["verdict"])
    same_verdict = (not failed) and theirs["verdict"] == ours["verdict"]
    tool_matches_cli = (not failed) and tool["verdict"] == ours["verdict"]
    overlap = len(set(theirs["matches"][:5]) & set(ours["matches"][:5]))
    return {
        "question": question,
        "reference": theirs["verdict"], "cli": ours["verdict"], "tool": tool["verdict"],
        "reference_coverage": round(theirs["coverage"], 3),
        "cli_coverage": round(ours["coverage"], 3),
        "same_verdict": same_verdict,
        "tool_matches_cli": tool_matches_cli,
        "same_exit": theirs["code"] == ours["code"],
        "top_same": (theirs["matches"][:1] or [None]) == (ours["matches"][:1] or [None]),
        "top5_overlap": "%d/5" % overlap,
        "reference_top": (theirs["matches"][:1] or [None])[0],
        "cli_top": (ours["matches"][:1] or [None])[0],
        "error": theirs.get("error") or ours.get("error") or "",
    }


def fixture_repo(workdir) -> tuple[Path, Path]:
    """A vault both engines read equally: `notes/`, `private/`, and a registry in `wiki/`."""
    root = Path(workdir)
    vault = root / "pkm"
    (vault / "notes").mkdir(parents=True, exist_ok=True)
    (vault / "private").mkdir(parents=True, exist_ok=True)
    (vault / "wiki").mkdir(parents=True, exist_ok=True)
    sample = {
        "notes/chunking.md": "---\ntitle: Chunking strategies\naliases: [chunk size]\n---\n\n"
                             "# Chunking\n\nChunk size follows the question: definitions want "
                             "small chunks, procedures want large ones.\n",
        "notes/backups.md": "---\ntitle: Backups with restic\n---\n\n# Backups\n\nEvery night "
                            "restic pushes an encrypted snapshot to object storage, key held "
                            "outside the cluster.\n",
        "notes/hiring.md": "---\ntitle: The hiring loop\n---\n\n# The hiring loop\n\nEvery "
                           "interviewer writes feedback before the debrief, and the loop closes "
                           "with a written decision.\n",
        "private/heating.md": "---\ntitle: Heating schedule\n---\n\n# Heating\n\nThe thermostat "
                              "lowers the setpoint at midnight on a schedule.\n",
        "wiki/log.md": "---\ntitle: Log\n---\n\nchunking backups hiring heating\n",
    }
    for rel, body in sample.items():
        path = vault / rel
        path.write_text(body, encoding="utf-8")
    (vault / "wiki" / "ontology.md").write_text(
        "# Concept registry\n\n| concept | aliases | owner note | related | certified |\n"
        "|---|---|---|---|---|\n"
        "| Chunking | chunking, chunk size | notes/chunking | | 2026-12-10 |\n"
        "| Backups | restic, backup | notes/backups | | 2026-12-10 |\n",
        encoding="utf-8")
    config = root / "config.md"
    config.write_text("\n".join(["vault: %s" % vault, "registry: wiki/ontology.md",
                                 "meta: wiki/log.md", "private: private/",
                                 "roots: notes, wiki", "duplicates: read", ""]),
                      encoding="utf-8")
    return vault, config


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Compare this engine with the reference")
    parser.add_argument("--vault", default=None)
    parser.add_argument("--scripts", default=None, help="the reference's .claude/scripts folder")
    parser.add_argument("--config", default=None, help="chak settings that mirror that vault")
    parser.add_argument("--questions", default=str(QUESTIONS))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--fixture", action="store_true",
                        help="build a temp vault both engines read equally, and compare there")
    parser.add_argument("--repo", default=None,
                        help="a repository that already holds .claude/scripts and pkm/: used as-is, "
                             "so nothing is copied and nothing is written")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    workdir = Path(tempfile.mkdtemp(prefix="chak-compat-"))
    if args.fixture:
        if not args.scripts:
            parser.error("--fixture needs --scripts: the reference's .claude/scripts folder")
        vault, config = fixture_repo(workdir)
        repo = reference_repo(Path(args.scripts), vault, workdir)
        asked = FIXTURE_QUESTIONS
    elif args.repo:
        vault = Path(args.vault) if args.vault else Path(args.repo) / "pkm"
        config = Path(args.config) if args.config else None
        repo = Path(args.repo)
        questions_path = Path(args.questions)
    else:
        if not args.vault or not args.scripts:
            parser.error("give --vault and --scripts, --repo, or --fixture --scripts")
        vault, config = Path(args.vault), Path(args.config) if args.config else None
        repo = reference_repo(Path(args.scripts), vault, workdir)
        questions_path = Path(args.questions)

    rows, failures = [], 0
    for question in (asked if args.fixture else questions(questions_path, args.limit or None)):
        theirs = run_reference(repo, question)
        ours = run_cli(vault, question, config)
        tool = run_tool(vault, question)
        row = compare(question, theirs, ours, tool)
        rows.append(row)
        if not row["same_verdict"] or not row["tool_matches_cli"]:
            failures += 1
        if not args.json:
            mark = "ok  " if row["same_verdict"] and row["tool_matches_cli"] else "FAIL"
            print("%s %-46s ref=%-12s chak=%-12s tool=%-12s cov %s/%s top %s"
                  % (mark, question[:46], row["reference"], row["cli"], row["tool"],
                     row["reference_coverage"], row["cli_coverage"], row["top5_overlap"]))
            if not row["top_same"]:
                print("      top differs: ref=%s chak=%s" % (row["reference_top"], row["cli_top"]))
            if row["error"]:
                print("      error: %s" % row["error"].replace("\n", " ")[:200])

    summary = {
        "questions": len(rows),
        "verdict_mismatches": sum(1 for row in rows if not row["same_verdict"]),
        "tool_mismatches": sum(1 for row in rows if not row["tool_matches_cli"]),
        "exit_code_mismatches": sum(1 for row in rows if not row["same_exit"]),
        "top_note_mismatches": sum(1 for row in rows if not row["top_same"]),
        "rows": rows,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print("\n%d/%d verdicts identical · tool vs CLI %d/%d · exit codes %d/%d · top note %d/%d"
              % (len(rows) - summary["verdict_mismatches"], len(rows),
                 len(rows) - summary["tool_mismatches"], len(rows),
                 len(rows) - summary["exit_code_mismatches"], len(rows),
                 len(rows) - summary["top_note_mismatches"], len(rows)))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
