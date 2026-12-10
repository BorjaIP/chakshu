"""A BM25 index over the vault's Markdown sections, built on demand.

Each build writes an immutable generation under `<root>/.chak-index/generations` and
then atomically replaces the manifest that readers use, so a query in flight keeps
reading the tree it started with. Superseded trees are pruned, because nobody else
will prune them.

Sections are heading-sized: a note is split at its Markdown headings, the preamble
becomes a section titled after the note, and a note without headings is one section.
Title, aliases and tags travel with the first section so a note is findable by name.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import time
import uuid
from pathlib import Path

from text import STOPWORDS, tokenize

VERSION = 2
KEEP_GENERATIONS = 3
DEFAULT_INDEX_DIR = ".chak-index"
STALE_STAGING_SECONDS = 3600
FRONTMATTER = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", re.S)
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.M)
FIELD = re.compile(r"^(title|aliases|tags)\s*:\s*(.*)$", re.I)
LIST_ITEM = re.compile(r"^\s+-\s*(.*?)\s*$")


def _index_path(index_dir: Path | None) -> Path:
    """Accept an index directory or a vault root that holds the default one."""
    path = Path(index_dir) if index_dir is not None else Path(".")
    if not (path / "manifest.json").is_file():
        nested = path / DEFAULT_INDEX_DIR
        if (nested / "manifest.json").is_file():
            return nested
    return path


def _skipped(rel: str, meta, meta_prefix) -> bool:
    """Generated notes, their folders, and hidden folders never enter the index."""
    if rel in set(meta):
        return True
    if any(rel.startswith(prefix) for prefix in meta_prefix):
        return True
    return any(part.startswith(".") for part in rel.split("/"))


def _frontmatter_values(frontmatter: str) -> str:
    """Title, aliases and tags from a YAML block, without a YAML dependency."""
    values = []
    in_list = False
    for line in frontmatter.splitlines():
        field = FIELD.match(line)
        if field:
            raw = field.group(2).strip().strip("\"'")
            if raw:
                values.append(raw.strip("[]"))
            in_list = field.group(1).lower() in {"aliases", "tags"}
        elif in_list:
            item = LIST_ITEM.match(line)
            if item:
                values.append(item.group(1).strip("\"'#"))
            elif line.strip() and not line.startswith(" "):
                in_list = False
    return " ".join(values)


def _page_metadata(page, title: str) -> str:
    """Everything a page knows about its own name, as searchable text."""
    values = [title]
    for name in ("aliases", "tags"):
        value = getattr(page, name, ()) or ()
        if isinstance(value, str):
            value = value.split(",")
        values.extend(str(item).strip() for item in value if str(item).strip())
    return " ".join(values)


def _sections(body: str, fallback_title: str, metadata: str = ""):
    """Yield (heading, content) per heading-sized section of a note body."""
    match = FRONTMATTER.match(body)
    if match:
        extra = _frontmatter_values(match.group(1))
        body = match.group(2)
        metadata = " ".join(part for part in (metadata, extra) if part)
    headings = list(HEADING.finditer(body))
    if not headings:
        content = (metadata + "\n" + body).strip()
        if content:
            yield fallback_title, content
        return
    preamble = body[: headings[0].start()].strip()
    metadata_added = False
    if preamble:
        yield fallback_title, (metadata + "\n" + preamble).strip()
        metadata_added = True
    for number, heading in enumerate(headings):
        end = headings[number + 1].start() if number + 1 < len(headings) else len(body)
        content = body[heading.start():end].strip()
        if not metadata_added:
            content = (metadata + "\n" + content).strip()
            metadata_added = True
        if content:
            yield heading.group(1).strip(), content


def _snippet(content: str, metadata: str) -> str:
    """One readable line of the section, without the title/alias prefix."""
    prose = content
    if metadata and prose.startswith(metadata):
        prose = prose[len(metadata):].strip() or content
    prose = re.sub(r"\s+", " ", prose).strip()
    if len(prose) > 240:
        prose = prose[:240].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"
    return prose


def _write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    temporary.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(temporary, path)


def _read_json(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def build_index(root: Path, pages, index_dir: Path | None = None, meta=(), meta_prefix=()) -> dict:
    """Build one immutable generation from the pages and publish its manifest."""
    root = Path(root).resolve()
    index_dir = Path(index_dir).resolve() if index_dir else root / DEFAULT_INDEX_DIR
    generation = uuid.uuid4().hex
    staging = index_dir / (".staging-" + generation)
    published = index_dir / "generations" / generation
    docs, postings, sources = {}, {}, {}

    for page in pages:
        rel = str(page.rel)
        if _skipped(rel, meta, meta_prefix):
            continue
        sources[rel] = str(getattr(page, "source_hash", "") or "")
        title = str(getattr(page, "title", "") or getattr(page, "name", "") or Path(rel).stem)
        metadata = _page_metadata(page, title)
        body = str(getattr(page, "body", "") or "")
        for section_no, (heading, content) in enumerate(_sections(body, title, metadata)):
            words = tokenize(content)
            if not words:
                continue
            identity = "%s\0%d\0%s" % (rel, section_no, heading)
            docid = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]
            frequencies = {}
            for term in words:
                frequencies[term] = frequencies.get(term, 0) + 1
            docs[docid] = {
                "path": rel,
                "heading": heading,
                "length": len(words),
                "snippet": _snippet(content, metadata),
            }
            for term, frequency in frequencies.items():
                postings.setdefault(term[:2], {}).setdefault(term, []).append([docid, frequency])

    staging.mkdir(parents=True, exist_ok=True)
    _write_json(staging / "docs.json", docs)
    shards = []
    for shard in sorted(postings):
        shards.append(shard)
        _write_json(staging / "terms" / (shard + ".json"), postings[shard])
    published.parent.mkdir(parents=True, exist_ok=True)
    os.replace(staging, published)
    manifest = {
        "version": VERSION,
        "generation": generation,
        "built_ns": time.time_ns(),
        "documents": len(docs),
        "sections": len(docs),
        "average_length": (sum(doc["length"] for doc in docs.values()) / len(docs)) if docs else 0.0,
        "shards": shards,
        "sources": sources,
        "root": str(root),
    }
    _write_json(index_dir / "manifest.json", manifest)
    _prune_generations(index_dir, generation)
    return manifest


def _prune_generations(index_dir: Path, current: str) -> None:
    """Delete superseded generations, abandoned staging trees and nothing published."""
    root = Path(index_dir)
    for stale in root.glob(".staging-*"):
        try:
            if time.time() - stale.stat().st_mtime > STALE_STAGING_SECONDS:
                shutil.rmtree(stale, ignore_errors=True)
        except OSError:
            continue
    generations = root / "generations"
    if not generations.is_dir():
        return
    found = []
    for path in generations.iterdir():
        if not path.is_dir() or path.name.startswith("."):
            continue
        try:
            found.append((path.stat().st_mtime_ns, path))
        except OSError:
            continue
    found.sort(reverse=True)
    keep = {current} | {path.name for _mtime, path in found[: KEEP_GENERATIONS - 1]}
    for _mtime, path in found:
        if path.name not in keep:
            shutil.rmtree(path, ignore_errors=True)


def index_is_fresh(index_dir, source_hashes: dict[str, str]) -> bool:
    """True only when the published manifest covers exactly these source contents.

    The proof is content equality over every source. It is the honest one; a cheaper
    proof (mtime and size, a build stamp) belongs in a helper that still ends here.
    """
    manifest = _read_json(_index_path(index_dir) / "manifest.json")
    if not isinstance(manifest, dict):
        return False
    return manifest.get("version") == VERSION and manifest.get("sources") == dict(source_hashes)


def search_index(query: str, index_dir: Path | None = None, limit: int = 1000,
                 k1: float = 1.5, b: float = 0.75) -> list[dict]:
    """Rank sections against the query with BM25, best first; never raise."""
    directory = _index_path(index_dir)
    manifest = _read_json(directory / "manifest.json")
    if not isinstance(manifest, dict) or manifest.get("version") != VERSION:
        return []
    terms = sorted({term for term in tokenize(query) if term not in STOPWORDS})
    if not terms or limit <= 0:
        return []
    generation = directory / "generations" / str(manifest.get("generation", ""))
    docs = _read_json(generation / "docs.json")
    if not isinstance(docs, dict) or not docs:
        return []
    average_length = float(manifest.get("average_length") or 1.0) or 1.0
    shards, scores = {}, {}
    try:
        for term in terms:
            shard = term[:2]
            if shard not in shards:
                rows = _read_json(generation / "terms" / (shard + ".json"))
                shards[shard] = rows if isinstance(rows, dict) else {}
            postings = shards[shard].get(term, [])
            frequency_total = len(postings)
            if not frequency_total:
                continue
            inverse = math.log(1.0 + (len(docs) - frequency_total + 0.5) / (frequency_total + 0.5))
            for docid, frequency in postings:
                document = docs.get(docid)
                if document is None:
                    continue
                length = document["length"]
                denominator = frequency + k1 * (1.0 - b + b * length / average_length)
                scores[docid] = scores.get(docid, 0.0) + inverse * frequency * (k1 + 1.0) / denominator
    except (OSError, ValueError, TypeError, KeyError):
        return []
    ranked = sorted(scores.items(), key=lambda item: (-item[1], docs[item[0]]["path"],
                                                      docs[item[0]]["heading"]))
    results = []
    for docid, score in ranked[:limit]:
        hit = dict(docs[docid])
        hit["score"] = score
        results.append(hit)
    return results
