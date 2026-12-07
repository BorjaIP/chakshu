"""Chakshu for Hermes: the vault as a place the agent can look at, with a verdict.

One tool. It reads Markdown, ranks the notes against a question and answers with the paths
to cite and one word the model cannot fake: whether the store answers at all. Read-only by
construction — the module imports nothing that can write.

Config, first match wins:

1. the `root` argument of the call,
2. `$CHAKSHU_ROOT`,
3. `vault: <path>` in `~/.config/chakshu/config.md`.
"""

from __future__ import annotations

import os
from pathlib import Path

from . import recall

TOOLSET = "chakshu"
CONFIG = Path.home() / ".config" / "chakshu" / "config.md"

_ROOT = {
    "type": "string",
    "description": ("Folder of Markdown to read, when it is not the one configured. "
                    "Absolute path. Read-only: nothing under it is ever written."),
}

_ASK_SCHEMA = {
    "name": "chakshu_ask",
    "description": (
        "Look in the user's Markdown vault for the notes that answer a question, and report "
        "whether they answer it at all. Returns the notes with path and line to cite, plus "
        "`coverage: yes` or `coverage: none`. When it says none, the vault does not hold the "
        "answer: say so instead of inventing one. Read-only, no index, no network."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": "The question, in words. Full sentences work better than keywords.",
            },
            "root": _ROOT,
            "limit": {
                "type": "integer",
                "description": "How many notes to return (default 6).",
                "minimum": 1,
                "maximum": 20,
            },
        },
        "required": ["question"],
    },
}


def configured_root() -> Path | None:
    """The vault named by the environment or the config file, if there is one."""
    from_env = os.environ.get("CHAKSHU_ROOT")
    if from_env:
        return Path(from_env).expanduser()
    try:
        for line in CONFIG.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("vault:"):
                value = line.split(":", 1)[1].strip().strip("\"'")
                return Path(value).expanduser() if value else None
    except OSError:
        return None
    return None


def handle_ask(args):
    question = (args.get("question") or "").strip()
    if not question:
        return {"error": "chakshu_ask needs a question."}
    root = Path(args["root"]).expanduser() if args.get("root") else configured_root()
    if root is None:
        return {
            "error": ("No vault configured. Set CHAKSHU_ROOT, add `vault: /path/to/notes` to "
                      f"{CONFIG}, or pass root.")
        }
    if not root.is_dir():
        return {"error": f"Not a folder: {root}"}
    limit = int(args.get("limit") or 6)
    result = recall.ask(root, question, limit=limit)
    return {"verdict": result["verdict"], "text": recall.render(result),
            "hits": result["hits"], "coverage": result["coverage"]}


_TOOLS = (("chakshu_ask", _ASK_SCHEMA),)
_HANDLERS = {"chakshu_ask": handle_ask}


def register(ctx) -> None:
    """Register the tool (called once by the Hermes plugin loader)."""
    for name, schema in _TOOLS:
        ctx.register_tool(name=name, toolset=TOOLSET, schema=schema,
                          handler=_HANDLERS[name], description=schema["description"])


__all__ = ["register", "handle_ask", "configured_root"]
