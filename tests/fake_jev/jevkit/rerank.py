"""Canned relevance scores, shaped like the real Jev client's answer.

Every knob is an environment variable so a test can pose one situation per run:
FAKE_JEV_STATUS, FAKE_JEV_SCREENING, FAKE_JEV_ANSWERABLE, FAKE_JEV_BASE,
FAKE_JEV_STEP, FAKE_JEV_RAISE.
"""

from __future__ import annotations

import os

CALLS: list[dict] = []


def rerank(query, candidates, top_k=8, relevance_threshold=0.5):
    if os.environ.get("FAKE_JEV_RAISE"):
        raise RuntimeError("jev timed out")
    base = float(os.environ.get("FAKE_JEV_BASE", "0.95"))
    step = float(os.environ.get("FAKE_JEV_STEP", "0.2"))
    floor = float(os.environ.get("FAKE_JEV_FLOOR", "0.1"))
    scores = {}
    texts = {}
    for index, candidate in enumerate(candidates):
        note = str(candidate["id"])
        scores[note] = {"relevance": round(max(floor, base - step * index), 2),
                        "injection": 0.0}
        texts[note] = str(candidate.get("text") or "")
    CALLS.append({"query": query, "ids": [str(c["id"]) for c in candidates],
                  "texts": texts, "top_k": top_k,
                  "relevance_threshold": relevance_threshold})
    selected = [note for note in scores
                if scores[note]["relevance"] >= relevance_threshold][:top_k]
    return {
        "status": os.environ.get("FAKE_JEV_STATUS", "ok"),
        "screening": os.environ.get("FAKE_JEV_SCREENING", "jev+local"),
        "scores": scores,
        "selected_ids": selected,
        "answerable": float(os.environ.get("FAKE_JEV_ANSWERABLE", "0.8")),
        "unjudged_ids": [],
        "dropped_injection_ids": [],
        "latency_ms": 1,
        "usage": {"candidates": len(candidates)},
    }
