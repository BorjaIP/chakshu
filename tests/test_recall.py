"""Tests for the recorder's eye: ranking, the verdict, and what it refuses to read.

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hermes"))

import recall  # noqa: E402


def write(root: Path, relative: str, body: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


class Vault(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write(self.root, "notes/rag.md", """---
title: Chunking for retrieval
tags: [rag]
---

# Chunking

Documents are split before they are embedded, and the chunk decides what the model can
retrieve later. Chunking with context headers beats chunking blind.
""")
        write(self.root, "notes/kafka.md", """# Kafka

Kafka is a distributed log. Consumers read partitions at their own pace and commit offsets.
""")
        write(self.root, ".obsidian/plugin.md", "# Chunking\n\nThis must never be read.\n")
        write(self.root, ".git/config.md", "# Chunking\n\nnor this.\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_finds_the_note_that_answers(self):
        result = recall.ask(self.root, "how does chunking work in rag")
        self.assertEqual(result["verdict"], "yes")
        self.assertEqual(result["hits"][0]["path"], "notes/rag.md")

    def test_prefix_matches_a_related_form(self):
        result = recall.ask(self.root, "chunk")
        self.assertEqual(result["verdict"], "yes")
        self.assertEqual(result["hits"][0]["path"], "notes/rag.md")

    def test_accents_are_folded(self):
        write(self.root, "notes/diseno.md", "# Diseño\n\nEl diseño del sistema se decide antes.\n")
        result = recall.ask(self.root, "diseno del sistema")
        self.assertEqual(result["verdict"], "yes")
        self.assertEqual(result["hits"][0]["path"], "notes/diseno.md")

    def test_nothing_in_the_store_means_no_coverage(self):
        result = recall.ask(self.root, "receta de paella valenciana")
        self.assertEqual(result["verdict"], "none")
        self.assertEqual(result["coverage"], 0.0)

    def test_a_rare_missing_term_blocks_the_verdict(self):
        # Kafka and chunking both exist, but no note joins them: the union is not an answer.
        result = recall.ask(self.root, "kafka chunking idempotencia transaccion exactamente-una-vez")
        self.assertEqual(result["verdict"], "none")

    def test_hidden_folders_are_not_read(self):
        result = recall.ask(self.root, "chunking")
        paths = [hit["path"] for hit in result["hits"]]
        self.assertTrue(all(not p.startswith(".") for p in paths), paths)

    def test_frontmatter_title_is_the_title(self):
        result = recall.ask(self.root, "chunking")
        self.assertEqual(result["hits"][0]["title"], "Chunking for retrieval")

    def test_snippet_is_prose_not_frontmatter(self):
        result = recall.ask(self.root, "chunking")
        hit = result["hits"][0]
        self.assertNotIn("title:", hit["snippet"])
        self.assertTrue(hit["line"] > 1)

    def test_empty_vault_is_an_answer_of_none(self):
        empty = self.root / "empty"
        empty.mkdir()
        result = recall.ask(empty, "anything at all")
        self.assertEqual(result["verdict"], "none")
        self.assertEqual(result["hits"], [])

    def test_cli_exit_codes(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            self.assertEqual(recall.main(["ask", "chunking", "--root", str(self.root)]), 0)
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            self.assertEqual(recall.main(["ask", "paella", "--root", str(self.root)]), 3)

    def test_json_is_parseable(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            recall.main(["ask", "chunking", "--root", str(self.root), "--json"])
        payload = json.loads(buffer.getvalue())
        self.assertIn("verdict", payload)
        self.assertIn("hits", payload)


if __name__ == "__main__":
    unittest.main()
