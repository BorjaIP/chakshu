"""Does the metric agree with its author? Nothing is published until ten answers are labelled.

A metric nobody checked is a number with a decimal point. `labels.md` holds ten answers; a
person reads each and writes `yes` or `no` in the last column. Until all ten cells hold a real
label this exits non-zero and prints `not calibrated: N/10 labelled`, which is the only thing
that stands between a proxy and a published mean. With ten labels it prints the agreement rate
and then every disagreement, question and both values — the disagreements are the point, a
metric that always agrees with its author has measured nothing.

Exit 0 means the metric stands; exit 2 means it was rejected and must be dropped rather than
published with a caveat, because below eight agreements in ten the proxy is guessing.

    python3 tests/eval/calibrate.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import evidence  # noqa: E402

REQUIRED = 10
ACCEPT_AT = 0.8


def audit(rows, metric_of) -> dict:
    """Compare the metric's yes/no with the hand labels, printing every disagreement.

    `metric_of` maps a question to today's metric, so the labels are judged against the code
    as it stands rather than against a number copied into the table when they were written.
    """
    filled = [row for row in rows if row["label"]]
    report = {"n": len(filled), "agree": 0, "agreement": 0.0, "disagreements": []}
    for row in filled:
        value = float(metric_of(row["question"]))
        said = "yes" if evidence.says_yes(value) else "no"
        if said == row["label"]:
            report["agree"] += 1
            continue
        report["disagreements"].append({
            "n": row["n"], "question": row["question"], "metric": round(value, 3),
            "said": said, "hand": row["label"],
        })
    report["agreement"] = round(report["agree"] / max(report["n"], 1), 3)

    print("calibrated: %d/%d labelled · agreement %.2f (%d/%d) · the metric says yes at %.2f"
          % (report["n"], REQUIRED, report["agreement"], report["agree"], report["n"],
             evidence.EVIDENCE_AT))
    if not report["disagreements"]:
        print("\nno disagreement: either the metric carries this judgment, or the labels "
              "were written by reading it. Both are worth saying out loud.")
        return report
    print("\n%d disagree:" % len(report["disagreements"]))
    for item in report["disagreements"]:
        print("  metric %.3f → %s · hand %s · %s"
              % (item["metric"], item["said"], item["hand"], item["question"]))
    return report


def main(argv=None, metric_of=None) -> int:
    parser = argparse.ArgumentParser(description="Hand-label calibration for the evidence metric.")
    parser.add_argument("--labels", default=str(evidence.DEFAULT_LABELS))
    parser.add_argument("--vault", default=str(evidence.DEFAULT_VAULT))
    args = parser.parse_args(argv)

    path = Path(args.labels)
    if not path.exists():
        print("not calibrated: 0/%d labelled" % REQUIRED)
        print("  %s does not exist" % path)
        return 1

    rows = evidence.load_labels(path)
    filled = [row for row in rows if row["label"]]
    if len(rows) < REQUIRED or len(filled) < REQUIRED:
        print("not calibrated: %d/%d labelled" % (len(filled), REQUIRED))
        open_rows = [str(row["n"]) for row in rows if not row["label"]]
        if open_rows:
            print("  unfinished: %s" % ", ".join(open_rows))
        print('  run python3 tests/eval/evidence.py --labels, read an answer with '
              'python3 hermes/recall.py ask "<question>" --root tests/eval/vault, '
              "then write yes or no in %s" % path.name)
        return 1

    vault = Path(args.vault)
    measure = metric_of or (lambda question: evidence.measure(vault, question)["metric"])
    report = audit(rows, measure)
    if report["agreement"] < ACCEPT_AT:
        print("\nrejected: agreement %.2f is below %.2f, so the proxy does not track the reader."
              % (report["agreement"], ACCEPT_AT))
        print("The metric is dropped instead of published with a caveat; the record stays in")
        print("this sheet and the numbers stay in docs/eval.md.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
