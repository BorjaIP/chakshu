"""One place where the question "is this path in or out" is answered.

The walk and the lens report have to agree: a report that says a folder was excluded while the
walk read it is worse than no report. Both call `reason()`, and the reasons are a fixed
vocabulary so a reader can act on them.
"""

from __future__ import annotations

from pathlib import Path

REASONS = ("index", "hidden", "skip_dir", "private", "meta", "meta_prefix", "duplicate")


def is_sync_conflict(path) -> bool:
    """A Syncthing duplicate of a note that already exists: one note written twice."""
    return "sync-conflict" in Path(path).name.lower()


def reason(rel: str, config, private: bool, folder: bool = False) -> str:
    """The rule that keeps this note or folder out of the walk, or '' when it is read."""
    if rel in ("", "."):
        return ""
    parts = rel.split("/")
    index_dir = config.index_dir.rstrip("/")
    if index_dir and (rel == index_dir or rel.startswith(index_dir + "/")):
        return "index"
    if parts[-1].startswith(".") or any(part.startswith(".") for part in parts[:-1]):
        return "hidden"
    if any(part in config.skip_dirs for part in (parts if folder else parts[:-1])):
        return "skip_dir"
    private_dirs = tuple(prefix.rstrip("/") + "/" for prefix in config.private_prefixes)
    if private and (rel + "/").startswith(private_dirs):
        return "private"
    if rel in config.meta:
        return "meta"
    if not folder and getattr(config, "duplicates", "skip") != "read" and is_sync_conflict(rel):
        return "duplicate"
    meta_dirs = tuple(prefix.rstrip("/") + "/" for prefix in config.meta_prefix)
    return "meta_prefix" if (rel + "/").startswith(meta_dirs) else ""
