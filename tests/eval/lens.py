#!/usr/bin/env python3
"""The second lens: score the same questions with another engine, and name the failure.

A lens is interchangeable only once it is measured like one. `bm25` ranks with this repo's
engine; `obsidian-cli` asks Obsidian's own search, called as `<binary> --vault PATH QUERY` from
the vault, and read as JSON when it prints JSON, otherwise one Markdown path per line.

A binary that is not installed, exits non-zero, or prints something that is not a ranking is
not a vault without answers. Each of those is a named cause on stderr and its own exit code,
never an empty ranking: the difference between "the notes do not say this" and "the tool never
ran" is the whole reason a second lens is worth measuring.

    python3 tests/eval/lens.py --adapter bm25
    python3 tests/eval/lens.py --adapter obsidian-cli --binary ./fake-obsidian --json
    python3 tests/eval/lens.py --json --labels labels.jsonl

Exit codes: 0 measured, 2 bad input, 3 the adapter is unavailable, 4 its output is unparseable.
An adapter that ran and found nothing is measured: recall 0.0, exit 0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "hermes"))

import answer  # noqa: E402
import vault as vault_mod  # noqa: E402

DEFAULT_BINARY = "obsidian-cli"
METRICS = ("recall@1", "recall@5", "mrr")
LABELS = {"recall@1": "recall@1", "recall@5": "recall@5", "mrr": "MRR"}
EXIT = {"measured": 0, "usage": 2, "unavailable": 3, "unparseable": 4}
TOP = 5
TIMEOUT = 60
SAMPLE = 160
JSON_KEYS = ("path", "file", "note", "filename")
CONTAINER_KEYS = ("results", "matches", "notes", "items", "paths")


class LensError(Exception):
    """A lens that could not be measured: the cause to print and the exit code that says why."""

    code = EXIT["unavailable"]

    def __init__(self, cause):
        super().__init__(cause)
        self.cause = cause


class Unavailable(LensError):
    code = EXIT["unavailable"]


class Unparseable(LensError):
    code = EXIT["unparseable"]


def _sample(value) -> str:
    """A short, single-line quote of what the adapter printed, for the failure message."""
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False)
    return value.replace("\n", " ")[:SAMPLE]


def _last_line(text) -> str:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1][:SAMPLE] if lines else ""


def _path_of(item) -> str:
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        for key in JSON_KEYS:
            value = item.get(key)
            if isinstance(value, str) and value:
                return value
    return ""


def _json_items(payload):
    """The list a JSON answer keeps its results in, or a single result as a one-item list."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in CONTAINER_KEYS:
            if isinstance(payload.get(key), list):
                return payload[key]
        if any(key in payload for key in JSON_KEYS):
            return [payload]
    raise Unparseable("JSON was not a ranking: %s" % _sample(payload))


def normalise(paths, vault) -> list[str]:
    """Vault-relative posix paths, deduplicated: the same note found twice ranks once."""
    root = Path(vault).expanduser().resolve()
    found = []
    for raw in paths:
        path = Path(str(raw).strip().strip("\"'").replace("\\", "/"))
        candidate = path if path.is_absolute() else root / path
        try:
            rel = candidate.resolve().relative_to(root).as_posix()
        except (OSError, ValueError):
            rel = path.as_posix()
        if rel and rel not in found:
            found.append(rel)
    return found


def parse_output(text, vault) -> list[str]:
    """The ranking the binary printed: JSON when it is JSON, otherwise one path per line.

    Empty output is a measured zero, because the engine ran and returned nothing. Output that
    is neither JSON results nor Markdown paths is a broken adapter, not a quiet vault, so it
    raises instead of turning into an empty ranking nobody can tell apart from a real one.
    """
    stripped = (text or "").strip()
    if not stripped:
        return []
    if stripped[0] in "[{":
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError as error:
            raise Unparseable("JSON did not parse: %s" % error) from None
        items = _json_items(payload)
        paths = [path for path in (_path_of(item) for item in items) if path]
        if items and not paths:
            raise Unparseable("JSON carried no path field: %s" % _sample(payload))
        return normalise(paths, vault)
    paths = [line.strip() for line in stripped.splitlines() if line.strip().lower().endswith(".md")]
    if not paths:
        raise Unparseable("neither JSON nor a path per line: %s" % _sample(stripped))
    return normalise(paths, vault)[:TOP]


def rank_bm25(vault, query, limit=TOP) -> list[str]:
    """This repo's engine, answered without the cache so a measurement writes nothing."""
    root = Path(vault).expanduser().resolve()
    config = vault_mod.load_config(root)
    payload, _code = answer.solve(root, config, query, limit=limit)
    return [match["note"] for match in payload.get("matches") or []]


def rank_obsidian(vault, query, binary=None, limit=TOP) -> list[str]:
    """Obsidian's own search over the vault: `<binary> --vault PATH QUERY`, read-only."""
    wanted = binary or DEFAULT_BINARY
    found = shutil.which(wanted)
    if not found:
        raise Unavailable("%s not found: %s" % (DEFAULT_BINARY, wanted))
    found = str(Path(found).resolve())
    try:
        proc = subprocess.run([found, "--vault", str(vault), query], cwd=str(vault),
                              capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError) as error:
        raise Unavailable("%s could not run: %s" % (found, error)) from None
    if proc.returncode != 0:
        detail = _last_line(proc.stderr or proc.stdout)
        raise Unavailable("%s exited %d%s" % (found, proc.returncode,
                                              ": " + detail if detail else ""))
    return parse_output(proc.stdout, vault)[:limit]


def measure(ranked, expected) -> int:
    """The rank of the expected note, or 0 when the lens never ranks it."""
    try:
        return list(ranked).index(expected) + 1
    except ValueError:
        return 0


def load_labels(path) -> list[dict]:
    """One question per line, with the note a person says answers it; `path` is accepted too."""
    labels = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if not isinstance(item, dict) or not item.get("q"):
            raise ValueError("a label needs a question: %s" % _sample(line))
        expected = str(item.get("expect_path", item.get("path")) or "").strip()
        expected = expected[2:] if expected.startswith("./") else expected
        labels.append({"q": item["q"], "expect_path": expected or None})
    return labels


def summarise(rows) -> dict:
    """Recall and MRR over the labels that name a note; a null label is reported, not scored."""
    labelled = [row for row in rows if row["expect_path"]]
    total = max(len(labelled), 1)
    return {
        "recall@1": round(sum(1 for row in labelled if row["rank"] == 1) / total, 3),
        "recall@5": round(sum(1 for row in labelled if 1 <= row["rank"] <= TOP) / total, 3),
        "mrr": round(sum(1.0 / row["rank"] for row in labelled if row["rank"]) / total, 3),
    }


def run_adapter(name, vault, labels, binary=None) -> dict:
    """Every label asked once; the first failure ends the pass, naming the question it broke on."""
    ask = (lambda query: rank_bm25(vault, query)) if name == "bm25" else (
        lambda query: rank_obsidian(vault, query, binary=binary))
    rows = []
    for item in labels:
        try:
            ranked = ask(item["q"])
        except LensError as error:
            status = "unavailable" if error.code == EXIT["unavailable"] else "unparseable"
            return {"adapter": name, "status": status, "code": error.code,
                    "cause": error.cause, "metrics": None,
                    "failed_at": item["q"] if rows else None,
                    "questions": len(labels), "rows": rows}
        rows.append({"q": item["q"], "expect_path": item["expect_path"], "ranked": ranked,
                     "top": ranked[0] if ranked else None,
                     "rank": measure(ranked, item["expect_path"]) if item["expect_path"] else 0})
    return {"adapter": name, "status": "measured", "code": EXIT["measured"], "cause": None,
            "metrics": summarise(rows), "failed_at": None, "questions": len(labels), "rows": rows}


def build_report(vault, labels_path, labels, adapters, binary=None) -> dict:
    """One record per adapter over one label file, whose bytes are pinned so two runs compare."""
    return {
        "vault": str(vault),
        "labels": str(labels_path),
        "labels_sha256": hashlib.sha256(Path(labels_path).read_bytes()).hexdigest(),
        "questions": len(labels),
        "labelled": sum(1 for item in labels if item["expect_path"]),
        "adapters": {name: run_adapter(name, vault, labels, binary=binary) for name in adapters},
    }


def print_report(report) -> None:
    print("%d questions · %d labelled · vault %s"
          % (report["questions"], report["labelled"], report["vault"]))
    print("labels %s · sha256 %s" % (report["labels"], report["labels_sha256"][:12]))
    for name, record in report["adapters"].items():
        print()
        if record["status"] != "measured":
            where = "at %s" % record["failed_at"] if record["failed_at"] else "before any question"
            print("  %s: %s (exit %d), stopped %s" % (name, record["status"], record["code"], where))
            print("  cause: %s" % record["cause"])
            continue
        print("  %s: measured" % name)
        for metric in METRICS:
            print("  %-10s %5.2f" % (LABELS[metric], record["metrics"][metric]))
        for row in record["rows"]:
            if not row["expect_path"] or row["rank"] == 1:
                continue
            print("  miss  %s → wanted %s, got %s%s"
                  % (row["q"], row["expect_path"], row["top"],
                     " at rank %d" % row["rank"] if row["rank"] else " nowhere"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Score one vault with another search lens.")
    parser.add_argument("--vault", default=str(HERE / "vault"))
    parser.add_argument("--labels", default=str(HERE / "queries.jsonl"),
                        help="JSONL of {\"q\": ..., \"expect_path\": ...}")
    parser.add_argument("--adapter", action="append", choices=("bm25", "obsidian-cli"),
                        help="repeatable; default is every adapter")
    parser.add_argument("--binary", default=None,
                        help="path to obsidian-cli (default: the first one on PATH)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    vault = Path(args.vault).expanduser().resolve()
    if not vault.is_dir():
        parser.error("vault not found: %s" % vault)
    labels_path = Path(args.labels).expanduser()
    try:
        labels = load_labels(labels_path)
    except OSError as error:
        parser.error("labels not readable: %s" % error)
    except ValueError as error:
        parser.error("labels not usable: %s" % error)
    if not labels:
        parser.error("no labels in %s" % labels_path)

    adapters = args.adapter or ["bm25", "obsidian-cli"]
    report = build_report(vault, labels_path, labels, adapters, binary=args.binary)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_report(report)

    failures = [record for record in report["adapters"].values() if record["status"] != "measured"]
    for record in failures:
        print("lens: %s %s: %s" % (record["adapter"], record["status"], record["cause"]),
              file=sys.stderr)
    return failures[0]["code"] if failures else EXIT["measured"]


if __name__ == "__main__":
    raise SystemExit(main())
