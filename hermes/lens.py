"""The lens: what this answer could see, and what it could not.

A verdict is only as wide as the folders it looked at. A `partial` produced by a lens that
never read the folder holding the answer is honest about the index and dishonest about the
vault, so the payload carries the report: what was searched, what a rule kept out and why,
what was configured but absent, and what sits outside every root.
"""

from __future__ import annotations

import os
from pathlib import Path

from rules import reason


def lens_report(root, config: Config, roots=None) -> dict:
    """Which folders this lookup walks, which paths a rule keeps out, and which configured
    roots the vault does not have. `missing` separates "nothing answered" from "nothing
    looked": a root that was never searched cannot make a verdict honest on its own.
    `searched` is posix relative to `root`, `['.']` for the whole vault, `excluded` names a
    folder once rather than the notes under it, and `outside` lists the folders that exist but
    sit outside every root — the difference between "the vault does not know" and "I did not
    look there".
    """
    try:
        root = Path(root)
        asked = (roots,) if isinstance(roots, str) else (config.page_roots if roots is None else roots)
        places = tuple(asked) + config.private_prefixes
        bases = sorted({Path(place).as_posix().strip("/") for place in places if place.strip("/")}) or ["."]
        searched = [base for base in bases if (root / base).is_dir()]
        excluded = {}
        for base in searched:
            whole = reason(base, config, True, True)
            if whole:
                excluded[base] = whole
                continue
            for parent, dirs, files in os.walk(root / base):
                rel = Path(parent).relative_to(root).as_posix()
                prefix = "" if rel == "." else rel + "/"
                names = list(dirs) + [name for name in files if name.endswith(".md")]
                for name in names:
                    verdict = reason(prefix + name, config, True, name in dirs)
                    if not verdict:
                        continue
                    excluded.setdefault(prefix + name, verdict)
                    if name in dirs:
                        dirs.remove(name)
        known = set(searched) | set(excluded) | {"index.md"}
        outside = sorted(name for name in (item.name for item in root.iterdir())
                         if name not in known and not name.startswith(".")
                         and name != config.index_dir.rstrip("/")
                         and (root / name).is_dir()) if root.is_dir() else []
        return {"searched": searched, "outside": outside,
                "missing": sorted(set(bases) - set(searched) - {"."}),
                "excluded": [{"path": path, "reason": excluded[path]} for path in sorted(excluded)]}
    except (OSError, TypeError, ValueError):
        return {"searched": [], "outside": [], "excluded": [], "missing": []}


