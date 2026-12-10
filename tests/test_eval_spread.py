"""Tests for the eval's spread reporting and its held-back gate.

The eval exists to be trusted, so the numbers it prints are checked here: the median and the
range of a fake metric list, the promise that a deterministic engine reports the same median
at `--repeat 1` and `--repeat 3`, and the rule that held-back questions never reach a tuning
run unless asked for.
"""

from __future__ import annotations

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE / "eval"
VAULT = EVAL / "vault"
QUERIES = EVAL / "queries.jsonl"

_spec = importlib.util.spec_from_file_location("eval_run", EVAL / "run.py")
assert _spec is not None and _spec.loader is not None
eval_run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(eval_run)


def json_output(argv):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = eval_run.main(argv)
    return code, json.loads(buffer.getvalue())


class SpreadMath(unittest.TestCase):
    def test_median_min_max_and_width(self):
        stats = eval_run.spread([0.5, 0.75, 1.0])
        self.assertEqual(stats["median"], 0.75)
        self.assertEqual(stats["min"], 0.5)
        self.assertEqual(stats["max"], 1.0)
        self.assertEqual(stats["spread"], 0.5)
        self.assertFalse(stats["deterministic"])

    def test_an_even_list_averages_the_middle(self):
        stats = eval_run.spread([0.4, 0.6])
        self.assertEqual(stats["median"], 0.5)
        self.assertEqual(stats["min"], 0.4)
        self.assertEqual(stats["max"], 0.6)

    def test_identical_values_are_zero_spread(self):
        stats = eval_run.spread([0.875, 0.875, 0.875])
        self.assertEqual(stats["median"], 0.875)
        self.assertEqual(stats["spread"], 0.0)
        self.assertTrue(stats["deterministic"])

    def test_metrics_are_reachable_by_name(self):
        report = eval_run.run(VAULT, eval_run.load_queries(QUERIES), repeat=1)
        for name in eval_run.METRICS:
            self.assertIn(name, report["spread"])
            self.assertEqual(report[name], report["spread"][name]["median"])


class DeterministicEngine(unittest.TestCase):
    def test_repeat_one_and_three_share_a_median(self):
        queries = eval_run.load_queries(QUERIES)
        one = eval_run.run(VAULT, queries, repeat=1)
        three = eval_run.run(VAULT, queries, repeat=3)
        for name in eval_run.METRICS:
            self.assertEqual(one["spread"][name]["median"], three["spread"][name]["median"], name)

    def test_the_engine_repeats_itself(self):
        report = eval_run.run(VAULT, eval_run.load_queries(QUERIES), repeat=3)
        for name in eval_run.METRICS:
            stats = report["spread"][name]
            self.assertEqual(stats["spread"], 0.0, name)
            self.assertTrue(stats["deterministic"], name)
            self.assertEqual(stats["min"], stats["max"], name)

    def test_text_says_spread_zero(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            eval_run.main(["--repeat", "3"])
        self.assertIn("spread 0", buffer.getvalue())


class HeldBack(unittest.TestCase):
    def items(self):
        return [
            {"q": "Does reranking improve retrieval quality?", "expect": "covered",
             "path": "rag/reranking.md"},
            {"q": "What is our policy on contractor equity?", "expect": "none", "path": None},
            {"q": "How many vacation days do new joiners get?", "expect": "none", "path": None,
             "held_back": True},
        ]

    def queries_file(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "queries.jsonl"
        path.write_text("\n".join(json.dumps(item) for item in self.items()), encoding="utf-8")
        return path

    def test_missing_key_is_not_held_back(self):
        kept, skipped = eval_run.select_queries(self.items())
        self.assertEqual(skipped, 1)
        self.assertEqual([item["q"] for item in kept],
                         ["Does reranking improve retrieval quality?",
                          "What is our policy on contractor equity?"])

    def test_default_run_skips_held_back(self):
        code, report = json_output(["--queries", str(self.queries_file()), "--json", "--repeat", "1"])
        self.assertEqual(code, 0)
        self.assertEqual(report["queries"], 2)
        self.assertEqual(report["held_back_skipped"], 1)

    def test_include_held_back_grades_them(self):
        code, report = json_output(["--queries", str(self.queries_file()), "--json",
                                    "--repeat", "1", "--include-held-back"])
        self.assertEqual(code, 0)
        self.assertEqual(report["queries"], 3)
        self.assertEqual(report["held_back_skipped"], 0)

    def test_fixture_holds_back_five_questions(self):
        queries = eval_run.load_queries(QUERIES)
        kept, skipped = eval_run.select_queries(queries)
        self.assertEqual(skipped, 5)
        self.assertEqual(len(kept), len(queries) - 5)


class JsonShape(unittest.TestCase):
    def test_json_has_a_spread_object_per_metric(self):
        code, report = json_output(["--json", "--repeat", "2"])
        self.assertEqual(code, 0)
        self.assertEqual(report["repeat"], 2)
        self.assertIn("spread", report)
        for name in eval_run.METRICS:
            stats = report["spread"][name]
            for key in ("median", "min", "max", "spread"):
                self.assertIn(key, stats, name)

    def test_repeat_flag_reaches_the_report(self):
        code, report = json_output(["--json", "--repeat", "4"])
        self.assertEqual(code, 0)
        self.assertEqual(report["repeat"], 4)
        self.assertEqual(report["queries"],
                         len(eval_run.select_queries(eval_run.load_queries(QUERIES))[0]))
        self.assertIn("rows", report)


if __name__ == "__main__":
    unittest.main()
