---
name: chak
description: Search the user's Markdown vault for the notes that answer a question, and say when nothing does.
---

# Chak-shu

Look in the user's Markdown vault before answering from memory. Chak-shu returns the notes
that answer a question, with the path and line to cite, and a verdict: the store answers this,
or it does not.

## When to use it

- The user asks about their own knowledge: "what did I decide about X", "do I have notes on Y",
  "compare A and B from my notes", "what do I know about <topic>".
- Any task where a fact might already be written down: decisions, configs, past incidents,
  people, projects, papers, measurements.
- Before a web search. The vault is faster, it is theirs and it cites itself.

Do **not** use it to write. It only reads.

## How to run it

```bash
chak ask "<the question>" --root "<vault path>"
```

If `chak` is not on the PATH, the same thing from a checkout:

```bash
python3 <path-to-repo>/hermes/recall.py ask "<the question>" --root "<vault path>"
```

- `<vault path>`: the folder of Markdown. If `$CHAKSHU_ROOT` is set, `--root` can be omitted.
- `--limit N`: how many notes (default 6).
- `--json`: machine-readable, when you need the fields rather than the text.
- Exit codes: `0` covered, `2` partial, `3` none, `1` the folder could not be read.

## How to answer with it

1. Read the notes that come back, not just the snippet. The snippet is a pointer, not the note.
2. Cite the path, and the line when you quote it: `notes/rag-chunking.md:42`.
3. **If the verdict is `none`, say the vault does not answer it.** If it is `partial`, say what
   the notes do cover and that the rest is outside them. Then, only if the user wants it, go
   outside — and mark clearly the answer no longer comes from their notes.
4. Never turn a `none` into a yes by quoting a note that half-matches. That is the failure this
   tool exists to prevent.

## Example

```
> what did I decide about the ledger hook?

$ chak ask "what did I decide about the ledger hook" --root ~/pkm
1. medha/medha/notes/pr-29-ledger-audit.md:9 · PR #29
   > `scripts/medha-hook.sh` installs the `commit-msg` hook that adds the trailer…
coverage: covered (3/3 terms · best note 1.00)
```

Answer: the hook is optional and opt-in per repo (`notes/pr-29-ledger-audit.md:9`); the real
gate is the audit, which needs no hook at all.

## Pairs with Medha

[Medha](https://github.com/BorjaIP/medha) keeps the record of what was done; Chak-shu reads what
is known. If the vault has a `medha/` folder, Chak-shu searches the ledger too, so a question
about past work can land on the task or the receipt that closed it.
