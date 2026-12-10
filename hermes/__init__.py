"""Chakshu for Hermes: the vault as a place the agent can look at, with a verdict.

One tool and one optional hook. The tool is asked for; the hook is off by default, because a
block injected on every turn becomes wallpaper the model learns to skip.

Vault resolution, first match wins: the call's `root`, the plugin setting `vault`, the
`vault:` line of `~/.config/chakshu/config.md`, `$CHAKSHU_ROOT`.

Read-only by construction: this module imports nothing that can write.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from . import recall  # noqa: E402

TOOLSET = "chak"
CONFIG = Path.home() / ".config" / "chakshu" / "config.md"

_ASK_SCHEMA = {
    "name": "chak_ask",
    "description": (
        "Look in the user's Markdown vault for the notes that answer a question, and report "
        "whether they answer it at all. Returns the notes with path and line to cite, plus a "
        "verdict: `covered`, `partial` or `none`. When it says none, the vault does not hold "
        "the answer — say so instead of inventing one. Read-only: no index, no network."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": "The question, in words. Full sentences work better than keywords.",
            },
            "root": {
                "type": "string",
                "description": "Folder of Markdown to read, when it is not the configured one.",
            },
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


def _setting(ctx, key, default=None):
    """A plugin setting, when the host exposes one, without assuming it does."""
    getter = getattr(ctx, "get_config", None)
    if callable(getter):
        try:
            value = getter(key, default)
            return default if value in (None, "") else value
        except Exception:
            return default
    return default


def _from_file() -> Path | None:
    try:
        for line in CONFIG.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("vault:"):
                value = line.split(":", 1)[1].strip().strip("\"'")
                return Path(value).expanduser() if value else None
    except OSError:
        return None
    return None


def vault_path(ctx=None, argument: str | None = None) -> Path | None:
    """Where the notes are, in the order the README promises."""
    if argument:
        return Path(argument).expanduser()
    if ctx is not None:
        configured = _setting(ctx, "vault")
        if configured:
            return Path(configured).expanduser()
    from_env = os.environ.get("CHAKSHU_ROOT")
    if from_env:
        return Path(from_env).expanduser()
    return _from_file()


def _ask(ctx, question: str, root: Path | None, limit: int) -> dict:
    if root is None:
        return {"ok": False, "verdict": "unconfigured",
                "error": ("No vault configured. Set `vault` in the plugin settings, "
                          "CHAKSHU_ROOT, or pass root.")}
    if not root.is_dir():
        return {"ok": False, "verdict": "unconfigured", "error": f"Not a folder: {root}"}
    result = recall.ask(root, question, limit=limit)
    return {"ok": True, **result, "text": recall.render(result)}


def make_handlers(ctx):
    """The tool and the hook, closed over the plugin context."""

    def handle_ask(args):
        question = (args.get("question") or "").strip()
        if not question:
            return json.dumps({"ok": False, "error": "chak_ask needs a question."})
        try:
            payload = _ask(ctx, question, vault_path(ctx, args.get("root")),
                           int(args.get("limit") or 6))
        except Exception as exc:  # never raise into the model's tool loop
            payload = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        return json.dumps(payload, ensure_ascii=False)

    def on_pre_llm_call(user_message: str = "", **kwargs):
        # Registered unconditionally so the manifest matches what is registered; silent
        # unless the user turns it on. Fails open on every path.
        if not _setting(ctx, "auto_hook", False):
            return None
        text = (user_message or "").strip()
        if not text or text.startswith("/") or len(text.split()) < 4:
            return None
        root = vault_path(ctx)
        if root is None or not root.is_dir():
            return None
        try:
            return {"context": recall.format_context(recall.ask(root, text, limit=4))}
        except Exception:
            return None

    return handle_ask, on_pre_llm_call


def register(ctx) -> None:
    """Register the tool and the hook (disabled by default)."""
    handle_ask, on_pre_llm_call = make_handlers(ctx)
    ctx.register_tool(name="chak_ask", toolset=TOOLSET, schema=_ASK_SCHEMA,
                      handler=handle_ask, description=_ASK_SCHEMA["description"])
    ctx.register_hook("pre_llm_call", on_pre_llm_call)


__all__ = ["register", "vault_path", "make_handlers"]
