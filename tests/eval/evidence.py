"""How much of the question did the answer actually quote? Rejected on 2026-12-10.

The eval so far counted list length, and a list of notes is not an answer: the titles were why
the notes ranked, so the reader already had them. This module counts the other thing — the
share of the question's own terms that the returned passages carry as text.

Ten answers were then labelled by hand, blind, and the proxy agreed with the reader 3 times in
10: it said yes to four answers a person threw out and no to three a person kept. Lexical
overlap is not answerhood. The metric is therefore **dropped**, not published with a caveat,
and this module stays as the record of what was tried. `calibrate.py` exits 2 below 80 %
agreement; a future proxy earns its number the same way or not at all.

    python3 tests/eval/evidence.py            # metric per question on the fixture
    python3 tests/eval/evidence.py --json
    python3 tests/eval/evidence.py --labels   # the ten questions to label by hand
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "hermes"))

import recall  # noqa: E402
from text import terms as question_terms  # noqa: E402
from text import tokenize  # noqa: E402

EVIDENCE_AT = 0.5
LABELLED = 10
DEFAULT_VAULT = HERE / "vault"
DEFAULT_QUERIES = HERE / "queries.jsonl"
DEFAULT_LABELS = HERE / "labels.md"
ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*(.+?)\s*\|\s*$")


def quoted_text(payload) -> list[str]:
    """Every passage string the answer hands the reader, in match order."""
    matches = payload.get("matches") if isinstance(payload, dict) else None
    out = []
    for match in matches or []:
        if not isinstance(match, dict):
            continue
        for passage in match.get("passages") or []:
            if isinstance(passage, dict) and isinstance(passage.get("text"), str):
                if passage["text"]:
                    out.append(passage["text"])
    return out


def evidence_share(payload, question) -> float:
    """The share of the question's stemmed terms that the quoted passages carry.

    Formula. Let `T` be the distinct stemmed terms of `question`, taken through the engine's
    own tokenizer and stopword list so the metric and the engine agree on what a word is. Let
    `Q` be the union of the stemmed terms of every passage text in the payload. Then

        evidence_share = |T ∩ Q| / |T|

    and 0.0 when `T` is empty or no passage text is quoted. Only passage text enters `Q`:
    a term that lives solely in a note's title, alias, tag or file name never counts, because
    the reader already had those — they are why the note ranked at all — so crediting them
    would be the list-length metric with a decimal point. The passages are the only text the
    answer pays for (`cost.passage_tokens`) and the only text a reader could not have written
    down from the hit list alone.

    `no coverage` quotes nothing, so it scores 0.0 by construction rather than by a special
    case, and a payload with no matches, no passages or no text returns 0.0 instead of raising.
    """
    wanted = set(question_terms(question or ""))
    if not wanted:
        return 0.0
    quoted = set()
    for text in quoted_text(payload):
        quoted.update(tokenize(text))
    if not quoted:
        return 0.0
    return round(len(wanted & quoted) / len(wanted), 3)


def says_yes(value, cut=EVIDENCE_AT) -> bool:
    """The metric's own verdict: at half the question's terms quoted, the answer carried it."""
    return float(value) >= cut


def summarise(rows) -> dict:
    """Mean, median and n over rows that carry a `metric`, or over bare numbers.

    The median is the published number: one answer of 0.0 and one of 1.0 should not average
    into a comfortable 0.5 if nine others sit at zero. With an even count it is the mean of the
    two middle values; with an odd count, the middle one.
    """
    values = []
    for row in rows or []:
        value = row.get("metric") if isinstance(row, dict) else row
        try:
            values.append(float(value))
        except (TypeError, ValueError):
            continue
    if not values:
        return {"mean": 0.0, "median": 0.0, "n": 0}
    values.sort()
    middle = len(values) // 2
    median = values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2
    return {"mean": round(sum(values) / len(values), 3), "median": round(median, 3),
            "n": len(values)}


def label_of(cell):
    """The hand label in one cell: `yes`, `no`, or None when the cell is not filled.

    Spanish is accepted because the person filling it is not obliged to write in English:
    `sí`, `si` and `s` all mean yes; `n` means no.
    """
    folded = unicodedata.normalize("NFKD", str(cell or "").strip().lower())
    value = "".join(character for character in folded if not unicodedata.combining(character))
    if value in ("yes", "si", "s", "y", "true", "1"):
        return "yes"
    if value in ("no", "n", "false", "0"):
        return "no"
    return None


def load_labels(path=None) -> list[dict]:
    """The hand-labelling table as rows: number, question, metric cell and hand cell."""
    path = Path(path or DEFAULT_LABELS)
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        found = ROW.match(line)
        if not found:
            continue
        number, question, metric, hand = found.groups()
        rows.append({"n": int(number), "question": question.strip(), "metric": metric.strip(),
                     "hand": hand.strip(), "label": label_of(hand)})
    return rows


def questions(path) -> list[str]:
    """The eval's questions, in file order."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [json.loads(line)["q"] for line in lines if line.strip()]


def measure(vault, question, limit=5) -> dict:
    """One row: the question, the verdict, the metric, and what the answer quoted."""
    result = recall.ask(vault, question, limit=limit)
    payload = result.get("payload") or {}
    cost = payload.get("cost") or {}
    return {
        "question": question,
        "verdict": payload.get("verdict") or "no coverage",
        "metric": evidence_share(payload, question),
        "passages": len(quoted_text(payload)),
        "passage_tokens": int(cost.get("passage_tokens") or 0),
    }


def answered(rows) -> list[dict]:
    """The rows the engine chose to answer; `no coverage` has no answer to judge."""
    return [row for row in rows if row["verdict"] != "no coverage"]


def worksheet(vault) -> int:
    """Print the ten questions to label, each with the number the reader is judging."""
    rows = load_labels()
    for row in rows:
        print("%2d. %.3f  %s" % (row["n"], measure(vault, row["question"])["metric"],
                                 row["question"]))
    filled = sum(1 for row in rows if row["label"])
    print()
    print("%d of %d labelled" % (filled, len(rows)))
    print('read an answer with: python3 hermes/recall.py ask "<question>" '
          "--root tests/eval/vault")
    print("then write yes or no in %s and run python3 tests/eval/calibrate.py"
          % DEFAULT_LABELS.name)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Share of a question's terms that the returned passages quote.")
    parser.add_argument("--vault", default=str(DEFAULT_VAULT))
    parser.add_argument("--queries", default=str(DEFAULT_QUERIES))
    parser.add_argument("--labels", action="store_true",
                        help="print the ten questions to label by hand")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    vault = Path(args.vault)

    if args.labels:
        return worksheet(vault)

    rows = [measure(vault, question) for question in questions(Path(args.queries))]
    answered_rows = answered(rows)
    summary = summarise(answered_rows)
    refused = len(rows) - len(answered_rows)
    if args.json:
        print(json.dumps({"rows": rows, "summary": summary, "answered": len(answered_rows),
                          "no_coverage": refused}, ensure_ascii=False, indent=2))
        return 0

    print("%d questions · %d answered · mean %.3f · median %.3f · n %d\n"
          % (len(rows), len(answered_rows), summary["mean"], summary["median"],
             summary["n"]))
    print("  %-12s %5s %3s  %s" % ("verdict", "share", "#p", "question"))
    for row in rows:
        print("  %-12s %.3f %3d  %s"
              % (row["verdict"], row["metric"], row["passages"], row["question"]))
    if refused:
        print("\n%d question(s) quoted nothing and are not in the mean: a refused answer "
              "scores 0.0 by definition." % refused)
    print("\nnot published: the metric must be hand-calibrated on %d answers first "
          "(tests/eval/calibrate.py)." % LABELLED)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
