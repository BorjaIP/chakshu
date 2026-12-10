"""The held-back set: the five questions a tuning run is never allowed to see.

The tuning questions are the ones a change to the ranking is judged on, so a rising score
there can mean the fixture was learned rather than the rule. These five were chosen because
their verdict is pinned by construction (a ceiling, two independent tags, a body weight that
cannot reach the band, a name-only hit, a zero). Grading them separately is the check: if the
tuning set improves while this set stalls or breaks, the improvement is about the fixture.

    python3 tests/eval/heldback.py                    # score and mismatches
    python3 tests/eval/heldback.py --queries other.jsonl

`--tune` is refused on purpose. Nothing here writes to disk: the cache is bypassed, so a
grading run leaves the vault and the index exactly as it found them.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "hermes"))

import recall  # noqa: E402

LABELS = ("covered", "partial", "no coverage")
VERDICT = {"covered": "covered", "partial": "partial", "none": "no coverage"}


def load_queries(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def held_back(queries: list[dict]) -> list[dict]:
    """Only the entries marked `held_back`: the tuning set is not this module's business."""
    return [item for item in queries if item.get("held_back")]


def verdict_of(result: dict) -> str:
    """The ported verdict word, from the legacy `ask()` alias (`none` -> `no coverage`)."""
    return VERDICT.get(str(result.get("verdict")), str(result.get("verdict")))


def grade(vault: Path, queries: list[dict]) -> dict:
    """One row per held-back question: verdict wanted, verdict given, note, coverage."""
    rows = []
    for item in queries:
        result = recall.ask(vault, item["q"], limit=5)
        top = result["hits"][0]["path"] if result["hits"] else None
        got = verdict_of(result)
        rows.append({
            "question": item["q"],
            "expect": item["expect"],
            "got": got,
            "note": top,
            "coverage": round(float(result.get("coverage") or 0.0), 2),
        })
    return {
        "rows": rows,
        "questions": len(rows),
        "score": round(sum(row["got"] == row["expect"] for row in rows) / max(len(rows), 1), 3),
        "mismatches": [row for row in rows if row["got"] != row["expect"]],
    }


def as_json(report: dict) -> str:
    return json.dumps({"questions": report["questions"], "score": report["score"],
                       "rows": report["rows"], "mismatches": report["mismatches"]},
                      ensure_ascii=False, indent=2)


def format_text(report: dict) -> str:
    lines = [f"{report['questions']} held-back questions · score {report['score']:.2f}",
             "(share whose verdict matches the label; tuning questions are not counted)", "",
             "  verdict   coverage  note                          question"]
    for row in report["rows"]:
        note = row["note"] or "-"
        mark = "ok " if row["got"] == row["expect"] else "XX "
        lines.append(f"  {mark}{row['got']:12} {row['coverage']:5.2f}    {note:29} {row['question']}")
    if not report["mismatches"]:
        lines += ["", "no mismatches: every held-back verdict matches its label."]
        return "\n".join(lines)
    lines += ["", f"{len(report['mismatches'])} mismatch"
              f"{'' if len(report['mismatches']) == 1 else 'es'}:"]
    for row in report["mismatches"]:
        lines.append(f"  wanted {row['expect']:11} got {row['got']:11} "
                     f"note {row['note'] or '-'}  coverage {row['coverage']:.2f}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Grade only the held-back questions; never used for tuning.")
    parser.add_argument("--vault", default=str(HERE / "vault"))
    parser.add_argument("--queries", default=str(HERE / "queries.jsonl"))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--tune", action="store_true",
                        help="refused: held-back questions are never used for tuning")
    args = parser.parse_args(argv)
    if args.tune:
        raise SystemExit("refusing --tune: held-back questions are never used for tuning")

    queries = held_back(load_queries(Path(args.queries)))
    if not queries:
        raise SystemExit("no held-back questions in that query file")
    report = grade(Path(args.vault), queries)
    print(as_json(report) if args.json else format_text(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
