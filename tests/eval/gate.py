#!/usr/bin/env python3
"""The baseline gate: a published number that can only move in one direction is a claim.

`tests/eval/run.py` reports the metrics and `baseline.json` remembers the best ones. This gate
fails when false coverage rises or abstention falls — the two numbers that say the tool starts
answering things it should refuse — and when recall or verdict accuracy drop below the recorded
line. A regression must name the question that caused it, not appear as a smaller number in a
table nobody reads.

Raising the baseline is deliberate: `--accept --note "why"` rewrites `baseline.json` and appends
that note to the changelog under `docs/eval.md`. Without the note the flag does nothing, because
a baseline loosened in silence is the claim this gate exists to prevent.

    python3 tests/eval/gate.py                       # compare with the baseline
    python3 tests/eval/gate.py --accept --note "..."  # record a better line, and why
"""

from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BASELINE = HERE / "baseline.json"
CHANGELOG = REPO / "docs" / "eval.md"
HEADING = "## Baseline changelog"

WATCHED = ("false_coverage", "abstention_rate", "recall@1", "verdict_accuracy")
LOWER_IS_BETTER = {"false_coverage"}


def measure(repeat=3) -> dict:
    """The eval's own numbers, taken from the same run a person would read."""
    result = subprocess.run([sys.executable, str(HERE / "run.py"), "--json", "--repeat", str(repeat)],
                            capture_output=True, text=True, timeout=900)
    if result.returncode not in (0, 1, 2, 3):
        raise SystemExit("gate: the eval did not run: %s" % (result.stderr or result.stdout)[-400:])
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise SystemExit("gate: the eval printed no JSON: %s" % result.stdout[-400:])
    return {name: float(report.get(name) or 0.0) for name in WATCHED}


def regressions(now: dict, baseline: dict) -> list[dict]:
    """Where the numbers moved the wrong way, worst first."""
    out = []
    for name in WATCHED:
        before = float(baseline.get(name) or 0.0)
        after = float(now.get(name) or 0.0)
        worse = after > before if name in LOWER_IS_BETTER else after < before
        if worse:
            out.append({"metric": name, "baseline": before, "now": after,
                        "delta": round(after - before, 3)})
    return sorted(out, key=lambda row: -abs(row["delta"]))


def record(note: str, now: dict, path=BASELINE, changelog=CHANGELOG) -> Path:
    """Write the new line and the reason it moved, so the change has a witness."""
    data = dict(json.loads(Path(path).read_text(encoding="utf-8")))
    data.update({name: now[name] for name in WATCHED})
    data["set_at"] = datetime.date.today().isoformat()
    Path(path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    text = Path(changelog).read_text(encoding="utf-8")
    line = "- %s — baseline set to false coverage %.3f, abstention %.3f, recall@1 %.3f, " \
           "verdict accuracy %.3f: %s" % (data["set_at"], data["false_coverage"],
                                          data["abstention_rate"], data["recall@1"],
                                          data["verdict_accuracy"], note.strip())
    if HEADING not in text:
        text = text.rstrip() + "\n\n" + HEADING + "\n\n" + line + "\n"
    else:
        head, rest = text.split(HEADING, 1)
        body = rest.strip("\n")
        text = head + HEADING + "\n\n" + line + ("\n\n" + body + "\n" if body else "\n")
    Path(changelog).write_text(text, encoding="utf-8")
    return Path(path)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Fail when the published numbers get worse")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--accept", action="store_true",
                        help="rewrite the baseline; requires --note, and appends it to docs/eval.md")
    parser.add_argument("--note", default="")
    parser.add_argument("--baseline", default=str(BASELINE))
    args = parser.parse_args(argv)

    now = measure(args.repeat)
    baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    print("now:      " + ", ".join("%s %.3f" % (name, now[name]) for name in WATCHED))
    print("baseline: " + ", ".join("%s %.3f" % (name, float(baseline.get(name) or 0.0))
                                   for name in WATCHED))

    if args.accept:
        if not args.note.strip():
            print("gate: --accept needs --note: a baseline moved in silence is not a measurement.")
            return 2
        written = record(args.note, now, path=Path(args.baseline))
        print("gate: baseline written to %s and recorded in docs/eval.md" % written)
        return 0

    worse = regressions(now, baseline)
    if worse:
        print("\nregression%s:" % ("s" if len(worse) > 1 else ""))
        for row in worse:
            print("  %-18s %.3f -> %.3f (%+.3f)" % (row["metric"], row["baseline"],
                                                     row["now"], row["delta"]))
        print("\nthe eval names the questions that disagree; fix the cause or, if the line really")
        print("moved on purpose, run this gate with --accept --note \"why\".")
        return 1
    print("\nno regression: every watched metric is at or better than the recorded line.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
