"""The coverage eval: does Chakshu know when the vault cannot answer?

Sixteen questions over a ten-note fixture: eight the vault can answer, four it only touches,
four it cannot answer at all. Nobody in this space publishes this number, so it is measured
here and printed with the failures, not summarised away.

    python3 tests/eval/run.py            # table
    python3 tests/eval/run.py --json     # machine-readable
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "hermes"))

import recall  # noqa: E402


def load_queries(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(vault: Path, queries: list[dict]) -> dict:
    rows = []
    started = time.perf_counter()
    for item in queries:
        result = recall.ask(vault, item["q"], limit=5)
        top = result["hits"][0]["path"] if result["hits"] else None
        rows.append({
            "question": item["q"],
            "expect": item["expect"],
            "got": result["verdict"],
            "expect_path": item["path"],
            "top": top,
            "hit@1": bool(item["path"]) and top == item["path"],
            "hit@5": bool(item["path"]) and any(h["path"] == item["path"] for h in result["hits"]),
            "best": result["best"],
        })
    elapsed = time.perf_counter() - started

    answerable = [r for r in rows if r["expect"] == "covered"]
    unanswerable = [r for r in rows if r["expect"] in ("none", "partial")]
    said_covered = [r for r in rows if r["got"] == "covered"]

    return {
        "rows": rows,
        "queries": len(rows),
        "elapsed_ms": round(elapsed * 1000 / max(len(rows), 1)),
        "recall@1": round(sum(r["hit@1"] for r in answerable) / max(len(answerable), 1), 3),
        "recall@5": round(sum(r["hit@5"] for r in answerable) / max(len(answerable), 1), 3),
        "verdict_accuracy": round(sum(r["got"] == r["expect"] for r in rows) / len(rows), 3),
        # The numbers that matter: a claim of coverage must be true, and a question the
        # vault cannot answer must not be dressed up as one it can.
        "false_coverage": round(
            sum(r["got"] == "covered" for r in unanswerable) / max(len(unanswerable), 1), 3),
        "answer_precision": round(
            sum(r["expect"] == "covered" for r in said_covered) / max(len(said_covered), 1), 3),
        "abstention_rate": round(
            sum(r["got"] != "covered" for r in unanswerable) / max(len(unanswerable), 1), 3),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Coverage and abstention eval for Chakshu.")
    parser.add_argument("--vault", default=str(HERE / "vault"))
    parser.add_argument("--queries", default=str(HERE / "queries.jsonl"))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--verbose", action="store_true", help="show every question")
    args = parser.parse_args(argv)

    report = run(Path(args.vault), load_queries(Path(args.queries)))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    print(f"{report['queries']} questions · {report['elapsed_ms']} ms each\n")
    print(f"  recall@1              {report['recall@1']:.2f}")
    print(f"  recall@5              {report['recall@5']:.2f}")
    print(f"  answer precision      {report['answer_precision']:.2f}   (a 'covered' that is true)")
    print(f"  abstention rate       {report['abstention_rate']:.2f}   (questions the vault cannot answer, not claimed)")
    print(f"  verdict accuracy      {report['verdict_accuracy']:.2f}   (three classes, exact)")
    print(f"  false coverage        {report['false_coverage']:.2f}   (lower is better)")

    wrong = [r for r in report["rows"] if r["got"] != r["expect"]]
    if wrong:
        print(f"\n{len(wrong)} disagree:")
        for row in wrong:
            print(f"  {row['got']:8} (wanted {row['expect']:8}) {row['question']}"
                  f"  → {row['top']}  best {row['best']:.2f}")
    if args.verbose:
        print("\nall:")
        for row in report["rows"]:
            mark = "ok " if row["got"] == row["expect"] else "XX "
            print(f"  {mark}{row['got']:8} {row['question']}  → {row['top']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
