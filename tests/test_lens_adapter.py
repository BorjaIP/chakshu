"""Tests for the second lens: a measured adapter, or a failure that names its cause.

A search tool that is not installed must never look like a vault with no answers. Every way
the adapter can fail — no binary, a non-zero exit, output that is not a ranking — has its own
exit code and its own sentence on stderr, and each is exercised through a fake binary in
`tmp_path`. The fake ranks the note this repo's engine ranks first, so the two lenses are
compared on one vault and one label file instead of on numbers that never meet.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
EVAL = HERE / "eval"
SCRIPT = EVAL / "lens.py"
PAELLA = "cooking/paella.md"
KAFKA = "cooking/kafka.md"
NOTES = {
    PAELLA: "# Paella valenciana\n\nLa receta de paella valenciana lleva arroz, azafrán y pollo.\n",
    KAFKA: "# Kafka retention\n\nKafka keeps the log for fourteen days, then it compacts.\n",
}
JSON_OUT = """printf '%s\\n' '[{"path": "cooking/paella.md"}, {"path": "cooking/kafka.md"}]'"""
LINES_OUT = 'echo "cooking/paella.md"\necho "cooking/kafka.md"'
EMPTY_OUT = "exit 0"
EXIT_ONE = 'echo "index locked by another process" >&2\nexit 1'
JUNK_OUT = """printf '%s\\n' '@@@ backend exploded @@@'"""

_spec = importlib.util.spec_from_file_location("eval_lens", SCRIPT)
assert _spec is not None and _spec.loader is not None
lens = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lens)


def write_vault(directory) -> Path:
    root = Path(directory) / "vault"
    for rel, text in NOTES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def write_labels(directory, labels) -> Path:
    path = Path(directory) / "labels.jsonl"
    path.write_text("\n".join(json.dumps(item) for item in labels) + "\n", encoding="utf-8")
    return path


def fake(directory, body, name="fake-obsidian") -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def report(*args):
    proc = run(*args)
    payload = json.loads(proc.stdout) if proc.stdout.strip() else None
    return proc, payload


def snapshot(root) -> dict:
    """Every path under the vault with its bytes and timestamp, so a write cannot hide."""
    state = {}
    for path in sorted(Path(root).rglob("*")):
        rel = path.relative_to(root).as_posix()
        state[rel] = ("dir",) if path.is_dir() else (
            hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_size,
            path.stat().st_mtime_ns)
    return state


@pytest.fixture()
def vault(tmp_path):
    return write_vault(tmp_path)


@pytest.fixture()
def labels(tmp_path):
    return write_labels(tmp_path, [{"q": "receta de paella valenciana", "expect_path": PAELLA}])


class TestMeasuredLens:
    def test_json_ranking_is_parsed(self, vault, labels, tmp_path):
        proc, payload = report("--vault", str(vault), "--labels", str(labels),
                               "--adapter", "obsidian-cli",
                               "--binary", str(fake(tmp_path / "bin", JSON_OUT)), "--json")
        assert proc.returncode == 0
        assert proc.stderr == ""
        record = payload["adapters"]["obsidian-cli"]
        assert record["status"] == "measured"
        assert record["cause"] is None
        assert record["rows"][0]["ranked"][:2] == [PAELLA, KAFKA]
        assert record["metrics"]["recall@1"] == 1.0

    def test_plain_paths_are_parsed(self, vault, labels, tmp_path):
        proc, payload = report("--vault", str(vault), "--labels", str(labels),
                               "--adapter", "obsidian-cli",
                               "--binary", str(fake(tmp_path / "bin", LINES_OUT)), "--json")
        assert proc.returncode == 0
        assert proc.stderr == ""
        record = payload["adapters"]["obsidian-cli"]
        assert record["rows"][0]["ranked"] == [PAELLA, KAFKA]
        assert record["metrics"] == {"recall@1": 1.0, "recall@5": 1.0, "mrr": 1.0}

    def test_empty_output_is_a_measured_zero(self, vault, labels, tmp_path):
        proc, payload = report("--vault", str(vault), "--labels", str(labels),
                               "--adapter", "obsidian-cli",
                               "--binary", str(fake(tmp_path / "bin", EMPTY_OUT)), "--json")
        assert proc.returncode == 0
        record = payload["adapters"]["obsidian-cli"]
        assert record["status"] == "measured"
        assert record["metrics"]["recall@1"] == 0.0
        assert record["rows"][0]["ranked"] == []

    def test_bm25_and_the_adapter_are_comparable(self, vault, labels, tmp_path):
        ours_proc, ours_payload = report("--vault", str(vault), "--labels", str(labels),
                                         "--adapter", "bm25", "--json")
        theirs_proc, theirs_payload = report("--vault", str(vault), "--labels", str(labels),
                                             "--adapter", "obsidian-cli",
                                             "--binary", str(fake(tmp_path / "bin", JSON_OUT)),
                                             "--json")
        assert ours_proc.returncode == 0 and theirs_proc.returncode == 0
        ours = ours_payload["adapters"]["bm25"]
        theirs = theirs_payload["adapters"]["obsidian-cli"]
        assert ours_payload["labels_sha256"] == theirs_payload["labels_sha256"]
        assert ours["rows"][0]["top"] == theirs["rows"][0]["top"] == PAELLA
        assert ours["metrics"]["recall@1"] == theirs["metrics"]["recall@1"] == 1.0
        assert ours["metrics"]["mrr"] == theirs["metrics"]["mrr"] == 1.0

    def test_a_relative_binary_runs_from_the_vault(self, vault, labels, tmp_path):
        fake(tmp_path, JSON_OUT)
        proc = subprocess.run([sys.executable, str(SCRIPT), "--vault", str(vault),
                               "--labels", str(labels), "--adapter", "obsidian-cli",
                               "--binary", "./fake-obsidian"],
                              cwd=str(tmp_path), capture_output=True, text=True)
        assert proc.returncode == 0
        assert proc.stderr == ""

    def test_both_adapters_share_one_report(self, vault, labels, tmp_path):
        proc, payload = report("--vault", str(vault), "--labels", str(labels), "--json",
                               "--binary", str(fake(tmp_path / "bin", JSON_OUT)))
        assert proc.returncode == 0
        assert sorted(payload["adapters"]) == ["bm25", "obsidian-cli"]
        for record in payload["adapters"].values():
            assert record["status"] == "measured"


class TestNamedFailures:
    def test_missing_binary_exits_three(self, vault, labels):
        proc, payload = report("--vault", str(vault), "--labels", str(labels),
                               "--adapter", "obsidian-cli", "--json")
        assert proc.returncode == 3
        assert "not found" in proc.stderr
        assert "obsidian-cli" in proc.stderr
        record = payload["adapters"]["obsidian-cli"]
        assert record["status"] == "unavailable"
        assert record["code"] == 3
        assert "not found" in record["cause"]

    def test_a_named_binary_that_does_not_exist_names_the_path(self, vault, labels, tmp_path):
        missing = tmp_path / "gone" / "obsidian-cli"
        proc = run("--vault", str(vault), "--labels", str(labels),
                   "--adapter", "obsidian-cli", "--binary", str(missing))
        assert proc.returncode == 3
        assert str(missing) in proc.stderr
        assert "unavailable" in proc.stderr

    def test_non_zero_exit_exits_three(self, vault, labels, tmp_path):
        proc, payload = report("--vault", str(vault), "--labels", str(labels),
                               "--adapter", "obsidian-cli",
                               "--binary", str(fake(tmp_path / "bin", EXIT_ONE)), "--json")
        assert proc.returncode == 3
        assert "exited 1" in proc.stderr
        assert "index locked" in proc.stderr
        record = payload["adapters"]["obsidian-cli"]
        assert record["status"] == "unavailable"
        assert record["metrics"] is None
        assert "exited 1" in record["cause"]

    def test_unparseable_output_exits_four(self, vault, labels, tmp_path):
        proc, payload = report("--vault", str(vault), "--labels", str(labels),
                               "--adapter", "obsidian-cli",
                               "--binary", str(fake(tmp_path / "bin", JUNK_OUT)), "--json")
        assert proc.returncode == 4
        assert "unparseable" in proc.stderr
        assert "backend exploded" in proc.stderr
        record = payload["adapters"]["obsidian-cli"]
        assert record["status"] == "unparseable"
        assert record["code"] == 4
        assert record["rows"] == []

    def test_a_missing_label_file_exits_two(self, vault, tmp_path):
        proc = run("--vault", str(vault), "--labels", str(tmp_path / "absent.jsonl"),
                   "--adapter", "bm25")
        assert proc.returncode == 2
        assert "labels" in proc.stderr


class TestParsing:
    def test_empty_stdout_is_no_ranking(self, vault):
        assert lens.parse_output("", vault) == []
        assert lens.parse_output("   \n", vault) == []

    def test_json_container_and_single_result(self, vault):
        assert lens.parse_output('{"results": ["a.md"]}', vault) == ["a.md"]
        assert lens.parse_output('{"file": "cooking/paella.md"}', vault) == [PAELLA]

    def test_paths_are_vault_relative_and_unique(self, vault):
        payload = json.dumps([{"path": str(vault / PAELLA)}, {"note": "./cooking/paella.md"},
                             {"path": "../escape.md"}])
        assert lens.parse_output(payload, vault) == [PAELLA, "../escape.md"]

    def test_prose_between_paths_is_ignored(self, vault):
        assert lens.parse_output("searching vault…\ncooking/paella.md\n2 results\n", vault) == [PAELLA]

    def test_json_without_a_path_is_a_failure(self, vault):
        with pytest.raises(lens.Unparseable):
            lens.parse_output('{"results": [{"score": 3}]}', vault)
        with pytest.raises(lens.Unparseable):
            lens.parse_output('{"error": "boom"}', vault)

    def test_prose_without_a_path_is_a_failure(self, vault):
        with pytest.raises(lens.Unparseable):
            lens.parse_output("everything is on fire", vault)


class TestMetrics:
    def test_rank_one_and_two(self):
        rows = [{"expect_path": "a.md", "rank": 1}, {"expect_path": "b.md", "rank": 2},
                {"expect_path": None, "rank": 0}]
        assert lens.summarise(rows) == {"recall@1": 0.5, "recall@5": 1.0, "mrr": 0.75}

    def test_a_note_never_ranked_scores_zero(self):
        assert lens.measure(["x.md", "y.md"], "z.md") == 0
        assert lens.summarise([{"expect_path": "z.md", "rank": 0}])["mrr"] == 0.0


class TestVaultUntouched:
    def test_a_measured_run_writes_nothing(self, vault, labels, tmp_path):
        before = snapshot(vault)
        proc = run("--vault", str(vault), "--labels", str(labels),
                   "--adapter", "obsidian-cli",
                   "--binary", str(fake(tmp_path / "bin", JSON_OUT)))
        assert proc.returncode == 0
        assert snapshot(vault) == before
        assert not (vault / ".chak-index").exists()

    def test_a_failed_run_writes_nothing(self, vault, labels, tmp_path):
        before = snapshot(vault)
        proc = run("--vault", str(vault), "--labels", str(labels),
                   "--adapter", "obsidian-cli",
                   "--binary", str(fake(tmp_path / "bin", EXIT_ONE)))
        assert proc.returncode == 3
        assert snapshot(vault) == before
