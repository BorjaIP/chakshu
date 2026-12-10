"""Content-addressed answers: a cached answer dies when its cited notes change.

The cache is plain files, never a database with a writer lock, and it is never
invalidated by a timer: a stale answer is worse than a slow one. An entry's name is
the hash of the normalised question plus the content hashes of everything the answer
depends on, so editing a cited note changes the key and the old entry can no longer be
served. Writes are temp-then-rename; a corrupt entry is a miss, never an error.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from pathlib import Path

from text import norm

CACHE_VERSION = 1
CACHE_DIR_PARTS = (".chak-index", "cache")


def normalise(question: str) -> str:
    """Fold case and accents and collapse whitespace: one question, one key."""
    return " ".join(norm(question).split())


def answer_key(question: str, inputs: dict[str, str]) -> str:
    """Deterministic key over the question and the content hashes it depends on."""
    payload = json.dumps(
        {"v": CACHE_VERSION, "q": normalise(question), "inputs": inputs},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def cache_dir(root=None) -> Path:
    """The default cache folder under a vault root: `<root>/.chak-index/cache`."""
    return Path(root if root is not None else ".").joinpath(*CACHE_DIR_PARTS)


def entry_path(question: str, inputs: dict[str, str], directory=None) -> Path:
    """Where the entry for this question and these inputs lives."""
    return Path(directory if directory is not None else cache_dir()) / (answer_key(question, inputs) + ".json")


def read_entry(question: str, inputs: dict[str, str], directory=None):
    """The whole entry, so the caller can re-verify the notes it was built from."""
    try:
        data = json.loads(entry_path(question, inputs, directory).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("inputs") != inputs:
        return None
    return data


def read_cached(question: str, inputs: dict[str, str], directory=None):
    """The stored answer, or None when absent, unreadable or built from other inputs."""
    data = read_entry(question, inputs, directory)
    return None if data is None else data.get("answer")


def write_cached(question: str, inputs: dict[str, str], answer, directory=None,
                 cited=None) -> Path:
    """Publish an entry atomically and return its path."""
    folder = Path(directory if directory is not None else cache_dir())
    folder.mkdir(parents=True, exist_ok=True)
    target = entry_path(question, inputs, folder)
    staging = folder / (".tmp-" + uuid.uuid4().hex)
    staging.write_text(
        json.dumps({"question": question, "inputs": inputs, "answer": answer,
                    "cited": cited or {}}, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    os.replace(staging, target)
    return target


def content_hash(path) -> str:
    """sha256 of a file's bytes; the empty string marks a note that is not there."""
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return ""


def cited_hashes(rels, root=None) -> dict[str, str]:
    """Content hashes for the cited notes, relative to the vault root."""
    base = Path(root if root is not None else ".")
    return {rel: content_hash(base / rel) for rel in rels}


def entry_is_current(entry, root=None) -> bool:
    """True only when every note the answer cited still has the same content."""
    cited = (entry or {}).get("cited") or {}
    if not cited:
        return True
    return cited_hashes(cited, root) == cited
