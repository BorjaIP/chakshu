# The Hermes plugin

One tool, `chak_ask`, over the same engine as the CLI. No duplicate logic: `__init__.py` is the
Hermes skin, `recall.py` keeps the shape the tool expects, and the work happens in `answer.py`
and `rank.py`.

## Install

```bash
hermes plugins install BorjaIP/chakshu#hermes
```

Then point it at your vault, once. Any of these works, first match wins:

```bash
chak init --root ~/notes               # writes ~/.config/chakshu/config.md
hermes plugins config chakshu          # vault, auto_hook, min_coverage
export CHAKSHU_ROOT=~/notes            # environment
```

or pass `root` on each call.

## What the agent gets

| Tool | What it does |
|---|---|
| `chak_ask` | `question`, optional `root`, optional `limit`. Returns the notes with path and line, a quotable snippet, and a verdict: `covered`, `partial` or `no coverage`. |

It is read-only with respect to your notes: the module reads them and writes nothing back. The
only files it can create are its own index and cache, under `<vault>/.chak-index`, and only
when you have run `chak index build` or left the cache on.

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

The block it injects is the same one `chak ask --context` prints, so a Hermes turn and a
Claude Code session read the same words.

## What it will not do

- Write to the vault, or to anything else.
- Embed, watch, or start a daemon. The index is a file built on demand.
- Reach the network, unless you ask for `--rerank`: then only the shortlist's leads go to Jev,
  and private notes as their first 300 characters.

## Status

0.3.0, and deliberately not submitted to the Hermes plugin catalogue yet. It is being iterated
against a real vault first.
