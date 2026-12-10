# The skill, on its own

Chak-shu is one file of Python and one page of instructions. If you do not want the Hermes
plugin, take the instructions and the script and stop there — nothing else is required, and
Medha is not required either.

## What you get

| File | What it is |
|---|---|
| `SKILL.md` (repo root) | the page your agent reads: when to run Chak-shu, how, and what to say when the vault has nothing |
| `hermes/recall.py` | the whole tool: one file, no dependencies, Python 3.10+ |

## Install

**Claude Code** — copy the page and the script into your skills folder:

```bash
git clone https://github.com/BorjaIP/chakshu /tmp/chakshu
mkdir -p ~/.claude/skills/chak
cp /tmp/chakshu/SKILL.md ~/.claude/skills/chak/
cp -r /tmp/chakshu/hermes ~/.claude/skills/chak/
```

Change the script path inside `SKILL.md` to the folder you copied it to.

**Codex** — same page in `~/.codex/skills/chak/SKILL.md`, same script beside it.

**Hermes** — either the folder, or the plugin which registers the same algorithm as a tool:

```bash
hermes plugins install BorjaIP/chakshu#hermes
```

**Anything else** that reads a `SKILL.md`: drop the file where that tool looks, keep
`hermes/recall.py` next to it, set `$CHAKSHU_ROOT` to your vault, and the command in the page
runs as written.

## Why a skill and not an app

The model already knows how to ask a question. What it does not know is whether your notes
answer it. The skill adds exactly that: one command, one verdict, one rule — *when it says
none, say none.*

## Tuning

- `--limit` — more notes, more context. Six is the default on purpose.
- `--skip` — a folder name to ignore, repeatable (the usual suspects are skipped already).
- `--min-coverage` — how much of the question one note must hold before it counts as an answer.
  Default `0.6`. Raise it if the answers are too loose, lower it if it says none too often.
