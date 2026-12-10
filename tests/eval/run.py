"""The coverage eval: does Chakshu know when the vault cannot answer?

Sixteen questions over a ten-note fixture: eight the vault can answer, four it only touches,
four it cannot answer at all. Nobody in this space publishes this number, so it is measured
here and printed with the failures, not summarised away.

One pass over sixteen questions is noise, so every question is asked `--repeat` times (three
by default) and every metric is reported as median [min, max] with its spread. A deterministic
lexical engine shows `spread 0` on every metric; that is a finding, printed rather than hidden
behind the min and max columns.

Questions marked `"held_back": true` in the query file grade the engine and are skipped unless
`--include-held-back` is passed, so a tuning run never sees them.

    python3 tests/eval/run.py                       # table, three runs each
    python3 tests/eval/run.py --repeat 5 --json     # machine-readable spread
    python3 tests/eval/run.py --include-held-back   # grade every question
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "hermes"))

import recall  # noqa: E402

METRICS = ("recall@1", "recall@5", "answer_precision", "abstention_rate",
           "verdict_accuracy", "false_coverage")
LABELS = {"recall@1": "recall@1", "recall@5": "recall@5",
          "answer_precision": "answer precision", "abstention_rate": "abstention rate",
          "verdict_accuracy": "verdict accuracy", "false_coverage": "false coverage"}


def load_queries(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def select_queries(queries: list[dict], include_held_back: bool = False) -> tuple[list[dict], int]:
    """Split the tuning set from the grading set; a missing key means not held back."""
    if include_held_back:
        return list(queries), 0
    kept = [item for item in queries if not item.get("held_back")]
    return kept, len(queries) - len(kept)


def spread(values: list[float]) -> dict:
    """Median, extremes and width of one metric over repeats; width 0 means deterministic."""
    values = list(values)
    low, high = min(values), max(values)
    return {"median": round(statistics.median(values), 3), "min": low, "max": high,
            "spread": round(high - low, 3), "deterministic": high == low}


def measure(vault: Path, queries: list[dict]) -> tuple[dict, float]:
    rows = []
    started = time.perf_counter()
    for item in queries:
        result = recall.ask(vault, item["q"], limit=5)
        top = result["hits"][0]["path"] if result["hits"] else None
        rows.append({
            "question": item["q"],
            "expect": item["expect"],
            "got": NO_COVERAGE if result["verdict"] == "none" else result["verdict"],
            "expect_path": item["path"],
            "top": top,
            "hit@1": bool(item["path"]) and top == item["path"],
            "hit@5": bool(item["path"]) and any(h["path"] == item["path"] for h in result["hits"]),
            "best": result["best"],
        })
    elapsed = time.perf_counter() - started

    answerable = [r for r in rows if r["expect"] == "covered"]
    unanswerable = [r for r in rows if r["expect"] in (NO_COVERAGE, "partial", "none")]
    said_covered = [r for r in rows if r["got"] == "covered"]

    return {
        "rows": rows,
        "recall@1": round(sum(r["hit@1"] for r in answerable) / max(len(answerable), 1), 3),
        "recall@5": round(sum(r["hit@5"] for r in answerable) / max(len(answerable), 1), 3),
        "verdict_accuracy": round(sum(r["got"] == r["expect"] for r in rows) / max(len(rows), 1), 3),
        "false_coverage": round(
            sum(r["got"] == "covered" for r in unanswerable) / max(len(unanswerable), 1), 3),
        "answer_precision": round(
            sum(r["expect"] == "covered" for r in said_covered) / max(len(said_covered), 1), 3),
        "abstention_rate": round(
            sum(r["got"] != "covered" for r in unanswerable) / max(len(unanswerable), 1), 3),
    }, elapsed


NO_COVERAGE = "no coverage"


def run(vault: Path, queries: list[dict], repeat: int = 3) -> dict:
    """Repeat the whole pass and report every metric as a median with its range."""
    if repeat < 1:
        raise ValueError("repeat must be at least 1")
    passes = []
    seconds = 0.0
    for _ in range(repeat):
        single, elapsed = measure(vault, queries)
        passes.append(single)
        seconds += elapsed
    report = {
        "queries": len(queries),
        "repeat": repeat,
        "elapsed_ms": round(seconds * 1000 / max(len(queries) * repeat, 1)),
        "spread": {name: spread([single[name] for single in passes]) for name in METRICS},
        "rows": passes[-1]["rows"],
    }
    for name in METRICS:
        report[name] = report["spread"][name]["median"]
    return report


def print_table(report: dict, skipped: int) -> None:
    print(f"{report['queries']} questions · {report['repeat']} runs each · "
          f"{report['elapsed_ms']} ms each")
    if skipped:
        print(f"{skipped} held back, skipped — pass --include-held-back to grade them")
    print()
    print(f"  {'metric':20} {'median':>7} {'min':>7} {'max':>7} {'spread':>7}")
    for name in METRICS:
        stats = report["spread"][name]
        print(f"  {LABELS[name]:20} {stats['median']:7.2f} {stats['min']:7.2f} "
              f"{stats['max']:7.2f} {stats['spread']:7.2f}")
    print("  answer precision: a 'covered' that is true · abstention: unanswerable, not claimed")
    print("  false coverage: wrong claims (lower is better) · verdict accuracy: exact class match")
    wide = [name for name in METRICS if report["spread"][name]["spread"]]
    if wide:
        detail = ", ".join(f"{LABELS[name]} {report['spread'][name]['spread']:.2f}"
                           f" (median {report['spread'][name]['median']:.2f})" for name in wide)
        print(f"\nspread over {report['repeat']} runs: {detail}")
    else:
        print(f"\nspread 0 on all {len(METRICS)} metrics over {report['repeat']} runs: "
              "the engine returned the same value every time.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Coverage and abstention eval for Chakshu.")
    parser.add_argument("--vault", default=str(HERE / "vault"))
    parser.add_argument("--queries", default=str(HERE / "queries.jsonl"))
    parser.add_argument("--repeat", type=int, default=3, help="runs per question (default 3)")
    parser.add_argument("--include-held-back", action="store_true",
                        help="grade the questions marked held_back instead of skipping them")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--verbose", action="store_true", help="show every question")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")

    queries, skipped = select_queries(load_queries(Path(args.queries)), args.include_held_back)
    report = run(Path(args.vault), queries, repeat=args.repeat)
    report["held_back_skipped"] = skipped
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    print_table(report, skipped)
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
