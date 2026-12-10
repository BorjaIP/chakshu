"""Score labelled questions against any vault, and propose candidate labels from it.

The fixture eval (`run.py`) grades the engine on ten notes written for it. This one grades it on
a vault you point at on the command line, against labels a person wrote. The labels are JSONL,
one object per line, and there is no comment syntax: a comment line would be a malformed label.

    {"q": "How does hybrid retrieval fuse BM25 and dense vectors?", "expect_path": "notes/retrieval.md", "answerable": true}
    {"q": "How is the nightly backup rotated?", "expect_path": "notes/backups.md", "answerable": true}
    {"q": "What does the onboarding checklist cover on day one?", "expect_path": "notes/onboarding.md", "answerable": true}
    {"q": "What is our policy on contractor equity?", "answerable": false}

`q` is the question as a person asks it. `expect_path` is the note, relative to the vault root,
that holds the answer. `answerable: true` means the vault can answer the question and the note
is scored by recall and rank. `answerable: false` means the vault cannot answer it: no path is
read, and the only thing measured is whether the engine abstained (`false coverage` counts the
times it claimed `covered` anyway). Blank lines are skipped; any other unreadable line rejects
the file as a whole rather than scoring the rows around it.

Metrics over answerable rows are recall@1, recall@5 and MRR (reciprocal rank of the expected
note, 0 when it is absent). Over unanswerable rows they are false coverage (lower is better)
and abstention (higher is better), both `n/a` without an unanswerable row. `p50_ms` is the
measured median per question. Exit 1 when recall@1 or MRR misses `--min-recall1` / `--min-mrr`,
exit 2 when the vault or labels are missing, malformed, or hold no answerable row (a gate with
no data must not pass), else 0.

`--suggest N` prints up to N candidate rows instead of scoring: one note per row, its declared
title or first heading turned into a question, its path as `expect_path`, `answerable: true`.
Every candidate is unconfirmed, and many will be wrong about what the note answers, so stderr
says a human must check each row before the file is used as labels. Nothing is written to disk.

    python3 tests/eval/real_vault.py --vault ~/vault --labels labels.jsonl
    python3 tests/eval/real_vault.py --vault ~/vault --suggest 40 > candidates.jsonl
    python3 tests/eval/real_vault.py --vault ~/vault --labels labels.jsonl --json
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "hermes"))

import answer  # noqa: E402
import vault as vault_mod  # noqa: E402

HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.M)
DEFAULT_LIMIT = 300
DEFAULT_MIN_RECALL1 = 0.85
DEFAULT_MIN_MRR = 0.85
TOP = 5


class LabelError(Exception):
    """A label file that cannot be read as one object per line."""


def clean_path(value: str) -> str:
    """One spelling for a vault path: posix separators, no leading `./`, no edge spaces."""
    text = value.strip().replace("\\", "/")
    return text[2:] if text.startswith("./") else text


def checked(row, where: str) -> dict:
    """One label, validated: a question, a boolean, and a path only when the row claims one."""
    if not isinstance(row, dict):
        raise LabelError(f"{where}: expected one JSON object")
    question = row.get("q")
    if not isinstance(question, str) or not question.strip():
        raise LabelError(f"{where}: q must be a non-empty string")
    answerable = row.get("answerable")
    if not isinstance(answerable, bool):
        raise LabelError(f"{where}: answerable must be true or false")
    expect = row.get("expect_path")
    if not answerable:
        return {"q": question.strip(), "expect_path": None, "answerable": False}
    if not isinstance(expect, str) or not expect.strip():
        raise LabelError(f"{where}: answerable rows need a non-empty expect_path")
    return {"q": question.strip(), "expect_path": clean_path(expect), "answerable": True}


def load_labels(path: Path) -> list[dict]:
    """Every non-blank line as a validated label; one bad line rejects the whole file."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise LabelError(f"cannot read labels {path}: {error}") from None
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as error:
            raise LabelError(f"{path}:{number}: not JSON: {error}") from None
        rows.append(checked(row, f"{path}:{number}"))
    if not rows:
        raise LabelError(f"{path}: no labels")
    return rows


def rank_of(matches: list[dict], expect: str) -> int:
    """The 1-based rank of the expected note among the matches, or 0 when it is absent."""
    for position, match in enumerate(matches, 1):
        if clean_path(str(match.get("note") or "")) == expect:
            return position
    return 0


def score_row(root, config, row: dict, limit: int) -> dict:
    """Ask the engine one labelled question and record where the note landed and what it cost."""
    started = time.perf_counter()
    payload, _code = answer.solve(root, config, row["q"], limit=limit)
    elapsed = round((time.perf_counter() - started) * 1000.0, 2)
    matches = [match for match in (payload.get("matches") or []) if isinstance(match, dict)]
    rank = rank_of(matches, row["expect_path"]) if row["answerable"] else None
    return {"q": row["q"], "expect_path": row["expect_path"],
            "answerable": row["answerable"], "verdict": str(payload.get("verdict")
                                                            or "no coverage"),
            "coverage": payload.get("coverage"),
            "top": matches[0].get("note") if matches else None,
            "rank": rank, "hit@1": rank == 1, "hit@5": bool(rank) and rank <= TOP,
            "ms": elapsed}


def ratio(count: int, total: int):
    return round(count / total, 3) if total else None


def summarize(rows: list[dict], limit: int) -> dict:
    """The metrics the run is gated on, each over the rows that can measure it."""
    answerable = [row for row in rows if row["answerable"]]
    unanswerable = [row for row in rows if not row["answerable"]]
    claimed = [row for row in unanswerable if row["verdict"] == "covered"]
    return {
        "questions": len(rows),
        "answerable": len(answerable),
        "unanswerable": len(unanswerable),
        "limit": limit,
        "recall@1": ratio(sum(row["hit@1"] for row in answerable), len(answerable)),
        "recall@5": ratio(sum(row["hit@5"] for row in answerable), len(answerable)),
        "mrr": ratio(sum(1.0 / row["rank"] for row in answerable if row["rank"]), len(answerable)),
        "false_coverage": ratio(len(claimed), len(unanswerable)),
        "abstention": ratio(len(unanswerable) - len(claimed), len(unanswerable)),
        "p50_ms": round(statistics.median(row["ms"] for row in rows), 1),
        "rows": rows,
    }


def failures_for(report: dict, min_recall1: float, min_mrr: float) -> list[str]:
    """The thresholds the run missed, in the wording the text report and JSON both carry."""
    floors = (("recall@1", min_recall1), ("mrr", min_mrr))
    return [f"{name} {report[name]:.3f} < {floor:.3f}"
            for name, floor in floors if report[name] < floor]


def shown(value) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def misses(rows: list[dict], limit: int = 8) -> list[str]:
    """The rows a reader should look at: a note that was not top, or a claim that was false."""
    lines = []
    for row in rows:
        if not row["answerable"] and row["verdict"] == "covered":
            lines.append(f"  claimed  {row['q']}  (wanted abstention)")
        elif row["answerable"] and not row["hit@1"]:
            lines.append(f"  rank {row['rank']}   {row['q']}  → {row['top'] or 'nothing'}"
                         f"  (wanted {row['expect_path']})")
        if len(lines) >= limit:
            break
    return lines


def print_report(report: dict, failures: list[str], labels: Path, vault: Path) -> None:
    print(f"{report['questions']} labels · {report['answerable']} answerable · "
          f"{report['unanswerable']} unanswerable · limit {report['limit']}")
    print(f"  vault {vault} · labels {labels}")
    print()
    print(f"  {'recall@1':16}{shown(report['recall@1'])}   (min {report['min_recall1']:.2f})")
    print(f"  {'recall@5':16}{shown(report['recall@5'])}")
    print(f"  {'mrr':16}{shown(report['mrr'])}   (min {report['min_mrr']:.2f})")
    print(f"  {'false coverage':16}{shown(report['false_coverage'])}")
    print(f"  {'abstention':16}{shown(report['abstention'])}")
    print(f"  {'p50_ms':16}{report['p50_ms']:.1f}")
    wrong = misses(report["rows"])
    if wrong:
        print()
        print("not top, or claimed:")
        print("\n".join(wrong))
    if failures:
        print()
        print("gate failed: " + ", ".join(failures))


def page_title(page) -> str:
    """The note's declared title, else its first heading, else the filename-derived name."""
    heading = HEADING_RE.search(page.body)
    return page.title if vault_mod.has_title(page) or not heading else heading.group(1)


def question_from(title: str) -> str:
    """A title or heading as a question, without inventing words the note does not carry."""
    title = vault_mod.plain(title).strip().rstrip(".:;, ")
    if not title:
        return ""
    return title if title.endswith("?") else f"What does {title} cover?"


def suggestions(vault: Path, count: int) -> list[dict]:
    """One unconfirmed candidate per note: its title as the question, its path as the answer."""
    config = vault_mod.load_config(str(vault))
    pages = vault_mod.iter_pages(vault, config) + vault_mod.iter_private(vault, config)
    unique = {}
    for page in sorted(pages, key=lambda item: item.rel):
        unique.setdefault(page.rel, page)
    seen_questions, rows = set(), []
    for page in unique.values():
        question = question_from(page_title(page))
        if not question or question in seen_questions:
            continue
        seen_questions.add(question)
        rows.append({"q": question, "expect_path": clean_path(page.rel), "answerable": True})
        if len(rows) >= count:
            break
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Score labelled questions against a vault, or suggest candidate labels.")
    parser.add_argument("--vault", required=True, help="vault root to read")
    parser.add_argument("--labels", help="JSONL label file, one object per line")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                        help=f"matches retrieved per question (default {DEFAULT_LIMIT})")
    parser.add_argument("--min-recall1", type=float, default=DEFAULT_MIN_RECALL1,
                        help=f"gate for recall@1 (default {DEFAULT_MIN_RECALL1})")
    parser.add_argument("--min-mrr", type=float, default=DEFAULT_MIN_MRR,
                        help=f"gate for MRR (default {DEFAULT_MIN_MRR})")
    parser.add_argument("--suggest", type=int, metavar="N",
                        help="print N candidate label rows from the vault and score nothing")
    args = parser.parse_args(argv)

    vault = Path(args.vault).expanduser()
    if not vault.is_dir():
        print(f"real_vault: vault not found: {vault}", file=sys.stderr)
        return 2

    if args.suggest is not None:
        if args.suggest < 1:
            print("real_vault: --suggest needs N of at least 1", file=sys.stderr)
            return 2
        rows = suggestions(vault, args.suggest)
        for row in rows:
            print(json.dumps(row, ensure_ascii=False))
        print(f"real_vault: {len(rows)} candidate questions from {vault}; every row is "
              "unconfirmed and a human must confirm every row before it is used as labels",
              file=sys.stderr)
        return 0

    if not args.labels:
        print("real_vault: --labels is required unless --suggest is used", file=sys.stderr)
        return 2
    if args.limit < TOP:
        parser.error(f"--limit must be at least {TOP}, or recall@{TOP} cannot be measured")

    labels = Path(args.labels).expanduser()
    try:
        rows = load_labels(labels)
    except LabelError as error:
        print(f"real_vault: {error}", file=sys.stderr)
        return 2
    if not any(row["answerable"] for row in rows):
        print(f"real_vault: {labels} has no answerable row, so recall@1 and MRR cannot be "
              "measured; refusing to pass a gate with no data", file=sys.stderr)
        return 2

    config = vault_mod.load_config(str(vault))
    scored = [score_row(vault, config, row, args.limit) for row in rows]
    report = summarize(scored, args.limit)
    report.update({"vault": str(vault), "labels": str(labels),
                   "min_recall1": args.min_recall1, "min_mrr": args.min_mrr})
    failures = failures_for(report, args.min_recall1, args.min_mrr)
    report["failures"] = failures

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_report(report, failures, labels, vault)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
