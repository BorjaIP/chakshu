"""The command line: ask a question, or prepare the store it will be asked against.

Every command works on a fresh checkout of any Markdown folder, in the same four steps:

    chak init --root ~/notes
    chak registry build --root ~/notes
    chak index build --root ~/notes
    chak ask "the question"

Only the last one is required. The other three make the answers better or faster, and each
one fails without taking the next one down.
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import answer
import context
import index as index_mod
import registry as registry_mod
import vault as vault_mod

VERSION = "0.3.0"
COMMANDS = ("ask", "index", "registry", "init", "version")

USAGE = """chak — read-only recall over a folder of Markdown, with a verdict.

  chak ask "<question>"      notes, lines, verdict; exit 0 covered, 2 partial, 3 no coverage
  chak init --root PATH      remember where the notes are
  chak registry build        write a registry skeleton the vault can certify
  chak index build           build the BM25 index
  chak version

Options for ask:
  --root PATH                a vault for this call
  --config PATH              a settings file other than ~/.config/chakshu/config.md
  --json                     fields instead of text
  --context                  the block an agent runtime injects
  --rerank                   let Jev filter the shortlist (needs its key)
  --no-cache                 skip the content-addressed cache
  --stats                    print the cost of the answer
  --limit N                  how many notes to return (default 5)
  --min-coverage F           the share of a question one note must hold (default 0.6)
"""


def _take(argv, flag, default=None):
    if flag in argv:
        index = argv.index(flag)
        if index + 1 < len(argv):
            return argv[index + 1]
    return default


def _warn_missing(config):
    """A root the settings name and the vault lacks was never searched: say so, on stderr."""
    missing = vault_mod.lens_report(config.root, config)["missing"]
    if missing:
        print("chak: no such folder in the vault: %s — not searched; the answer covers the "
              "roots that exist." % ", ".join(missing), file=sys.stderr)


def _vault(argv):
    root = _take(argv, "--root")
    config = vault_mod.load_config(root, _take(argv, "--config"))
    _warn_missing(config)
    return config


def cmd_init(argv):
    config = _vault(argv)
    path = vault_mod.write_config(config)
    print("vault: %s" % config.root)
    print("config: %s" % path)
    return 0


def cmd_registry_build(argv):
    config = _vault(argv)
    pages = vault_mod.iter_pages(config.root, config)
    text = registry_mod.build_registry(pages)
    out = Path(config.root) / config.registry
    if out.exists() and "--force" not in argv:
        print("chak: %s already exists. A certified registry is hand-edited: pass --force to "
              "replace it." % out, file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    rows = sum(1 for line in text.splitlines() if line.startswith("| ") and "---" not in line)
    print("%d row(s) written to %s" % (max(0, rows - 1), out))
    print("a human certifies rows by editing the file; the engine works without it.")
    return 0


def cmd_index_build(argv):
    config = _vault(argv)
    pages = vault_mod.iter_pages(config.root, config) + vault_mod.iter_private(config.root, config)
    stats = index_mod.build_index(config.root, pages, Path(config.root) / config.index_dir,
                                  meta=config.meta, meta_prefix=config.meta_prefix)
    print("%d note(s) indexed in %s — %s section(s)"
          % (len(pages), Path(config.root) / config.index_dir, stats.get("sections", "?")))
    return 0


def cmd_ask(argv):
    config = _vault(argv)
    as_json = "--json" in argv
    as_context = "--context" in argv
    as_stats = "--stats" in argv
    rerank_passages = "--rerank" in argv
    use_cache = "--no-cache" not in argv
    limit = int(_take(argv, "--limit", 5) or 5)
    min_coverage = float(_take(argv, "--min-coverage", answer.COVERED_AT) or answer.COVERED_AT)

    consumed = {"--root", "--config", "--limit", "--min-coverage"}
    words, skip_value = [], False
    for arg in argv:
        if skip_value:
            skip_value = False
            continue
        if arg in consumed:
            skip_value = True
            continue
        if arg.startswith("--"):
            continue
        words.append(arg)
    query = " ".join(words).strip()
    if not query:
        print(USAGE)
        return 1
    if config.root is None or not Path(config.root).is_dir():
        print("chak: no vault. Run `chak init --root PATH` or set $CHAKSHU_ROOT.", file=sys.stderr)
        return 1

    payload, code = answer.cached_solve(config.root, config, query,
                                        rerank_passages=rerank_passages,
                                        min_coverage=min_coverage, limit=limit,
                                        use_cache=use_cache)
    if as_context:
        print(context.context_block(payload))
        return code
    if as_json:
        print(answer.as_json(payload))
        return code
    print(context.render_text(payload))
    if as_stats:
        cost = payload.get("cost") or {}
        print("\ncost: %d matched sections, ~%d tokens of lead text"
              % (cost.get("matched_sections", 0), cost.get("estimated_tokens", 0)))
    return code


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(USAGE)
        return 1
    command = argv[0] if argv[0] in COMMANDS else "ask"
    rest = argv[1:] if argv[0] in COMMANDS else argv
    if command == "version" or "--version" in argv:
        print("chak %s" % VERSION)
        return 0
    if command == "ask":
        return cmd_ask(rest)
    if command == "init":
        return cmd_init(rest)
    if command == "registry":
        return cmd_registry_build(rest)
    if command == "index":
        return cmd_index_build(rest)
    print(USAGE)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
