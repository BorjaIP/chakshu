"""The store: what the notes are, and which of them may be read.

One `Config` is resolved once and read by every module. `Page` is a note as the engine sees
it: frontmatter parsed, body separated, hash taken. `iter_pages` and `iter_private` are the
two walks, `is_meta` / `is_sync_conflict` keep generated and duplicated files out of an
answer, and `lens_report` says what the walk could see. Nothing here writes to the vault.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path

from lens import lens_report
from rules import is_sync_conflict, reason

CONFIG_PATH = Path.home() / ".config" / "chakshu" / "config.md"

FM_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", re.S)
YAML_ITEM_RE = re.compile(r"^\s+-\s*(.*)$")
TITLE_KEY_RE = re.compile(r"^title\s*:[ \t]*\S", re.M | re.I)
TLDR_RE = re.compile(r"# TL;DR\s*\n\s*\n(.+?)(?:\n\s*\n|\Z)", re.S)
PROSE_SKIP = ("|", "!", "#", "```", ">", "---", "<", "- ", "* ", "1.", "+")

@dataclass(frozen=True)
class Config:
    """Every setting the engine reads, in one immutable object."""

    root: Path
    registry: str = ".chak-registry.md"
    meta: tuple[str, ...] = ()
    meta_prefix: tuple[str, ...] = ()
    private_prefixes: tuple[str, ...] = ()
    index_dir: str = ".chak-index"
    page_roots: tuple[str, ...] = ()
    skip_dirs: tuple[str, ...] = (".git", ".obsidian", ".trash", ".chak-index")
    duplicates: str = "skip"
    common_share: float = 0.7


class Page:
    """A Markdown note split into frontmatter, body and identity; without `root`, `rel` is
    just the file name.
    """

    __slots__ = ("path", "rel", "name", "title", "aliases", "tags", "body", "fm", "source_hash", "mtime")

    def __init__(self, path, root=None):
        self.path = Path(path)
        self.rel = self.path.relative_to(root).as_posix() if root else self.path.name
        text = read_text(self.path)
        match = FM_RE.match(text)
        self.fm, self.body = (match.group(1), match.group(2)) if match else ("", text)
        lines = self.fm.split("\n")
        tags, _ = _block_list(lines, r"^tags\s*:\s*(.*)$")
        aliases, _ = _block_list(lines, r"^aliases\s*:\s*(.*)$")
        self.name = self.path.stem
        self.title = get_scalar(self.fm, "title") or self.name
        self.aliases = aliases
        self.tags = [tag.lstrip("#") for tag in tags]
        self.source_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        self.mtime = self.path.stat().st_mtime


def read_text(path) -> str:
    return Path(path).read_text(encoding="utf-8")


def _block_list(lines: list[str], key_re: str) -> tuple[list[str], bool]:
    """Values of a YAML key given inline (`a, b` / `[a, b]`) or as an indented list."""
    for i, line in enumerate(lines):
        match = re.match(key_re, line, re.I)
        if match:
            break
    else:
        return [], False
    inline = match.group(1).strip()
    values = [x.strip().strip("\"'") for x in inline.strip("[]").split(",") if x.strip()]
    for item in lines[i + 1:]:
        item = YAML_ITEM_RE.match(item)
        if not item:
            break
        values.append(item.group(1).strip().strip("\"'"))
    return [value for value in values if value], True


def get_scalar(fm: str, key: str) -> str:
    match = re.search(r"^" + key + r"\s*:[ \t]*(.*)$", fm, re.I | re.M)
    value = match.group(1).strip() if match else ""
    return value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'" else value


def has_title(page: Page) -> bool:
    """Whether the note declares a title, rather than falling back to its filename."""
    return bool(TITLE_KEY_RE.search(page.fm))


def _read_config(path) -> dict[str, str]:
    try:
        lines = [line.strip() for line in read_text(path).splitlines()]
    except OSError:
        return {}
    pairs = [line.split(":", 1) for line in lines if line and not line.startswith("#") and ":" in line]
    return {key.strip().lower(): value.strip() for key, value in pairs}


def _resolve_root(root, values: dict[str, str]) -> Path:
    if root:
        return Path(root).expanduser()
    sources = [os.environ.get("CHAKSHU_ROOT", ""), values.get("vault", "")]
    found = next((raw.strip().strip("\"'") for raw in sources if raw.strip().strip("\"'")), "")
    return Path(found).expanduser() if found else Path.cwd()


def _group(values: dict[str, str], key: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = values.get(key, "").strip()
    return tuple(part.strip() for part in raw.split(",") if part.strip()) if raw else default


def _number(values: dict[str, str], key: str, default: float) -> float:
    raw = values.get(key, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if 0.0 < value <= 1.0 else default


def load_config(root=None, path=None) -> Config:
    """The vault, first match wins: `root`, `$CHAKSHU_ROOT`, the config file, the cwd.

    Every rule about *which* notes count — generated pages, private folders, page roots, the
    registry — comes from that file. None of it is a default: this module knows about Markdown
    and nothing about the layout of any particular vault.
    """
    values = _read_config(Path(path).expanduser() if path else CONFIG_PATH)
    named = values.get("vault", "").strip().strip("\"'")
    if root and not path and named and Path(named).expanduser() != Path(root).expanduser():
        return Config(root=Path(root).expanduser())
    base = Config(root=_resolve_root(root, values))
    return Config(
        root=base.root,
        registry=values.get("registry", "").strip() or base.registry,
        meta=_group(values, "meta", base.meta),
        meta_prefix=_group(values, "meta_prefix", base.meta_prefix),
        private_prefixes=_group(values, "private", base.private_prefixes),
        index_dir=values.get("index", "").strip() or base.index_dir,
        page_roots=_group(values, "roots", base.page_roots),
        skip_dirs=_group(values, "skip", base.skip_dirs),
        duplicates=values.get("duplicates", "").strip() or base.duplicates,
        common_share=_number(values, "common", base.common_share),
    )


def write_config(cfg: Config, path=None) -> Path:
    """Write the settings file `chak init` leaves behind, one `key: value` per line."""
    target = Path(path).expanduser() if path else CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    rows = [("vault", cfg.root), ("registry", cfg.registry), ("meta", ", ".join(cfg.meta)),
            ("meta_prefix", ", ".join(cfg.meta_prefix)),
            ("private", ", ".join(cfg.private_prefixes)), ("index", cfg.index_dir),
            ("skip", ", ".join(cfg.skip_dirs)), ("duplicates", cfg.duplicates),
            ("common", "%g" % cfg.common_share)]
    if cfg.page_roots:
        rows.append(("roots", ", ".join(cfg.page_roots)))
    text = "# chakshu\n\n" + "".join("%s: %s\n" % row for row in rows)
    target.write_text(text, encoding="utf-8")
    return target


def is_meta(rel: str, config: Config) -> bool:
    """Generated logs and indexes repeat the question and answer nothing."""
    return rel in config.meta or rel.startswith(tuple(config.meta_prefix))


def _pages_in(bases: list[Path], root: Path, config: Config, private: bool = True) -> list[Page]:
    pages: list[Page] = []
    seen: set[Path] = set()
    for base in bases:
        folder = base.is_dir()
        for path in sorted(base.rglob("*.md")) if folder else [base]:
            rel = path.relative_to(root).as_posix()
            if path in seen or (folder and reason(rel, config, private)):
                continue
            seen.add(path)
            try:
                pages.append(Page(path, root))
            except OSError:
                continue
    return pages


def iter_pages(root, config: Config, roots=None) -> list[Page]:
    """Every public note under the configured page roots, in path order. Private folders are
    left to `iter_private`, so the two walks together are the vault and no note counts twice.
    """
    root = Path(root)
    if isinstance(roots, str):
        roots = (roots,)
    folders = tuple(roots) if roots is not None else (config.page_roots or ("",))
    bases = [root / folder if folder else root for folder in folders]
    index = root / "index.md"
    if index.is_file():
        bases.append(index)
    return _pages_in(bases, root, config)


def iter_private(root, config: Config) -> list[Page]:
    """Notes under the private folders, which `iter_pages` leaves out: not filtered by meta,
    because coverage has to see them.
    """
    root = Path(root)
    bases = [root / prefix.rstrip("/") for prefix in config.private_prefixes]
    return _pages_in(bases, root, config, private=False)


def content_hash(path) -> str:
    """sha256 of the file text, the identity a cache key hangs on."""
    return hashlib.sha256(read_text(path).encode("utf-8")).hexdigest()


def plain(text: str) -> str:
    """Strip simple Markdown so a sentence can sit in a table cell or a prompt."""
    text = re.sub(r"\[\[(?:([^\]|]+)\|)?([^\]]+)\]\]", lambda m: m.group(2), text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_`]", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def cut(text: str, n: int = 140) -> str:
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(",;:.-") + "..."


def summary_of(page: Page, n: int = 400) -> str:
    """The note's TL;DR when it has one, else its first prose paragraph."""
    match = TLDR_RE.search(page.body)
    if match:
        return cut(plain(match.group(1)), n)
    for block in (part.strip() for part in re.split(r"\n\s*\n", page.body)):
        if not block or block.startswith(PROSE_SKIP):
            continue
        prose = plain(block.replace("\n", " "))
        if len(prose) >= 60:
            return cut(prose, n)
    return "(no summary)"
