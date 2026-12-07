# Chakshu

**The eye that reads what [Medha](https://github.com/BorjaIP/medha) kept.**

A read-only recall command for a folder of Markdown. Give it a question; it prints the notes
and the tasks that answer it, and it says when they do not answer it at all.

Chakshu is the reader half of a two-part system. Medha records what was asked, who ran it and
where the evidence is. Chakshu reads what is known, over the same plain files, and refuses to
pretend that an empty result is an answer.

## What it does

- Walks a folder of Markdown — any vault, any editor — and the Medha ledgers inside it.
- Prints the hits with their path and section, so the answer can be cited.
- Prints a verdict: **coverage** (these notes justify an answer) or **none** (the store cannot
  answer, and the agent has to say so).
- Exits with a status a hook can read.

## What it does not do

- No writes. Chakshu never edits a note, a task or a receipt.
- No index to keep fresh, no embeddings, no database, no daemon, no port.
- No copy of the store. There is one copy of your notes and it is yours.

## Status

Design stage. The contract between the parts — five of them, one owner each — lives in
[`medha/docs/boundaries.md`](https://github.com/BorjaIP/medha/blob/main/docs/boundaries.md).
The implementation lands next. The language is not decided yet: it has to install with one line on Linux, macOS and Windows, and it must not bring a runtime of its own.

> Medha holds the record. Chakshu reads it.

## License

MIT.
