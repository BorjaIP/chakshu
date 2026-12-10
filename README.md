<div align="center">

<img src="docs/images/hero-neutral.jpg" width="100%" alt="Chak-shu: one great eye set in a concrete wall, its cables running down to a floor of dead televisions, in near-black.">

# Chak-shu

**An answer you can check, or an honest no.** Ask your Markdown vault a question and get the
notes that answer it with the path to cite, plus one word you cannot fake: whether they answer
it at all.

> The only search that says no.

[![license](https://img.shields.io/github/license/BorjaIP/chakshu)](LICENSE)
[![Hermes](https://img.shields.io/badge/Hermes-plugin-black)](hermes/README.md)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-SKILL.md-black)](SKILL.md)

</div>

<p align="center">
  <a href="docs/coverage.md">How coverage works</a> ·
  <a href="docs/eval.md">The eval, failures included</a> ·
  <a href="skill/README.md">The skill alone</a> ·
  <a href="docs/port-plan.md">What is ported and what is not</a>
</p>

```
$ chak ask "how does chunking affect retrieval"
chak: coverage 1.00 — covered · 1 note(s)
registry: Chunking strategies
- rag/chunking.md 7.0 · matched: chunk, registry
Read the note that owns the concept before answering, and cite its path.
```

```
$ chak ask "receta de paella valenciana"
chak: coverage 0.00 — no coverage
The store does not cover this. Say so; if you answer from outside it, declare that you left
the store — never fill the gap by inference.
```

That second line is the whole point. A search tool returns a list and stops there; the agent
builds an answer on notes that only half-match and nothing in the loop says no. Chak-shu says
no.

## What it does

- Walks a folder of Markdown: any vault, nested, frontmatter, headings, wikilinks.
- Scores one note against the **whole question** at a time, and puts the evidence where it
  belongs: a file name, an alias or a certified concept counts; a body mention alone never
  reaches `covered`.
- Reads a **concept registry** — a plain table of which note owns which word — so a question
  that says "booking" can find a note titled "Reservas". `chak registry build` starts one from
  your vault's own titles and aliases.
- Returns **at most three quotable passages per note**, each trimmed around the terms that
  matched, with its path, line and nearest heading — and a token budget (900 by default, the
  first passage that would cross it is dropped whole). The full note is always one click away
  by path.
- Prints a **lens report** with every verdict: the roots it read, the folders a rule kept out
  and why, and the folders that exist but sit outside every root. "The vault does not cover
  this" and "I did not look there" are different answers, and the payload says which one it is.
- Prints a verdict (`covered`, `partial` or `no coverage`) and exits `0`, `2` or `3`, so a hook
  or a script can act on it.
- Optionally filters the shortlist with **Jev**, a decision model that scores relevance and
  hidden instructions. Off unless you ask for it, and it only cuts, never reorders.

## No rules of its own

The tool knows about Markdown and nothing about the shape of your vault. Every rule that
depends on a vault — which folders hold pages, which pages are generated, which are private,
where the registry lives, whether duplicated files may rank — comes from one settings file:

```markdown
# ~/.config/chakshu/config.md
vault: ~/notes
registry: .chak-registry.md
meta: daily/log.md, index/log.md          # generated pages: they repeat the question
meta_prefix: daily/logs/
private: private/                         # read, but only ever sent as a lead
roots: notes, projects                    # empty means the whole vault
duplicates: skip                          # or read
common: 0.7                               # a word in this share of the vault is not evidence
```

`chak init` writes the first six lines with the generic defaults. Leave a key out and the tool
behaves like it knows nothing about your vault, which is the truth. There is a test that fails
the build if a folder name or an absolute path of any particular vault reappears as a default
(`tests/test_generality.py`), and another that proves the same folder answers differently only
because a settings file said so.

## What it refuses

- **No writes to your notes.** It opens them for reading and nothing else. Its index and cache
  live in one folder, `<vault>/.chak-index`, and deleting that folder costs you nothing.
- **No embeddings, no database, no daemon, no port.** The index is a file built on demand, and
  when it is stale the engine scores everything in memory instead of trusting it.
- **No copy.** One copy of your notes, the one you already have. Delete Chak-shu and your vault
  is untouched.
- **No second brain.** Medha keeps the record of what was done; Chak-shu reads what is known.

## Install

Four steps for a vault nobody has used before:

```bash
pipx install git+https://github.com/BorjaIP/chakshu
chak init --root ~/notes      # or export CHAKSHU_ROOT=~/notes
chak registry build           # optional: closes the synonym gap
chak index build              # optional: faster after the first run
chak ask "the question"
```

Only `init` is required before the first question. The registry is the one worth the command.

| You are | Use | One line |
|---|---|---|
| A terminal | the CLI | `pipx install git+https://github.com/BorjaIP/chakshu` |
| Any agent | the [skill](skill/README.md) | copy `SKILL.md` and `hermes/` into your skills folder |
| Hermes | the [plugin](hermes/README.md) | `hermes plugins install BorjaIP/chakshu#hermes` |
| Nothing yet | the source | `git clone https://github.com/BorjaIP/chakshu && cd chakshu` |

Where the notes are, first match wins: `--root` on the call, `$CHAKSHU_ROOT`, the `vault:` line
of `~/.config/chakshu/config.md` (what `chak init` writes), then the current folder.

Or hand it to the agent, which is the same thing with fewer steps:

```text
Install Chak-shu from https://github.com/BorjaIP/chakshu. Read its README, run the skill, and
stop when `chak ask` returns a coverage verdict.
```

## Commands

| | |
|---|---|
| `chak ask "<question>"` | notes, lines, snippet, verdict |
| `chak init --root PATH` | write the config file |
| `chak registry build` | a registry skeleton from the vault's titles and aliases |
| `chak index build` | build the BM25 index |
| `--root PATH` | another vault for this call |
| `--config PATH` | a settings file other than `~/.config/chakshu/config.md` |
| `--limit N` | how many notes to return, 5 by default |
| `--min-coverage F` | the score a note must reach to be `covered`, 0.6 by default |
| `--json` | fields instead of text |
| `--context` | the block an agent runtime injects |
| `--rerank` | let Jev filter the shortlist |
| `--no-cache` | skip the content-addressed cache |
| `--stats` | print what the answer cost, in tokens per verdict |
| `CHAK_BUDGET_TOKENS` | the passage budget of one answer, 900 by default |

Exit codes: `0` covered, `2` partial, `3` no coverage, `1` the folder could not be read.

## Measured

Sixteen questions over a ten-note fixture: eleven used for tuning, five held back and graded
once.

```
false coverage 0.00 · recall@1 1.00 · answer precision 1.00 · abstention 1.00
verdict accuracy 1.00 · held-back score 5/5 · spread 0 across three runs
```

Read those as "the engine implements its own rule", not as "the rule is right": the labels were
rewritten from the rule, and six of the sixteen moved from `covered` to `partial` once the
fixture's lack of aliases and registry was faced. [docs/eval.md](docs/eval.md) says exactly
what each number does and does not measure, and why the spread is zero.

The measurement that says something about a real vault is parity: the same questions, the same
vault, this engine against the implementation it was ported from.

```bash
python3 tests/parity.py --vault ~/notes --config ~/.config/chakshu/config.md
python3 tests/parity.py --vault ~/notes --generic      # with no rules at all
```

An error in either engine fails the check: a run that died says nothing about whether the two
answer alike, and counting it as agreement would hide a broken measurement.

Two runs on a 1,857-note vault, ten questions.

**With that vault's own rules** in a settings file (`meta`, `private`, `roots`, `registry`,
`duplicates`), the two engines agree on **10 of 10 verdicts**:

```
--config <that vault's settings>   9/10
duplicates: read                   10/10   (the vault ranks Syncthing copies; the default does not)
```

**With no rules supplied at all**, the generic engine agrees on **8 of 10**, and the differences
are the rules it no longer carries:

| Question | Reference | Generic | Cause |
|---|---|---|---|
| receta de paella valenciana | no coverage | partial | with no page roots it reads a project tree the reference never indexed, and a note there *quotes the question* in a table |
| what do I know about Kafka | covered | partial | the registry that maps `kafka` to `notes/Kafka.md` is part of that vault's settings; with no registry the boost is gone and a long article takes the first place |

`duplicates: read` is what reproduces the reference exactly, and it reproduces a defect too: the
last disagreement it settles is a question answered by three copies of one log file. `skip` is
the default, and the setting to keep.

That is the whole design in one measurement: the engine is generic, the vault's habits are a
file, and supplying them reproduces the answers exactly.

## Measure it on your own vault

```bash
python3 tests/compat.py --repo ~/pkm --config ~/.config/chakshu/config.md  # same answers as the original?
python3 tests/eval/real_vault.py --vault ~/notes --labels labels.jsonl   # recall, MRR, false coverage
python3 tests/eval/real_vault.py --vault ~/notes --suggest 20            # candidates to confirm by hand
python3 tests/parity.py --vault ~/notes                                  # against the engine this was ported from
```

Labels are one JSON object per line, `{"q", "expect_path", "answerable"}`; `answerable: false`
scores abstention and turns a claim into false coverage. `--suggest` proposes questions from
your notes' own titles, and every one has to be confirmed by a person before it counts.

## Docs

| | |
|---|---|
| [coverage](docs/coverage.md) | the weights, the three bands, and why a body mention cannot answer |
| [eval](docs/eval.md) | the sixteen questions and every failure |
| [port](docs/port-plan.md) | what was ported, what was not, and the contract behind it |
| [skill](skill/README.md) | the page on its own, no plugin, no Medha |
| [hermes](hermes/README.md) | the plugin, its tool, the optional hook |
| [Medha](https://github.com/BorjaIP/medha) | the ledger it reads |

## Status

0.3.0: 258 tests. One fixture eval with a held-back set, a spread and a baseline gate that fails on regression; a
real-vault harness; a lens adapter that fails loudly; one proxy dropped after its calibration; and a parity
harness. Python 3.10+, standard library only, Linux,
macOS and Windows. One engine, three doors: CLI, skill, plugin.

## License

MIT.
