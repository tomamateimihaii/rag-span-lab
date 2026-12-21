import unittest

from rag_span_lab.search import BM25, windows
from rag_span_lab.types import Span


class WindowTests(unittest.TestCase):
    def test_paths_are_sorted_and_windows_stop_at_document_boundaries(self):
        docs = {"z": ["last"], "empty": [], "a": "one two three four five".split()}
        self.assertEqual(
            windows(docs, 2, 0),
            [Span("a", 0, 2), Span("a", 2, 4), Span("a", 4, 5), Span("z", 0, 1)],
        )

    def test_no_redundant_tail_at_high_overlap(self):
        docs = {"doc": "one two three four five".split()}
        self.assertEqual(windows(docs, 4, 3), [Span("doc", 0, 4), Span("doc", 1, 5)])
        self.assertEqual(windows(docs, 5, 3), [Span("doc", 0, 5)])
        self.assertEqual(windows(docs, 8, 7), [Span("doc", 0, 5)])

    def test_invalid_sizes_fail_even_with_no_documents(self):
        for size, overlap in [(0, 0), (-1, 0), (3, -1), (3, 3), (3, 4), (True, 0), (2, 0.5)]:
            with self.subTest(size=size, overlap=overlap), self.assertRaises(ValueError):
                windows({}, size, overlap)


class SearchTests(unittest.TestCase):
    def test_overlapping_window_recovers_both_search_terms(self):
        docs = {"manual": "begin foo reset password bar end".split()}
        engine = BM25(docs, windows(docs, 3, 1))
        self.assertEqual(engine.rank("reset password")[0], Span("manual", 2, 5))

    def test_no_hits(self):
        self.assertEqual(BM25({}, []).rank("test"), [])
        docs = {"one": ["!!!"]}
        self.assertEqual(BM25(docs, windows(docs, 1, 0)).rank("test"), [])
        docs = {"one": ["test"]}
        engine = BM25(docs, windows(docs, 1, 0))
        for query in ["", " ?!.", "absent"]:
            self.assertEqual(engine.rank(query), [])

    def test_unicode_casefold_and_punctuation_keep_original_offsets(self):
        docs = {"one": ["the", "Straße—café!", "東京"]}
        engine = BM25(docs, windows(docs, 1, 0))
        self.assertEqual(engine.rank("STRASSE?"), [Span("one", 1, 2)])
        self.assertEqual(engine.rank("CAFÉ"), [Span("one", 1, 2)])
        self.assertEqual(engine.rank("東京"), [Span("one", 2, 3)])
        self.assertEqual(engine.rank("the"), [Span("one", 0, 1)])

    def test_tied_ubiquitous_term_orders_by_path_then_start_then_end(self):
        docs = {"b": ["x"], "a": ["x", "!", "x"]}
        expected = [Span("a", 0, 1), Span("a", 0, 2), Span("a", 2, 3), Span("b", 0, 1)]
        engine = BM25(docs, list(reversed(expected)))
        self.assertEqual(engine.rank("x"), expected)

    def test_query_duplicates_do_not_inflate_scores(self):
        docs = {"a": ["red"], "b": ["blue"]}
        engine = BM25(docs, windows(docs, 1, 0))
        self.assertEqual(engine.rank("blue BLUE red"), [Span("a", 0, 1), Span("b", 0, 1)])

    def test_rare_term_outranks_common_term(self):
        docs = {"doc": ["common", "common", "rare"]}
        engine = BM25(docs, windows(docs, 1, 0))
        self.assertEqual(engine.rank("common rare")[0], Span("doc", 2, 3))

    def test_frequency_and_length_normalization(self):
        docs = {"a": ["tag", "other"], "b": ["tag", "tag"], "c": ["tag"]}
        engine = BM25(docs, windows(docs, 2, 0))
        self.assertEqual(engine.rank("tag"), [Span("b", 0, 2), Span("c", 0, 1), Span("a", 0, 2)])

    def test_invalid_offsets_do_not_silently_slice_other_text(self):
        for span in [Span("other", 0, 1), Span("a", -1, 1), Span("a", 0, 2), Span("a", 1, 1)]:
            with self.subTest(span=span), self.assertRaises(ValueError):
                BM25({"a": ["word"]}, [span])
