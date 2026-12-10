"""The baseline gate: numbers that can only move in one direction are a claim, not a measurement.

These tests hold the gate to its own rule — a rise in false coverage and a fall in abstention
fail, an equal or better run passes, and the baseline cannot be raised without a written reason
appearing in the changelog.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests" / "eval"))

import gate  # noqa: E402

GOOD = {"false_coverage": 0.0, "abstention_rate": 1.0, "recall@1": 1.0, "verdict_accuracy": 1.0}


def baseline_file(tmp_path, **overrides):
    data = dict(GOOD, set_at="2026-12-10", questions=11)
    data.update(overrides)
    path = tmp_path / "baseline.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path, data


def test_a_worse_false_coverage_is_a_regression(tmp_path):
    path, baseline = baseline_file(tmp_path)
    worse = gate.regressions(dict(GOOD, false_coverage=0.1), baseline)
    assert [row["metric"] for row in worse] == ["false_coverage"]
    assert worse[0]["delta"] == pytest.approx(0.1)


def test_a_lower_abstention_is_a_regression_but_a_higher_one_is_not(tmp_path):
    _path, baseline = baseline_file(tmp_path)
    assert gate.regressions(dict(GOOD, abstention_rate=0.5), baseline)
    assert not gate.regressions(dict(GOOD, abstention_rate=1.0), baseline)


def test_better_and_equal_runs_pass():
    assert not gate.regressions(dict(GOOD, false_coverage=0.0), GOOD)
    assert not gate.regressions({**GOOD, "recall@1": 1.0}, GOOD)


def test_loosening_the_baseline_needs_a_note(tmp_path, monkeypatch, capsys):
    path, _baseline = baseline_file(tmp_path)
    monkeypatch.setattr(gate, "measure", lambda repeat=3: dict(GOOD, false_coverage=0.0))
    code = gate.main(["--accept", "--baseline", str(path)])
    assert code == 2
    assert "needs --note" in capsys.readouterr().out


def test_accepting_writes_the_line_and_the_changelog(tmp_path, monkeypatch, capsys):
    path, _baseline = baseline_file(tmp_path)
    path.write_text(json.dumps({**GOOD, "recall@1": 0.9}), encoding="utf-8")
    changelog = tmp_path / "eval.md"
    changelog.write_text("# The eval\n\nsome prose\n", encoding="utf-8")
    monkeypatch.setattr(gate, "measure", lambda repeat=3: {**GOOD, "recall@1": 1.0})

    saved = gate.record("a better ranking on the fixture", {**GOOD, "recall@1": 1.0},
                        path=path, changelog=changelog)

    assert saved == path
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["recall@1"] == 1.0
    text = changelog.read_text(encoding="utf-8")
    assert "## Baseline changelog" in text
    assert "a better ranking on the fixture" in text


def test_the_changelog_keeps_the_prose_above_it(tmp_path):
    path, _baseline = baseline_file(tmp_path)
    changelog = tmp_path / "eval.md"
    changelog.write_text("# The eval\n\nthe body\n\n## Baseline changelog\n\n- old line\n",
                         encoding="utf-8")
    gate.record("second change", dict(GOOD), path=path, changelog=changelog)
    text = changelog.read_text(encoding="utf-8")
    assert text.startswith("# The eval\n\nthe body")
    assert "- old line" in text
    assert text.count(": second change") == 1


def test_the_gate_fails_on_a_regression_and_passes_when_clean(tmp_path, monkeypatch, capsys):
    path, _baseline = baseline_file(tmp_path)
    monkeypatch.setattr(gate, "measure", lambda repeat=3: dict(GOOD, false_coverage=0.2))
    assert gate.main(["--baseline", str(path)]) == 1
    assert "false_coverage" in capsys.readouterr().out

    monkeypatch.setattr(gate, "measure", lambda repeat=3: dict(GOOD))
    assert gate.main(["--baseline", str(path)]) == 0
