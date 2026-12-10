#!/usr/bin/env python3
"""Parity: does this engine give the same verdict as the one already in use?

The reference is Borja's vault script, run read-only through subprocess. The point of the
port is that a question gets the same three-way answer here as there, so a verdict mismatch
is a failure and a ranking difference is a report: the two engines do not walk the same
folders, so the top note can differ legitimately, but "the vault answers this" cannot.

    python3 tests/parity.py --vault ~/notes
    python3 tests/parity.py --vault ~/notes --reference /path/to/repo --json
    python3 tests/parity.py --vault ~/notes --query "one question" --query "another"
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DEFAULT_REFERENCE = Path("/mnt/e/Documents/pkm")
SCRIPT = Path(".claude/scripts/answerable.py")

QUESTIONS = [
    "receta de paella valenciana",
    "qué decidí sobre el renombrado del cli a chak",
    "cómo va el proyecto de Medha",
    "qué sé de Kafka",
    "control local de la conga 4090",
    "cómo se configura Cloudflare para borjaip.com",
    "qué es el protocolo de retrieval del vault",
    "sensores de temperatura de casa",
    "qué aprendí de RAG y chunking",
    "cuál es el diseño de baton",
]


def run_reference(reference: Path, question: str) -> dict:
    script = reference / SCRIPT
    if not script.exists():
        raise SystemExit("reference script not found: %s" % script)
    proc = subprocess.run([sys.executable, str(script), "--json", "--no-cache", question],
                          cwd=str(reference), capture_output=True, text=True, timeout=600)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"verdict": "error", "coverage": 0.0, "matches": [],
                "error": (proc.stderr or proc.stdout)[-300:]}
    return {"verdict": payload.get("verdict"), "coverage": payload.get("coverage"),
            "matches": [m.get("note") for m in payload.get("matches") or []],
            "code": proc.returncode}


def run_ours(vault: Path, question: str, config=None, generic=False) -> dict:
    command = [sys.executable, str(REPO / "hermes" / "cli.py"), "ask", question,
               "--root", str(vault), "--json", "--no-cache"]
    env = None
    if config:
        command += ["--config", str(config)]
    if generic:
        home = tempfile.mkdtemp(prefix="chak-parity-home-")
        env = dict(os.environ, HOME=home)
        for key in list(env):
            if key.startswith("CHAK"):
                del env[key]
    proc = subprocess.run(command, capture_output=True, text=True, timeout=600, env=env)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"verdict": "error", "coverage": 0.0, "matches": [],
                "error": (proc.stderr or proc.stdout)[-300:]}
    return {"verdict": payload.get("verdict"), "coverage": payload.get("coverage"),
            "matches": [m.get("note") for m in payload.get("matches") or []],
            "code": proc.returncode}


def compare(question: str, theirs: dict, ours: dict) -> dict:
    """A verdict that only one engine could produce is a failure, and so is an error.

    Two errors are not agreement: a run that died on a memory error says nothing about
    whether the engines answer alike, and counting it as `ok` hides a broken measurement.
    """
    failed = "error" in (theirs.get("verdict"), ours.get("verdict"))
    return {
        "question": question,
        "reference": theirs.get("verdict"),
        "ours": ours.get("verdict"),
        "reference_coverage": theirs.get("coverage"),
        "our_coverage": ours.get("coverage"),
        "same_verdict": (not failed) and theirs.get("verdict") == ours.get("verdict"),
        "same_top": (theirs.get("matches") or [None])[0] == (ours.get("matches") or [None])[0],
        "reference_top": (theirs.get("matches") or [None])[0],
        "our_top": (ours.get("matches") or [None])[0],
        "error": theirs.get("error") or ours.get("error") or "",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verdict parity against the reference engine")
    parser.add_argument("--vault", required=True)
    parser.add_argument("--reference", default=str(DEFAULT_REFERENCE))
    parser.add_argument("--query", action="append", default=[])
    parser.add_argument("--config", default=None,
                        help="settings file with this vault's own rules")
    parser.add_argument("--generic", action="store_true",
                        help="run the ported engine with no settings file at all")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    vault = Path(args.vault).expanduser().resolve()
    reference = Path(args.reference).expanduser().resolve()
    questions = args.query or QUESTIONS

    rows, failures = [], 0
    for question in questions:
        row = compare(question, run_reference(reference, question),
                      run_ours(vault, question, config=args.config, generic=args.generic))
        rows.append(row)
        if not row["same_verdict"]:
            failures += 1
        if not args.json:
            mark = "ok  " if row["same_verdict"] else "FAIL"
            print("%s %-52s ref=%-12s ours=%-12s" % (
                mark, question[:52], row["reference"], row["ours"]))
            if not row["same_top"]:
                print("      top differs: ref=%s ours=%s" % (row["reference_top"], row["our_top"]))
            if row["error"]:
                print("      error: %s" % row["error"].replace("\n", " "))

    summary = {"questions": len(rows), "verdict_mismatches": failures,
               "top_mismatches": sum(1 for row in rows if not row["same_top"]), "rows": rows}
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print("\n%d/%d verdicts agree, %d top-note differences"
              % (len(rows) - failures, len(rows), summary["top_mismatches"]))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
