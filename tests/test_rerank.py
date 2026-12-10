"""Tests for the optional Jev filter: privacy, the call, and the two pins."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "hermes"))

import rerank

FAKE = HERE / "fake_jev"
JEV_VARS = ("HOME", "PASSAGE_CHARS", "PRIVATE_CHARS", "THRESHOLD", "TOP_K", "ORDER", "PRIVACY")


def write(root: Path, relative: str, body: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for prefix in ("CHAK_JEV_", "PKM_JEV_", "FAKE_JEV_"):
        for name in list(os.environ):
            if name.startswith(prefix):
                monkeypatch.delenv(name, raising=False)
    for name in ("jevkit", "jevkit.rerank"):
        monkeypatch.delitem(sys.modules, name, raising=False)


@pytest.fixture()
def vault(tmp_path):
    write(tmp_path, "notes/public.md",
          "---\ntitle: Public note\ntags: [rag]\n---\n\n" + "public body words " * 60)
    write(tmp_path, "private/secret.md",
          "---\ntitle: Secret note\n---\n\n" + "private lead words " * 60)
    return tmp_path


@pytest.fixture()
def fake_jev(monkeypatch):
    monkeypatch.syspath_prepend(str(FAKE))
    monkeypatch.setenv("CHAK_JEV_HOME", str(FAKE))
    return FAKE


PRIVATE = ("private/",)


def matches(*notes):
    return [{"note": note, "score": 3.0, "terms": ["chunk"]} for note in notes]


def payload_of(*notes):
    return {"query": "chunking", "verdict": "covered", "coverage": 0.7,
            "matches": [{"note": note, "score": 3.0 - index, "terms": ["chunk"]}
                        for index, note in enumerate(notes)]}


def result_of(order, selected, scores, answerable=None, screening="jev+local"):
    return {"status": "ok", "screening": screening, "order": list(order),
            "selected": list(selected), "scores": scores, "answerable": answerable,
            "latency_ms": 1, "usage": {}, "withheld": [], "dropped_injection": []}


def test_settings_resolve_canonical_then_legacy(monkeypatch):
    monkeypatch.setenv("CHAK_JEV_THRESHOLD", "0.7")
    monkeypatch.setenv("PKM_JEV_THRESHOLD", "0.1")
    monkeypatch.setenv("PKM_JEV_TOP_K", "9")
    settings = rerank.settings_from_env()
    assert settings.threshold == 0.7
    assert settings.top_k == 9
    assert settings.order == "bm25"
    assert settings.privacy == "private-lead"
    assert settings.home == ""


def test_settings_ignore_invalid_values(monkeypatch):
    monkeypatch.setenv("CHAK_JEV_TOP_K", "many")
    monkeypatch.setenv("CHAK_JEV_ORDER", "ranked")
    monkeypatch.setenv("CHAK_JEV_PRIVACY", "leak-everything")
    settings = rerank.settings_from_env()
    assert settings.top_k == 4
    assert settings.order == "bm25"
    assert settings.privacy == "private-lead"


def test_passage_public_and_private(vault):
    settings = rerank.Settings(home=str(FAKE), passage_chars=60, private_chars=20)
    public = rerank.passage(vault, "notes/public.md", settings)
    private = rerank.passage(vault, "private/secret.md", settings, private_prefixes=PRIVATE)
    assert "public" in public and "title:" not in public and "---" not in public
    assert 0 < len(public) <= 60
    assert "private" in private
    assert 0 < len(private) <= 20


def test_passage_private_prefix_is_configurable(vault):
    settings = rerank.Settings(home=str(FAKE), passage_chars=60, private_chars=20)
    text = rerank.passage(vault, "private/secret.md", settings, private_prefixes=("work/",))
    assert len(text) > 20


def test_public_only_withholds_private(vault):
    settings = rerank.Settings(home=str(FAKE), privacy="public-only")
    assert rerank.passage(vault, "private/secret.md", settings, private_prefixes=PRIVATE) == ""
    assert rerank.passage(vault, "notes/public.md", settings)


def test_everything_sends_the_full_passage(vault):
    settings = rerank.Settings(home=str(FAKE), privacy="everything",
                               passage_chars=60, private_chars=20)
    assert len(rerank.passage(vault, "private/secret.md", settings,
                              private_prefixes=PRIVATE)) > 20


def test_passage_missing_file_is_empty(vault):
    settings = rerank.Settings(home=str(FAKE))
    assert rerank.passage(vault, "notes/gone.md", settings) == ""
    assert rerank.passage(vault, "../outside.md", settings) == ""


def test_rerank_is_unavailable_without_jevkit(vault, tmp_path):
    settings = rerank.Settings(home=str(tmp_path / "nowhere"))
    outcome = rerank.jev_rerank("chunking", matches("notes/public.md"), vault, settings)
    assert outcome["status"] == "unavailable"
    assert outcome["error"]
    assert outcome["withheld"] == []


def test_rerank_never_raises_when_client_raises(vault, fake_jev, monkeypatch):
    monkeypatch.setenv("FAKE_JEV_RAISE", "1")
    settings = rerank.Settings(home=str(FAKE))
    outcome = rerank.jev_rerank("chunking", matches("notes/public.md"), vault, settings)
    assert outcome["status"] == "unavailable"
    assert "timed out" in outcome["error"]


def test_rerank_scores_and_orders_with_the_fake(vault, fake_jev):
    settings = rerank.Settings(home=str(FAKE), threshold=0.5)
    outcome = rerank.jev_rerank("chunking", matches("notes/public.md", "private/secret.md"),
                                vault, settings)
    assert outcome["status"] == "ok"
    assert outcome["order"] == ["notes/public.md", "private/secret.md"]
    assert outcome["selected"] == ["notes/public.md", "private/secret.md"]
    assert outcome["scores"]["notes/public.md"] == {"relevance": 0.95, "injection": 0.0}
    assert outcome["latency_ms"] == 1
    assert outcome["withheld"] == []
    assert set(outcome) >= {"status", "screening", "selected", "order", "scores",
                            "answerable", "unjudged", "dropped_injection", "withheld",
                            "latency_ms", "usage"}


def test_private_note_leaves_as_its_lead(vault, fake_jev):
    from jevkit import rerank as fake

    settings = rerank.Settings(home=str(FAKE), passage_chars=200, private_chars=20)
    rerank.jev_rerank("chunking", matches("notes/public.md", "private/secret.md"), vault,
                      settings, private_prefixes=PRIVATE)
    sent = fake.CALLS[-1]["texts"]
    assert 0 < len(sent["private/secret.md"]) <= 20
    assert len(sent["notes/public.md"]) > 20


def test_public_only_withholding_is_reported(vault, fake_jev):
    settings = rerank.Settings(home=str(FAKE), privacy="public-only")
    outcome = rerank.jev_rerank("chunking", matches("notes/public.md", "private/secret.md"),
                                vault, settings, private_prefixes=PRIVATE)
    assert outcome["status"] == "ok"
    assert outcome["withheld"] == ["private/secret.md"]


def test_no_sendable_passage_is_skipped(vault, fake_jev):
    settings = rerank.Settings(home=str(FAKE), privacy="public-only")
    outcome = rerank.jev_rerank("chunking", matches("private/secret.md"), vault, settings,
                                private_prefixes=PRIVATE)
    assert outcome["status"] == "skipped"
    assert outcome["withheld"] == ["private/secret.md"]


def test_apply_rerank_keeps_lexical_order_and_both_pins():
    payload = payload_of("a.md", "b.md", "c.md")
    scores = {"a.md": {"relevance": 0.4, "injection": 0.0},
              "b.md": {"relevance": 0.9, "injection": 0.0},
              "c.md": {"relevance": 0.6, "injection": 0.0}}
    result = result_of(["b.md", "c.md", "a.md"], ["b.md"], scores, answerable=0.8)
    payload, code = rerank.apply_rerank(payload, 0, result)
    assert code == 0
    assert [match["note"] for match in payload["matches"]] == ["a.md", "b.md", "c.md"]
    by_note = {match["note"]: match for match in payload["matches"]}
    assert by_note["a.md"]["pinned"] is True and by_note["b.md"]["pinned"] is True
    assert by_note["b.md"]["kept"] is True and by_note["c.md"]["kept"] is False
    assert by_note["c.md"]["jev"]["relevance"] == 0.6
    assert payload["jev"]["order"] == "bm25"
    assert payload["jev"]["pinned"] == ["a.md", "b.md"]
    assert payload["jev"]["gate"] == "open"
    assert payload["verdict"] == "covered"


def test_gate_closes_on_low_answerable_with_no_selection():
    payload = payload_of("a.md", "b.md")
    scores = {"a.md": {"relevance": 0.2, "injection": 0.0},
              "b.md": {"relevance": 0.1, "injection": 0.0}}
    result = result_of(["a.md", "b.md"], [], scores, answerable=0.2)
    payload, code = rerank.apply_rerank(payload, 2, result)
    assert code == 3
    assert payload["verdict"] == "no coverage"
    assert payload["coverage"] == 0.2
    assert payload["jev"]["gate"] == "closed"
    assert payload["jev"]["pinned"] == ["a.md"]


def test_gate_stays_open_on_high_answerable():
    payload = payload_of("a.md", "b.md")
    payload["verdict"] = "partial"
    scores = {"a.md": {"relevance": 0.2, "injection": 0.0}}
    result = result_of(["a.md", "b.md"], [], scores, answerable=0.6)
    payload, code = rerank.apply_rerank(payload, 2, result)
    assert code == 2
    assert payload["verdict"] == "partial"
    assert payload["jev"]["gate"] == "open"


def test_gate_stays_open_without_local_screening():
    payload = payload_of("a.md")
    result = result_of(["a.md"], [], {"a.md": {"relevance": 0.0}}, answerable=0.1,
                       screening=None)
    payload, code = rerank.apply_rerank(payload, 0, result)
    assert code == 0
    assert payload["jev"]["gate"] == "open"


def test_order_jev_reorders_between_the_pins():
    payload = payload_of("a.md", "b.md", "c.md")
    scores = {"a.md": {"relevance": 0.3, "injection": 0.0},
              "b.md": {"relevance": 0.9, "injection": 0.0},
              "c.md": {"relevance": 0.6, "injection": 0.0}}
    result = result_of(["b.md", "c.md", "a.md"], ["b.md", "c.md"], scores, answerable=0.8)
    payload, code = rerank.apply_rerank(payload, 0, result, order="jev")
    assert code == 0
    assert [match["note"] for match in payload["matches"]] == ["b.md", "c.md", "a.md"]
    assert payload["jev"]["order"] == "jev"


def test_apply_rerank_survives_an_empty_payload():
    payload, code = rerank.apply_rerank(payload_of(), 0, result_of([], [], {}))
    assert payload["matches"] == []
    assert code == 0
