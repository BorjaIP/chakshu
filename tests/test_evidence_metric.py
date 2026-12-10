"""Tests for the evidence metric and the gate that keeps it unpublished.

A proxy can be held to two things: the formula it claims, and the refusal to be quoted before
a person has checked ten answers. These tests hold it to both.

    python3 -m pytest tests/test_evidence_metric.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hermes"))
sys.path.insert(0, str(ROOT / "tests" / "eval"))

import calibrate  # noqa: E402
import evidence  # noqa: E402

SHEET = "| # | question | metric | hand (yes/no) |\n|---|---|---|---|\n"
EMPTY = "<fill: yes|no>"


def answer(*texts, note="rag/chunking.md"):
    """A payload shaped like the engine's: one note, one quoted passage per string."""
    return {"verdict": "covered", "matches": [{
        "note": note,
        "terms": ["chunk"],
        "passages": [{"path": note, "line": 7, "heading": "", "text": text}
                     for text in texts],
    }]}


def sheet(path, rows):
    """A labels table written the way a person fills it in."""
    body = "\n".join("| %d | %s | %.2f | %s |" % (n, question, value, hand)
                     for n, (question, value, hand) in enumerate(rows, start=1))
    path.write_text(SHEET + body + "\n", encoding="utf-8")
    return path


def test_a_term_the_passage_carries_is_evidence():
    quoted = answer("Chunk size follows the question.")
    assert evidence.evidence_share(quoted, "How do we chunk documents?") == 0.5


def test_the_share_is_the_fraction_of_the_question_the_passages_quote():
    quoted = answer("Chunk size follows the question.")
    assert evidence.evidence_share(quoted, "How do we chunk?") == 1.0
    assert evidence.evidence_share(quoted, "How do we chunk documents?") == 0.5
    assert evidence.evidence_share(quoted, "How do we rotate the restic encryption key?") == 0.0


def test_a_term_only_in_the_title_is_not_evidence():
    titled = answer("Documents are split before they are embedded.", note="rag/chunking.md")
    assert evidence.evidence_share(titled, "chunking strategies") == 0.0
    unquoted = {"matches": [{"note": "rag/chunking.md", "terms": ["chunk"], "passages": []}]}
    assert evidence.evidence_share(unquoted, "chunking strategies") == 0.0


def test_the_share_is_over_the_union_of_every_quoted_passage():
    both = answer("Chunk size follows the question.",
                  "Documents are split before they are embedded.")
    assert evidence.evidence_share(both, "How do we chunk documents?") == 1.0


def test_no_coverage_quotes_nothing_and_scores_zero():
    for payload in ({"verdict": "no coverage", "matches": []},
                    {"verdict": "no coverage", "matches": [{"note": "rag/chunking.md"}]}):
        assert evidence.evidence_share(payload, "How do we chunk documents?") == 0.0


def test_a_payload_without_passages_never_raises():
    for payload in (None, {}, {"matches": None}, {"matches": [None, "x"]},
                    {"matches": [{"passages": [None, {}, {"text": ""}]}]}):
        assert evidence.evidence_share(payload, "How do we chunk documents?") == 0.0


def test_a_question_that_stems_to_nothing_scores_zero_instead_of_dividing_by_zero():
    assert evidence.evidence_share(answer("Chunk size follows the question."), "how do we") == 0.0


def test_summarise_takes_the_middle_row_of_an_odd_sheet():
    found = evidence.summarise([{"metric": 1.0}, {"metric": 0.0}, {"metric": 0.25}])
    assert found == {"mean": round(1.25 / 3, 3), "median": 0.25, "n": 3}


def test_summarise_averages_the_two_middles_of_an_even_sheet():
    found = evidence.summarise([{"metric": 1.0}, {"metric": 0.0}, {"metric": 0.75},
                                {"metric": 0.25}])
    assert found["median"] == 0.5
    assert found["mean"] == 0.5
    assert found["n"] == 4


def test_summarise_of_nothing_is_zero_not_a_crash():
    assert evidence.summarise([]) == {"mean": 0.0, "median": 0.0, "n": 0}


def test_the_metric_says_yes_only_at_half_the_question_quoted():
    assert evidence.says_yes(0.5) is True
    assert evidence.says_yes(evidence.EVIDENCE_AT) is True
    assert evidence.says_yes(0.499) is False


def test_a_hand_label_in_capitals_is_still_a_label():
    assert evidence.label_of(" YES ") == "yes"
    assert evidence.label_of(EMPTY) is None
    assert evidence.label_of("") is None


def test_calibrate_refuses_a_sheet_nobody_has_labelled(tmp_path, capsys):
    path = sheet(tmp_path / "labels.md", [("question %d" % n, 0.5, EMPTY) for n in range(1, 11)])
    assert calibrate.main(["--labels", str(path)]) == 1
    out = capsys.readouterr().out
    assert "not calibrated: 0/10 labelled" in out
    assert "unfinished: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10" in out


def test_calibrate_refuses_nine_labels_and_exits_non_zero(tmp_path, capsys):
    rows = [("question %d" % n, 0.5, "yes") for n in range(1, 10)]
    rows.append(("question 10", 0.5, EMPTY))
    path = sheet(tmp_path / "labels.md", rows)
    code = calibrate.main(["--labels", str(path)])
    out = capsys.readouterr().out
    assert code != 0
    assert "not calibrated: 9/10 labelled" in out
    assert "unfinished: 10" in out


def test_calibrate_without_a_sheet_refuses_instead_of_raising(tmp_path, capsys):
    assert calibrate.main(["--labels", str(tmp_path / "gone.md")]) == 1
    assert "not calibrated: 0/10 labelled" in capsys.readouterr().out


def test_calibrate_prints_the_rate_and_every_disagreement(tmp_path, capsys):
    hand = [("cache eviction", 0.10, "yes"), ("postgres replication", 0.90, "yes"),
            ("kafka retention", 0.20, "no"), ("hiring loop", 0.70, "no"),
            ("vat on services", 0.40, "yes"), ("backups retention", 0.60, "yes"),
            ("pothos in winter", 0.10, "no"), ("k8s ingress", 0.00, "no"),
            ("contractor equity", 0.30, "no"), ("reranking", 0.55, "yes")]
    today = {"cache eviction": 0.80, "postgres replication": 0.90, "kafka retention": 0.20,
             "hiring loop": 0.70, "vat on services": 0.40, "backups retention": 0.60,
             "pothos in winter": 0.10, "k8s ingress": 0.00, "contractor equity": 0.30,
             "reranking": 0.55}
    path = sheet(tmp_path / "labels.md", hand)

    code = calibrate.main(["--labels", str(path)], metric_of=lambda question: today[question])
    out = capsys.readouterr().out

    assert code == 0
    assert "agreement 0.80 (8/10)" in out
    assert "2 disagree:" in out
    assert out.count("  metric ") == 2
    assert "metric 0.700 → yes · hand no · hiring loop" in out
    assert "metric 0.400 → no · hand yes · vat on services" in out
    assert "cache eviction" not in out


def test_calibrate_rejects_a_metric_that_disagrees_with_the_reader(tmp_path, capsys):
    """Seven disagreements in ten is a proxy guessing, and it has to be dropped, not shipped."""
    hand = [("cache eviction", 0.10, "yes"), ("postgres replication", 0.90, "yes"),
            ("kafka retention", 0.20, "no"), ("hiring loop", 0.70, "no"),
            ("vat on services", 0.40, "yes"), ("backups retention", 0.60, "yes"),
            ("pothos in winter", 0.10, "no"), ("k8s ingress", 0.00, "no"),
            ("contractor equity", 0.30, "no"), ("reranking", 0.55, "yes")]
    path = sheet(tmp_path / "labels.md", hand)
    today = {question: 0.90 for question, _value, _hand in hand}

    code = calibrate.main(["--labels", str(path)], metric_of=lambda question: today[question])
    out = capsys.readouterr().out

    assert code == 2
    assert "rejected: agreement" in out
    assert "dropped instead of published" in out
