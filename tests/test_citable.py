"""Tests for a citable answer: every match quotes something, and `covered` means text.

The defect these pin down is a verdict that says an answer exists while the reader receives
nothing to read: a note matched by its file name has no passage, and a note that is only a
heading and a fence has no prose at all. The first must still quote, from its summary; the
second must not keep `covered`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "hermes"))

import answer
import cache
import passages
import vault as vault_mod

REASON = "the best note has no quotable text"
EVAL_VAULT = HERE / "eval" / "vault"

KAFKA = """---
tags: [infra]
---
# Infrastructure

Topics keep seven days by default, sized by bytes when the volume is spiky. Compaction keeps
the last value per key and drops the history.
"""

TERRAFORM = """---
tags: [infra]
---
# Infrastructure

```hcl
backend "s3" {}
```
"""

QUEUE = """---
tags: [infra]
---
# Infrastructure

```yaml
max_lag: 10000
```
"""

CONSUMER = """# Consumer

The poll loop is a single goroutine and it never blocks on the broker for long.

## Backlog

The consumer drains the queue before the hour is out and the lag is measured every minute.
"""

ELSEWHERE = "# Elsewhere\n\nRice, saffron and a pan wide enough for two.\n"

FIRST = "The queue carries one message per row and the consumer drains it before the hour is out."
SECOND = ("A slow consumer is the only back pressure this system has, so the lag is measured "
          "every minute and paged at ten thousand messages.")
THIRD = ("When the broker is unreachable the consumer retries with a fixed backoff and the queue "
         "keeps growing in the meantime, which is the failure this runbook exists to catch.")
FOURTH = "Nothing else is paged from this service."
LONG = " ".join((FIRST, SECOND, THIRD, FOURTH))


def write(root: Path, relative: str, body: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def build(root: Path) -> Path:
    write(root, "infra/kafka retention.md", KAFKA)
    write(root, "infra/terraform state.md", TERRAFORM)
    write(root, "infra/queue.md", QUEUE)
    write(root, "notes/consumer.md", CONSUMER)
    write(root, "notes/elsewhere.md", ELSEWHERE)
    return root


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch, tmp_path):
    monkeypatch.setattr(vault_mod, "CONFIG_PATH", tmp_path / "absent-config.md")
    monkeypatch.delenv("CHAK_BUDGET_TOKENS", raising=False)


@pytest.fixture
def root(tmp_path):
    return build(tmp_path / "vault")


def config_of(root):
    return vault_mod.load_config(root, root / "absent-config.md")


def ask(root, question):
    return answer.solve(root, config_of(root), question)[0]


def ask_with_code(root, question):
    return answer.solve(root, config_of(root), question)


def match_of(payload, note):
    return next(item for item in payload["matches"] if item["note"] == note)


def passages_of(payload, note):
    return match_of(payload, note)["passages"]


def test_a_note_matched_by_its_file_name_quotes_its_summary(root):
    payload = ask(root, "kafka retention")
    assert payload["verdict"] == "covered"
    assert payload.get("verdict_adjusted") is None
    quoted = passages_of(payload, "infra/kafka retention.md")
    assert quoted
    assert quoted[0]["text"].startswith("Topics keep seven days")
    assert match_of(payload, "infra/kafka retention.md")["quoted"] is True


def test_the_summary_passage_keeps_the_path_line_and_heading(root):
    passage = passages_of(ask(root, "kafka retention"), "infra/kafka retention.md")[0]
    assert passage["path"] == "infra/kafka retention.md"
    assert passage["line"] >= 1
    source = (root / passage["path"]).read_text(encoding="utf-8").splitlines()
    assert "Topics keep seven days" in source[passage["line"] - 1]
    assert passage["heading"] == "Infrastructure"


def test_a_note_without_prose_is_downgraded_to_partial(root):
    payload, code = ask_with_code(root, "terraform state")
    top = payload["matches"][0]
    assert top["note"] == "infra/terraform state.md"
    assert top["passages"] == []
    assert top["quoted"] is False
    assert payload["verdict"] == "partial"
    assert payload["verdict_adjusted"] == REASON
    assert code == answer.EXIT["partial"]


def test_a_partial_answer_keeps_its_verdict_and_reports_quoted(root):
    payload, code = ask_with_code(root, "queue")
    assert payload["verdict"] == "partial"
    assert payload.get("verdict_adjusted") is None
    assert code == answer.EXIT["partial"]
    assert match_of(payload, "infra/queue.md")["quoted"] is False
    assert match_of(payload, "notes/consumer.md")["quoted"] is True
    for match in payload["matches"]:
        assert match["quoted"] == bool(match["passages"])


def test_a_summary_is_quoted_only_when_no_passage_carries_a_term(root):
    quoted = passages_of(ask(root, "queue"), "notes/consumer.md")[0]["text"]
    assert quoted.startswith("The consumer drains the queue")
    assert "The poll loop" not in quoted


def test_a_cached_covered_payload_without_passages_is_downgraded(root):
    stale = json.loads(json.dumps(ask(root, "kafka retention")))
    for match in stale["matches"]:
        match["passages"] = []
        match.pop("quoted", None)
    stale["verdict"] = "covered"
    trimmed = answer.retrim(stale, budget=900)
    assert trimmed["verdict"] == "partial"
    assert trimmed["verdict_adjusted"] == REASON
    assert trimmed["cost"]["passage_tokens"] == 0
    assert trimmed["cost"]["budget_tokens"] == 900


def test_a_cached_answer_is_downgraded_on_its_way_out(root):
    stale = json.loads(json.dumps(ask(root, "kafka retention")))
    for match in stale["matches"]:
        match["passages"] = []
        match["quoted"] = False
    stale["verdict"] = "covered"
    config = config_of(root)
    scope = {"registry": answer.registry_hash(root, config)}
    cache.write_cached("kafka retention", scope, stale,
                       directory=answer.cache_dir(root, config), cited={})
    served, code = answer.cached_solve(root, config, "kafka retention")
    assert served["cached"] is True
    assert served["verdict"] == "partial"
    assert served["verdict_adjusted"] == REASON
    assert code == answer.EXIT["partial"]


def test_retrim_keeps_a_covered_answer_that_still_quotes(root):
    trimmed = answer.retrim(json.loads(json.dumps(ask(root, "kafka retention"))), budget=900)
    assert trimmed["verdict"] == "covered"
    assert "verdict_adjusted" not in trimmed
    assert trimmed["matches"][0]["quoted"] is True


def test_cost_counts_the_summary_passages(root):
    payload = ask(root, "kafka retention")
    quoted = [(match["note"], item["text"]) for match in payload["matches"]
              for item in match["passages"]]
    assert quoted
    assert payload["cost"]["passage_tokens"] == sum(passages.estimate_tokens(text)
                                                    for _note, text in quoted)
    summary = passages_of(payload, "infra/kafka retention.md")[0]["text"]
    assert payload["cost"]["passage_tokens"] == passages.estimate_tokens(summary)


def test_a_summary_is_trimmed_to_a_sentence_boundary(tmp_path):
    write(tmp_path, "notes/queue.md", "# Queue\n\n" + LONG + "\n")
    page = vault_mod.Page(tmp_path / "notes/queue.md", tmp_path)
    passage = passages.summary_passage(page)
    assert passage is not None
    assert len(LONG) > passages.SUMMARY_CHARS
    assert passage["text"] == " ".join((FIRST, SECOND, THIRD))


def test_a_note_without_prose_has_no_summary_passage(tmp_path):
    write(tmp_path, "notes/fenced.md", TERRAFORM)
    page = vault_mod.Page(tmp_path / "notes/fenced.md", tmp_path)
    assert passages.summary_passage(page) is None


def test_no_coverage_still_quotes_nothing(root):
    payload = ask(root, "receta de paella valenciana")
    assert payload["verdict"] == "no coverage"
    assert all(match["quoted"] is False for match in payload["matches"])
    assert payload["cost"]["passage_tokens"] == 0
    assert "verdict_adjusted" not in payload


def test_the_fixture_that_found_the_defect_now_quotes_every_answer():
    config = vault_mod.load_config(EVAL_VAULT, EVAL_VAULT / "absent-config.md")
    for question in ("What is the Kafka retention policy?",
                     "When should I fertilise the pothos in winter?",
                     "What happened in the cache incident?"):
        payload = answer.solve(EVAL_VAULT, config, question)[0]
        assert payload["verdict"] in ("covered", "partial")
        assert payload["matches"][0]["quoted"] is True
        assert payload["matches"][0]["passages"][0]["text"]
