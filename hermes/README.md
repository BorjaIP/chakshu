# The Hermes plugin

One tool, `chak_ask`, over the same algorithm as the CLI. No duplicate logic: `__init__.py` is
the Hermes skin and `recall.py` is the whole brain.

## Install

```bash
hermes plugins install BorjaIP/chakshu#hermes
```

Then point it at your vault, once. Any of these works, first match wins:

```bash
hermes plugins config chakshu          # vault, auto_hook, min_coverage
export CHAKSHU_ROOT=~/notes            # environment
echo "vault: ~/notes" >> ~/.config/chakshu/config.md
```

or pass `root` on each call.

## What the agent gets

| Tool | What it does |
|---|---|
| `chak_ask` | `question`, optional `root`, optional `limit`. Returns the notes with path and line, a quotable snippet, and a verdict: `covered`, `partial` or `none`. |

It is read-only by construction: the module imports `pathlib`, `os` and `recall`, and nothing
in that chain can write. It asks for no capabilities, opens no socket and starts no process.

## The hook, off by default

A `pre_llm_call` hook exists and is registered, but `auto_hook` is `false`: it spends tokens on
questions that have nothing to do with the vault, and a block that appears every turn becomes
noise the model learns to skip.

There is a real argument the other way — the maintainers of `obsidian-wiki` documented a case
where the model ignored the CLI, grepped by hand and got it wrong. So the hook is there for
people who want it, time-boxed, capped at 1,500 characters, framed as evidence and not
instructions, and failing open on every path. Turn it on when the tool gets skipped:

```bash
hermes plugins config chakshu     # auto_hook: true
```

## What it will not do

- Write to the vault, or to anything else.
- Index, embed, cache or watch. Every call reads the files as they are.
- Reach the network. Not even for updates.

## Status

0.2.0, and deliberately not submitted to the Hermes plugin catalogue yet. It is being iterated
against a real 972-note vault first.
