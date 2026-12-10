"""The answer as data: coverage, verdict, the notes that justify it, and what it cost.

Coverage is not a relevance score with a nicer name. It is the question "does one note hold
enough of this question to be cited as the answer", computed from title, alias and registry
evidence, so a body mention alone can never produce `covered`. The verdict, not the prompt,
decides whether the agent may answer at all.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import cache as cache_mod
import rank
import registry as registry_mod
import rerank as rerank_mod
import vault as vault_mod
from text import terms as question_terms

SNIPPET_CHARS = 240
COVERED_AT = 0.6
PARTIAL_AT = 0.3
FULL_EVIDENCE = 6.0
EXIT = {"covered": 0, "partial": 2, "no coverage": 3}


def estimate_tokens(text):
    """Rough but stable: four characters per token, the usual English and Spanish ratio."""
    return max(0, round(len(text or "") / 4))


def registry_hash(root, config):
    """Content hash of the concept registry: routing depends on it, so caching does too."""
    try:
        return hashlib.sha256((Path(root) / config.registry).read_bytes()).hexdigest()
    except OSError:
        return ""


def json_matches(routed, legacy_scores, snippets):
    legacy = {row[1]: row[0] for row in legacy_scores}
    snippets = snippets or {}
    return [{
        "note": rel,
        "score": round(legacy.get(rel, 0.0), 2),
        "rrf": round(fused, 6),
        "terms": matched,
        "snippet": (snippets.get(rel) or "")[:SNIPPET_CHARS],
        "tokens": estimate_tokens(snippets.get(rel)),
    } for fused, rel, matched, _via_registry in routed]


def verdict_for(coverage, covered_at=COVERED_AT, partial_at=PARTIAL_AT):
    if coverage >= covered_at:
        return "covered"
    return "partial" if coverage >= partial_at else "no coverage"


def solve(root, config, query, roots=None, rerank_passages=False, min_coverage=COVERED_AT,
          limit=5):
    """The whole answer as data: verdict, concepts, matches with bounded leads and cost."""
    config = config or vault_mod.load_config(root)
    root = Path(root) if root else config.root
    terms = question_terms(query)
    if not terms:
        return {"query": query, "coverage": 0.0, "verdict": "no coverage", "concepts": [],
                "matches": [], "index": {"fresh": False},
                "cost": {"matched_sections": 0, "estimated_tokens": 0}}, 3

    concepts = registry_mod.load_registry(root, config)
    pages = vault_mod.iter_pages(root, config, roots=roots) + vault_mod.iter_private(root, config)
    hits, boost = registry_mod.expand(query, concepts, pages)
    scored, legacy_scores, snippets, fresh = rank.route(query, pages, concepts, terms, boost,
                                                        config, roots=roots, concept_hits=hits)
    matches = json_matches(scored[:limit], legacy_scores, snippets)
    best = max((row[0] for row in legacy_scores), default=0.0)
    coverage = min(1.0, best / FULL_EVIDENCE)
    verdict = verdict_for(coverage, covered_at=min_coverage)
    payload = {
        "query": query,
        "coverage": round(coverage, 2),
        "verdict": verdict,
        "concepts": hits,
        "matches": matches,
        "index": {"fresh": fresh},
        "cost": {"matched_sections": len(scored),
                 "estimated_tokens": sum(match["tokens"] for match in matches)},
    }
    code = EXIT[verdict]
    if rerank_passages:
        payload, code = rerank_mod.apply_rerank(payload, code, rerank_mod.jev_rerank(
            query, matches, root, rerank_mod.settings_from_env(),
            private_prefixes=config.private_prefixes))
    return payload, code


def cache_dir(root, config):
    return Path(root) / config.index_dir / "cache"


def cached_solve(root, config, query, roots=None, rerank_passages=False,
                 min_coverage=COVERED_AT, limit=5, use_cache=True):
    """Serve from the content-addressed cache when every note it cited is unchanged."""
    config = config or vault_mod.load_config(root)
    root = Path(root) if root else config.root
    directory = cache_dir(root, config)
    scope = {"registry": registry_hash(root, config)}
    entry = None
    if use_cache and not rerank_passages and roots is None:
        entry = cache_mod.read_entry(query, scope, directory=directory)
    if entry and cache_mod.entry_is_current(entry, root):
        payload = entry.get("answer") or {}
        payload["cached"] = True
        return payload, EXIT.get(str(payload.get("verdict") or "no coverage"), 3)
    payload, code = solve(root, config, query, roots=roots, rerank_passages=rerank_passages,
                          min_coverage=min_coverage, limit=limit)
    if use_cache and not rerank_passages and roots is None:
        cited = {match["note"]: cache_mod.content_hash(root / match["note"])
                 for match in payload["matches"]}
        try:
            cache_mod.write_cached(query, scope, payload, directory=directory, cited=cited)
        except OSError:
            pass
    return payload, code


def as_json(payload):
    return json.dumps(payload, ensure_ascii=False, indent=1)
