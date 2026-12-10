"""Tests for the held-back set: five questions the tuning run is never allowed to see.

Holding questions back is only worth anything if the set is what it claims to be: exactly
five, excluded from `run.py`'s default pass, graded by a module that refuses `--tune` and
writes nothing, and labelled with the ported vocabulary rather than the old engine's.

    python3 -m pytest tests/test_heldback.py -q
"""

from __future__ import annotations

import importlib.util
import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
EVAL = HERE / "eval"
VAULT = EVAL / "vault"
QUERIES = EVAL / "queries.jsonl"
LABELS = ("covered", "partial", "no coverage")


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


heldback = load_module("eval_heldback", EVAL / "heldback.py")
eval_run = load_module("eval_run", EVAL / "run.py")


def all_queries() -> list[dict]:
    return heldback.load_queries(QUERIES)


def held_items() -> list[dict]:
    return heldback.held_back(all_queries())


EXPECTED_ROWS = {
    "Does reranking improve retrieval quality?": ("covered", "rag/reranking.md", 1.0),
    "What is the Kafka retention policy?": ("partial", "infra/kafka-retention.md", 0.44),
    "What happened in the cache incident?": ("covered", "ops/incidents/2026-03-cache.md", 0.67),
    "When should I fertilise the pothos in winter?": ("partial", "plants/pothos.md", 0.5),
    "What is our policy on contractor equity?": ("no coverage", None, 0.0),
}


def test_exactly_five_questions_are_held_back():
    assert len(all_queries()) == 16
    assert len(held_items()) == 5
    assert len({item["q"] for item in held_items()}) == 5


def test_the_other_eleven_are_not_marked():
    rest = [item for item in all_queries() if not item.get("held_back")]
    assert len(rest) == 11
    for item in rest:
        assert not item.get("held_back", False), item["q"]


def test_the_five_span_the_three_verdicts():
    assert {item["expect"] for item in held_items()} == set(LABELS)


def test_every_label_is_one_of_the_three():
    for item in all_queries():
        assert item["expect"] in LABELS, item["q"]


def test_a_path_is_only_named_for_a_covered_question():
    for item in all_queries():
        if item["expect"] == "covered":
            assert item["path"], item["q"]
            assert (VAULT / item["path"]).is_file(), item["q"]
        else:
            assert item["path"] is None, item["q"]


def test_default_run_skips_the_held_back_questions():
    if not hasattr(eval_run, "select_queries"):
        pytest.skip("tests/eval/run.py has no held-back gate yet")
    kept, skipped = eval_run.select_queries(all_queries())
    assert (len(kept), skipped) == (11, 5)
    assert {item["q"] for item in held_items()}.isdisjoint({item["q"] for item in kept})


def test_default_run_reports_eleven_questions():
    if not hasattr(eval_run, "select_queries"):
        pytest.skip("tests/eval/run.py has no held-back gate yet")
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = eval_run.main(["--json", "--repeat", "1"])
    report = json.loads(buffer.getvalue())
    assert code == 0
    assert report["queries"] == 11
    assert report["held_back_skipped"] == 5


def test_include_held_back_grades_all_sixteen():
    if not hasattr(eval_run, "select_queries"):
        pytest.skip("tests/eval/run.py has no held-back gate yet")
    kept, skipped = eval_run.select_queries(all_queries(), include_held_back=True)
    assert (len(kept), skipped) == (16, 0)


def test_the_scorer_agrees_with_every_held_back_label():
    report = heldback.grade(VAULT, held_items())
    assert report["questions"] == 5
    assert report["score"] == 1.0
    assert report["mismatches"] == []
    rows = {row["question"]: row for row in report["rows"]}
    assert set(rows) == set(EXPECTED_ROWS)
    for question, (verdict, note, coverage) in EXPECTED_ROWS.items():
        assert rows[question]["expect"] == verdict, question
        assert rows[question]["got"] == verdict, question
        assert rows[question]["note"] == note, question
        assert rows[question]["coverage"] == coverage, question


def test_the_text_report_carries_the_score():
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = heldback.main([])
    output = buffer.getvalue()
    assert code == 0
    assert "5 held-back questions" in output
    assert "score 1.00" in output
    assert "no mismatches" in output


def test_tune_is_refused():
    with pytest.raises(SystemExit) as caught:
        heldback.main(["--tune"])
    assert "never used for tuning" in str(caught.value)


def test_grading_writes_nothing(tmp_path):
    copy = tmp_path / "vault"
    shutil.copytree(VAULT, copy)
    shutil.rmtree(copy / ".chak-index", ignore_errors=True)
    before = {path: (path.stat().st_mtime_ns, path.stat().st_size, path.is_dir())
              for path in copy.rglob("*")}
    heldback.grade(copy, held_items())
    after = {path: (path.stat().st_mtime_ns, path.stat().st_size, path.is_dir())
             for path in copy.rglob("*")}
    assert before == after
    assert not (copy / ".chak-index").exists()
