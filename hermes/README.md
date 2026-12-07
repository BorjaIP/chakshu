# The Hermes plugin

One tool, `chakshu_ask`, over the same algorithm as the CLI. No duplicate logic: `__init__.py`
is the Hermes skin and `recall.py` is the whole brain.

## Install

```bash
hermes plugins install BorjaIP/chakshu#hermes
```

Then point it at your vault, once. Any of these works, first match wins:

```bash
export CHAKSHU_ROOT=~/notes                      # environment
echo "vault: ~/notes" >> ~/.config/chakshu/config.md   # config file
```

or pass `root` on each call.

## What the agent gets

| Tool | What it does |
|---|---|
| `chakshu_ask` | `question`, optional `root`, optional `limit`. Returns the notes with path and line, a quotable snippet, and `coverage: yes` or `none`. |

It is read-only by construction: the module imports `pathlib`, `os` and `recall`, and nothing
in that chain can write. It asks for no capabilities, opens no socket and starts no process.

## Why no hook

The other way to wire this is a `pre_llm_call` hook that injects evidence on every turn. It is
tempting and it is wrong as a default: it spends tokens on questions that have nothing to do
with the vault, and a block that appears every turn becomes noise the model learns to skip.

A tool is asked for. Start there. If the agent forgets to ask, the fix is a line in its
instructions, not a hook that pays on every turn.

## What it will not do

- Write to the vault, or to anything else.
- Index, embed, cache or watch. Every call reads the files as they are.
- Reach the network. Not even for updates.

## Status

0.1.0, and deliberately not submitted to the Hermes plugin catalogue yet. It is being
iterated against a real 972-note vault first.
