"""Black-box checks for retrieval replay, report safety and exit codes."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SECRET_QUERY = "PRIVATE_QUERY_781"
SECRET_WORD = "PRIVATE_SOURCE_362"
EVIDENCE = f"reset {SECRET_WORD} now"


def span(quote, occurrence=None):
    row = {"source": "guide.md", "quote": quote}
    if occurrence is not None:
        row["occurrence"] = occurrence
    return row


def case(key, *evidence):
    return {"id": key, "query": f"reset {SECRET_QUERY}", "evidence": list(evidence)}


def replay(key, *chunks):
    return {"id": key, "chunks": list(chunks)}


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="rag span lab ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.docs = self.root / "source docs"
        self.docs.mkdir()
        (self.docs / "guide.md").write_text(
            f"old backup on disk\nreset   {SECRET_WORD}\tnow safely today\n"
            "status code green status code red\n",
            encoding="utf-8",
        )
        self.cases = self.root / "cases.jsonl"
        self.trace = self.root / "replay.jsonl"
        self.html = self.root / "report.html"

    def data(self, cases, trace):
        for path, rows in ((self.cases, cases), (self.trace, trace)):
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def invoke(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "rag_span_lab", *args, "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        if expected != 2:
            self.check_private(result.stdout)
            return json.loads(result.stdout)

    def run_trace(self, *args, expected=0):
        return self.invoke(
            self.docs,
            self.cases,
            "--replay",
            self.trace,
            "--top-k",
            "2",
            "--budget",
            "8",
            *args,
            expected=expected,
        )

    def check_private(self, report):
        self.assertNotIn(SECRET_QUERY, report)
        self.assertNotIn(SECRET_WORD, report)
        self.assertNotIn("old backup on disk", report)

    def test_replay_diagnoses_each_failure_and_writes_private_report_on_gate_failure(self):
        keys = ["single", "split", "too-long", "late", "miss"]
        self.data(
            [case(key, span(EVIDENCE)) for key in keys],
            [
                replay("late", span("old"), span("backup"), span(EVIDENCE)),
                replay("single", span(EVIDENCE)),
                replay("miss", span("old backup on disk")),
                replay("too-long", span("old backup on disk"), span(EVIDENCE + " safely today")),
                replay("split", span(f"reset {SECRET_WORD}"), span(f"{SECRET_WORD} now")),
            ],
        )
        report = self.run_trace("--html", self.html, "--min-complete", "41", expected=1)
        self.assertEqual(report["best"], "replay")
        (run,) = report["runs"]
        self.assertEqual(run["label"], "replay")
        self.assertEqual((run["complete"], run["intact"]), (2, 1))
        items = {row["id"]: row for row in run["cases"]}
        self.assertEqual(
            {key: row["status"] for key, row in items.items()},
            {
                "single": "intact",
                "split": "joined",
                "too-long": "budget",
                "late": "rank",
                "miss": "absent",
            },
        )
        split = items["split"]
        self.assertEqual((split["covered"], split["required"]), (3, 3))
        self.assertEqual((split["words"], split["duplicates"]), (4, 1))
        self.assertEqual(len(split["chunks"]), 2)
        self.assertEqual(len(split["spans"]), 1)
        self.assertEqual(items["too-long"]["words"], 4)
        self.assertEqual(items["late"]["covered"], 0)
        self.assertEqual((run["words"], run["duplicates"]), (17, 1))
        html = self.html.read_text(encoding="utf-8")
        self.assertIn("<html", html.lower())
        self.check_private(html)
        self.run_trace("--min-complete", "40")

    def test_overlapping_chunks_still_consume_full_budget_and_no_skipping(self):
        self.data(
            [case("a", span("safely"))],
            [replay("a", span("disk " + EVIDENCE), span("disk " + EVIDENCE + " safely"))],
        )
        (row,) = self.run_trace()["runs"][0]["cases"]
        self.assertEqual((row["status"], row["covered"], row["words"]), ("budget", 0, 4))

        self.data(
            [case("b", span("today"))],
            [replay("b", span("old backup on disk " + EVIDENCE + " safely today"), span("today"))],
        )
        (row,) = self.run_trace()["runs"][0]["cases"]
        self.assertEqual((row["status"], row["words"]), ("budget", 0))

    def test_occurrences_are_one_based_and_position_matters(self):
        self.data(
            [case("match", span("status code", 2)), case("other", span("status code", 2))],
            [replay("match", span("code red")), replay("other", span("status code", 1))],
        )
        rows = {r["id"]: r for r in self.run_trace()["runs"][0]["cases"]}
        self.assertEqual(rows["match"]["covered"], 1)
        self.assertEqual(rows["other"]["covered"], 0)

    def test_multiple_quotes_and_window_baselines_can_coexist(self):
        self.data(
            [case("both", span("old backup"), span("safely today"))],
            [replay("both", span("safely today"), span("old backup"))],
        )
        report = self.run_trace("--window", "4:1", "--window", "3:0", "--min-complete", "100")
        self.assertEqual(len(report["runs"]), 3)
        self.assertEqual(report["best"], "replay")
        (run,) = (r for r in report["runs"] if r["label"] == "replay")
        (row,) = run["cases"]
        self.assertEqual((row["status"], row["required"], row["covered"]), ("intact", 4, 4))

    def test_ambiguous_and_unknown_quotes_cannot_create_reports(self):
        for invalid in (span("status code"), span("code", 0), span("code", 3), span("not here")):
            for in_case in (False, True):
                with self.subTest(invalid=invalid, in_case=in_case):
                    self.data(
                        [case("a", invalid if in_case else span(EVIDENCE))],
                        [replay("a", span(EVIDENCE) if in_case else invalid)],
                    )
                    self.run_trace("--html", self.html, expected=2)
                    self.assertFalse(self.html.exists())

    def test_missing_and_foreign_trace_ids_cannot_create_reports(self):
        known = replay("known", span(EVIDENCE))
        for ids in (["known"], ["known", "other", "foreign"]):
            with self.subTest(ids=ids):
                self.data(
                    [case("known", span(EVIDENCE)), case("other", span("disk"))],
                    [known] + [replay(key, span("disk")) for key in ids[1:]],
                )
                self.run_trace("--html", self.html, expected=2)
                self.assertFalse(self.html.exists())

    def test_existing_html_untouched(self):
        self.data([case("x", span(EVIDENCE))], [replay("x", span(EVIDENCE))])
        self.html.write_bytes(b"existing report")
        self.run_trace("--html", self.html, expected=2)
        self.assertEqual(self.html.read_bytes(), b"existing report")

    def test_demo_outputs_a_ranked_report(self):
        report = self.invoke("--demo")
        self.assertIn(report["best"], [r["label"] for r in report["runs"]])
