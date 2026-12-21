import tempfile
import unittest
from pathlib import Path

from rag_span_lab.data import documents, load_cases, locate
from rag_span_lab.evaluate import trial
from rag_span_lab.report import render_html
from rag_span_lab.types import Case, DataError, Span


class InputTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.docs = {"a.md": ["one", "two", "three"]}

    def test_nested_files_and_unsupported_types(self):
        sub = self.root / "folder"
        sub.mkdir()
        (sub / "guide.MD").write_text("雪\ncafé\tⅣ", encoding="utf-8-sig")
        (sub / ".notes.md").write_text("hidden")
        (sub / "text.json").write_text("{}")
        (sub / "empty.txt").write_text(" ")
        self.assertEqual(documents(self.root), {"folder/guide.MD": ["雪", "café", "Ⅳ"]})

    def test_span_validation(self):
        span = {"source": "a.md", "start": 1, "end": 3}
        self.assertEqual(locate(self.docs, {**span, "quote": "two\n three"}), Span("a.md", 1, 3))
        for bad in [
            {"start": True},
            {"start": -1},
            {"end": 1},
            {"end": 4},
            {"occurrence": 1},
            {"source": "../a.md"},
            {"quote": "three"},
            {"quote": None},
        ]:
            with self.assertRaises(DataError):
                locate(self.docs, {**span, **bad})

    def test_overlapping_occurrences_and_case_sensitivity(self):
        docs = {"a": ["go", "go", "go", "Go"]}
        item = {"source": "a", "quote": "go go"}
        with self.assertRaises(DataError):
            locate(docs, item)
        self.assertEqual(locate(docs, {**item, "occurrence": 2}), Span("a", 1, 3))
        self.assertEqual(locate(docs, {"source": "a", "quote": "Go"}), Span("a", 3, 4))

    def test_bad_jsonl(self):
        path = self.root / "labels"
        good = b'{"id":"a","query":"q","evidence":[{"source":"a.md","quote":"one"}]}'
        for raw in (
            b"",
            b"\xff",
            b"[]",
            b'{"id":"a","id":"a"}',
            good + b"\n" + good,
            good.replace(b'"one"', b"NaN"),
            good.replace(b'"one"', b'""'),
        ):
            path.write_bytes(raw)
            with self.assertRaises(DataError):
                load_cases(path, self.docs)

    def test_external_link_ignored(self):
        actual = self.root / "outside.txt"
        actual.write_text("external")
        sub = self.root / "inside"
        sub.mkdir()
        (sub / "local.md").write_text("ok")
        try:
            (sub / "remote.md").symlink_to(actual)
        except OSError:
            self.skipTest("symlink permission unavailable")
        self.assertEqual(documents(sub), {"local.md": ["ok"]})

    def test_report_escapes_sources_and_ids(self):
        span = Span("<img>.md", 0, 1)
        case = Case("<script>bad()</script>", "sensitive question", (span,))
        result = trial("replay", [case], lambda _: [span], 1, 2)
        doc = render_html({"top_k": 1, "budget": 2, "best": "replay", "runs": [result]})
        self.assertNotIn("<script>", doc)
        self.assertNotIn("sensitive question", doc)
        self.assertIn("&lt;img&gt;.md", doc)
        self.assertIn("&lt;script&gt;", doc)
