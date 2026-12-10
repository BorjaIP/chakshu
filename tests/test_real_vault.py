"""Tests for the real-vault eval: labels in, metrics and exit codes out, nothing written.

The harness is the only thing that ships, because the vault its labels were written against
lives outside this repo. So the contract is checked against a four-note vault built in
`tmp_path`: perfect labels score 1.0 and exit 0, a wrong `expect_path` drops recall and trips
the gate, an unanswerable row the engine claims is reported as false coverage, a malformed
line exits 2 with a message and no traceback, `--suggest` emits JSONL whose paths exist, and
neither mode writes a byte to the vault or to the label file.
"""

from __future__ import annotations

import importlib.util
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
EVAL = HERE / "eval"
EXAMPLE = EVAL / "real-labels.example.jsonl"

NOTES = {
    "notes/retrieval.md": """---
title: Hybrid retrieval
tags: [rag, retrieval]
---
# Hybrid retrieval

Hybrid retrieval fuses BM25 with dense vectors, then reranks the top candidates with a cross
encoder. The lexical side keeps exact names findable; the dense side catches paraphrases.
""",
    "notes/backups.md": """---
title: Backup rotation
tags: [ops]
---
# Backup rotation

The nightly backup is a restic snapshot of Postgres. Snapshots are rotated weekly: the newest
fourteen days stay hot, older ones are pruned after the monthly restore drill.
""",
    "notes/onboarding.md": """---
title: Onboarding checklist
tags: [people]
---
# Onboarding checklist

Day one covers the laptop, the accounts and the buddy meeting. The onboarding checklist is
signed off by the hiring manager before the first week ends.
""",
    "notes/pothos.md": """---
title: Watering the pothos
tags: [plants]
---
# Watering the pothos

The pothos wants water when the top soil is dry, less in winter. Fertilise monthly in spring.
""",
}

RETRIEVAL_ROW = {
    "q": "How does hybrid retrieval fuse BM25 and dense vectors?",
    "expect_path": "notes/retrieval.md",
    "answerable": True,
}
UNANSWERABLE_ROW = {"q": "What is our policy on contractor equity?", "answerable": False}


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


real_vault = load_module("eval_real_vault", EVAL / "real_vault.py")


@pytest.fixture()
def vault(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    for rel, text in NOTES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def write_labels(path: Path, rows: list[dict]) -> Path:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def run_main(*argv) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = real_vault.main([str(item) for item in argv])
    return code, out.getvalue(), err.getvalue()


def run_json(*argv) -> tuple[int, dict, str]:
    code, out, err = run_main(*argv, "--json")
    return code, json.loads(out), err


def tree(root: Path) -> dict:
    return {path.relative_to(root).as_posix(): (path.stat().st_size, path.stat().st_mtime_ns)
            for path in sorted(root.rglob("*")) if path.is_file()}


def test_example_labels_are_four_rows_with_one_unanswerable(vault):
    rows = real_vault.load_labels(EXAMPLE)
    assert len(rows) == 4
    assert sum(1 for row in rows if not row["answerable"]) == 1
    paths = {row["expect_path"] for row in rows if row["answerable"]}
    assert len(paths) == 3
    for path in paths:
        assert (vault / path).is_file(), path


def test_perfect_labels_score_one_and_exit_zero(vault, tmp_path):
    labels = write_labels(tmp_path / "perfect.jsonl", real_vault.load_labels(EXAMPLE))
    code, report, err = run_json("--vault", vault, "--labels", labels)
    assert code == 0, err
    assert report["questions"] == 4
    assert report["answerable"] == 3
    assert report["unanswerable"] == 1
    assert report["recall@1"] == 1.0
    assert report["recall@5"] == 1.0
    assert report["mrr"] == 1.0
    assert report["false_coverage"] == 0.0
    assert report["abstention"] == 1.0
    assert report["failures"] == []


def test_text_report_prints_the_metrics_and_the_counts(vault, tmp_path):
    labels = write_labels(tmp_path / "perfect.jsonl", real_vault.load_labels(EXAMPLE))
    code, out, _err = run_main("--vault", vault, "--labels", labels)
    assert code == 0
    assert "4 labels · 3 answerable · 1 unanswerable" in out
    assert "recall@1        1.000" in out
    assert "mrr             1.000" in out
    assert "false coverage  0.000" in out


def test_a_wrong_expect_path_drops_recall_and_trips_the_gate(vault, tmp_path):
    wrong = dict(RETRIEVAL_ROW, expect_path="notes/backups.md")
    labels = write_labels(tmp_path / "wrong.jsonl", [wrong])
    code, report, _err = run_json("--vault", vault, "--labels", labels)
    assert code == 1
    assert report["recall@1"] == 0.0
    assert report["mrr"] == 0.0
    assert report["failures"]
    assert report["rows"][0]["top"] == "notes/retrieval.md"

    relaxed = run_main("--vault", vault, "--labels", labels, "--min-recall1", "0", "--min-mrr", "0")
    assert relaxed[0] == 0


def test_an_unanswerable_row_the_engine_claims_is_false_coverage(vault, tmp_path):
    rows = [RETRIEVAL_ROW, dict(RETRIEVAL_ROW, answerable=False)]
    rows[1].pop("expect_path")
    labels = write_labels(tmp_path / "claimed.jsonl", rows)
    code, report, _err = run_json("--vault", vault, "--labels", labels)
    assert code == 0
    assert report["false_coverage"] == 1.0
    assert report["abstention"] == 0.0
    claimed = report["rows"][1]
    assert claimed["answerable"] is False
    assert claimed["verdict"] == "covered"
    assert claimed["rank"] is None
    assert claimed["hit@1"] is False


def test_a_label_file_with_no_answerable_row_cannot_pass(vault, tmp_path):
    labels = write_labels(tmp_path / "bare.jsonl", [UNANSWERABLE_ROW])
    code, _out, err = run_main("--vault", vault, "--labels", labels)
    assert code == 2
    assert "no answerable row" in err


@pytest.mark.parametrize("line", [
    '{"q": "x", "expect_path": "notes/retrieval.md"}',
    '{"q": "", "expect_path": "notes/retrieval.md", "answerable": true}',
    '{"q": "x", "expect_path": "notes/retrieval.md", "answerable": "yes"}',
    '{"q": "x", "answerable": true}',
    '["not an object"]',
])
def test_a_malformed_line_exits_two_with_a_message(vault, tmp_path, line):
    labels = tmp_path / "broken.jsonl"
    labels.write_text(line + "\n", encoding="utf-8")
    code, _out, err = run_main("--vault", vault, "--labels", labels)
    assert code == 2
    assert "broken.jsonl:1" in err
    assert "Traceback" not in err


def test_malformed_json_and_a_missing_file_exit_two(vault, tmp_path):
    labels = tmp_path / "torn.jsonl"
    labels.write_text(
        '{"q": "x", "expect_path": "notes/retrieval.md", "answerable": true}\n'
        "not json at all\n", encoding="utf-8")
    code, _out, err = run_main("--vault", vault, "--labels", labels)
    assert code == 2
    assert "torn.jsonl:2: not JSON" in err
    assert "Traceback" not in err

    code, _out, err = run_main("--vault", vault, "--labels", tmp_path / "absent.jsonl")
    assert code == 2
    assert "cannot read labels" in err
    assert "Traceback" not in err


def test_suggest_emits_parseable_rows_whose_paths_exist(vault):
    code, out, err = run_main("--vault", vault, "--suggest", "3")
    assert code == 0
    rows = [json.loads(line) for line in out.splitlines() if line.strip()]
    assert len(rows) == 3
    for row in rows:
        assert set(row) == {"q", "expect_path", "answerable"}
        assert row["answerable"] is True
        assert row["q"].endswith("?")
        assert (vault / row["expect_path"]).is_file(), row
    assert len({row["expect_path"] for row in rows}) == 3
    assert "human" in err


def test_suggest_falls_back_to_the_first_heading(tmp_path):
    root = tmp_path / "plain-vault"
    (root / "notes").mkdir(parents=True)
    (root / "notes" / "plain.md").write_text("# Plain heading\n\nSome prose.\n", encoding="utf-8")
    code, out, err = run_main("--vault", root, "--suggest", "1")
    assert code == 0
    row = json.loads(out.strip())
    assert row == {"q": "What does Plain heading cover?", "expect_path": "notes/plain.md",
                   "answerable": True}
    assert "human" in err


def test_suggest_returns_every_note_when_asked_for_more(vault):
    code, out, _err = run_main("--vault", vault, "--suggest", "50")
    assert code == 0
    rows = [json.loads(line) for line in out.splitlines() if line.strip()]
    assert len(rows) == len(NOTES)
    assert {row["expect_path"] for row in rows} == set(NOTES)


def test_a_missing_vault_exits_two(tmp_path):
    code, _out, err = run_main("--vault", tmp_path / "nope", "--labels", EXAMPLE)
    assert code == 2
    assert "vault not found" in err
    assert "Traceback" not in err


def test_scoring_and_suggesting_write_nothing(vault, tmp_path):
    labels = write_labels(tmp_path / "labels.jsonl", real_vault.load_labels(EXAMPLE))
    before = tree(vault)
    payload = labels.read_bytes()
    stamp = (labels.stat().st_size, labels.stat().st_mtime_ns)

    run_main("--vault", vault, "--labels", labels, "--json")
    run_main("--vault", vault, "--suggest", "10")

    assert tree(vault) == before
    assert labels.read_bytes() == payload
    assert (labels.stat().st_size, labels.stat().st_mtime_ns) == stamp
    assert not (vault / ".chak-index").exists()
