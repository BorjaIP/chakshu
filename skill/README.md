# The skill, on its own

Chak-shu is a folder of Python and one page of instructions. If you do not want the Hermes
plugin, take the instructions and the code and stop there — nothing else is required, and
Medha is not required either.

## What you get

| File | What it is |
|---|---|
| `SKILL.md` (repo root) | the page your agent reads: when to run Chak-shu, how, and what to say when the vault has nothing |
| `hermes/` | the engine: `cli.py` is the entry point, `answer.py` the verdict, `rank.py` the ranking |

No dependencies, no network, Python 3.10+ and the standard library.

## Install

**Claude Code** — copy the page and the code into your skills folder:

```bash
git clone https://github.com/BorjaIP/chakshu /tmp/chakshu
mkdir -p ~/.claude/skills/chak
cp /tmp/chakshu/SKILL.md ~/.claude/skills/chak/
cp -r /tmp/chakshu/hermes ~/.claude/skills/chak/
```

Change the script path inside `SKILL.md` to the folder you copied it to.

**Codex** — same page in `~/.codex/skills/chak/SKILL.md`, same code beside it.

**Hermes** — either the folder, or the plugin which registers the same engine as a tool:

```bash
hermes plugins install BorjaIP/chakshu#hermes
```

**Anything else** that reads a `SKILL.md`: drop the file where that tool looks, keep `hermes/`
beside it, set `$CHAKSHU_ROOT` to your vault, and the command in the page runs as written.

## First run, once per vault

```bash
chak init --root ~/notes      # or: export CHAKSHU_ROOT=~/notes
chak registry build           # optional, closes the synonym gap
chak index build              # optional, faster after the first run
```

`chak ask` works with none of them. The registry is the one worth running: it turns your
notes' titles and aliases into a table that says which note owns which word, so a question
saying "booking" can find a note titled "Reservas". A human certifies rows by editing the
file; nothing is invented.

## Why a skill and not an app

The model already knows how to ask a question. What it does not know is whether your notes
answer it. The skill adds exactly that: one command, one verdict, one rule — *when it says no
coverage, say so.*

## Tuning

- `--limit` — more notes, more context. Five is the default on purpose.
- `--min-coverage` — the score one note must reach before the verdict is `covered`. Default
  `0.6`, which is 3.6 out of the 6.0 of a full-evidence note. Raise it if the answers are too
  loose, lower it if it says no coverage too often.
- `--rerank` — let Jev filter the shortlist. Needs its key, sends only leads, and fails open.
- `~/.config/chakshu/config.md` — `vault:`, `registry:`, `meta:`, `private:`, `index:`, `skip:`
  and `roots:`, one per line. `chak init` writes the first six.
