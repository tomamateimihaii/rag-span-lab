"""Trace why a retrieval system loses the evidence for an answer."""

import argparse
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

from .data import documents, load_cases, load_replay
from .evaluate import best_run, budget_options, trial
from .report import render_html
from .search import BM25, windows
from .types import DataError


def window(value):
    try:
        size, overlap = map(int, value.split(":"))
    except ValueError:
        raise argparse.ArgumentTypeError("use SIZE:OVERLAP, for example 80:12") from None
    if not 0 <= overlap < size:
        raise argparse.ArgumentTypeError("overlap must be nonnegative and below window size")
    return size, overlap


def run(args):
    if args.demo:
        if args.docs or args.cases or args.replay:
            raise DataError("use --demo on its own or supply your files")
        sample = Path(__file__).with_name("sample")
        docs_path, cases_path, trace = (
            sample / "docs",
            sample / "cases.jsonl",
            sample / "trace.jsonl",
        )
        settings = args.window or [(16, 0), (16, 5), (28, 6)]
    else:
        if not args.docs or not args.cases:
            raise DataError("supply DOCS_DIR CASES_JSONL or --demo")
        docs_path, cases_path, trace = args.docs, args.cases, args.replay
        settings = args.window or ([] if trace else [(80, 0), (80, 16), (160, 32)])
    top_k = args.top_k if args.top_k is not None else (3 if args.demo else 5)
    budget = args.budget if args.budget is not None else (48 if args.demo else 400)
    if top_k <= 0 or budget <= 0:
        raise DataError("--top-k and --budget must be positive")
    if not 0 <= args.min_complete <= 100:
        raise DataError("--min-complete must be between 0 and 100")
    if len(set(settings)) != len(settings):
        raise DataError("each --window must be different")

    docs = documents(docs_path)
    cases = load_cases(cases_path, docs)
    runs = []
    if trace:
        rankings = load_replay(trace, docs, cases)
        runs.append(trial("replay", cases, lambda c: rankings[c.id], top_k, budget))
    for size, overlap in settings:
        index = BM25(docs, windows(docs, size, overlap))
        runs.append(
            trial(
                f"{size}:{overlap}",
                cases,
                lambda c, index=index: index.rank(c.query),
                top_k,
                budget,
            )
        )
    best = best_run(runs)
    threshold = math.ceil(Fraction(str(args.min_complete)) * len(cases) / 100)
    target = threshold or len(cases)
    for run in runs:
        run["options"] = budget_options(run["cases"], target)
    return {
        "schema_version": 1,
        "top_k": top_k,
        "budget": budget,
        "best": best["label"],
        "min_complete": args.min_complete,
        "target_cases": target,
        "passed": best["complete"] >= threshold,
        "runs": runs,
    }


def render_text(report):
    count = len(report["runs"][0]["cases"])
    noun = "case" if count == 1 else "cases"
    units = "word" if report["budget"] == 1 else "words"
    yield f"Top {report['top_k']} | {report['budget']} {units} per case | {count} {noun}"
    yield f"{'Setting':<12} {'Complete':>8} {'Intact':>8} {'Words':>8} {'Duplicates':>11}"
    for run in report["runs"]:
        marker = "  *" if run["label"] == report["best"] else ""
        yield (
            f"{run['label']:<12} {run['complete']:>8} {run['intact']:>8} "
            f"{run['words']:>8} {run['duplicates']:>11}{marker}"
        )
    yield "* Best on these labels. Use --html or --json for individual cases."
    yield f"Minimum limits to cover {report['target_cases']} of {count} {noun} at fixed rankings"
    for run in report["runs"]:
        options = " or ".join(
            f"top {opt['top_k']} + {opt['budget']} {'word' if opt['budget'] == 1 else 'words'}"
            for opt in run["options"]
        )
        yield f"  {run['label']:<10} {options or 'unreachable in ranked results'}"
    if not report["passed"]:
        yield f"Below the required {report['min_complete']:g}% complete."


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, prog="rag-span-lab", allow_abbrev=False)
    parser.add_argument(
        "docs", nargs="?", type=Path, help="directory of .md, .txt and .rst sources"
    )
    parser.add_argument("cases", nargs="?", type=Path, help="JSONL questions with evidence labels")
    parser.add_argument(
        "--window",
        type=window,
        action="append",
        metavar="SIZE:OVERLAP",
        help="compare a BM25 baseline in words, repeat for more settings",
    )
    parser.add_argument("--replay", type=Path, help="JSONL recording of ranked chunks per case")
    parser.add_argument("--top-k", type=int, help="maximum retrieved chunks per query (default 5)")
    parser.add_argument("--budget", type=int, help="maximum context words per query (default 400)")
    parser.add_argument(
        "--min-complete",
        type=float,
        default=0,
        help="fail if the best run covers fewer than this percentage of cases",
    )
    parser.add_argument("--json", action="store_true", help="print results as JSON")
    parser.add_argument("--html", type=Path, help="create a new self-contained HTML report")
    parser.add_argument("--demo", action="store_true", help="use built-in cases, trace and windows")
    args = parser.parse_args(argv)
    try:
        report = run(args)
        if args.html:
            html = render_html(report)
            with args.html.open("x", encoding="utf-8") as file:
                file.write(html)
        print(json.dumps(report, indent=2) if args.json else "\n".join(render_text(report)))
    except FileExistsError:
        print("rag-span-lab: choose a new HTML filename", file=sys.stderr)
        return 2
    except (OSError, DataError) as error:
        print(f"rag-span-lab: {error}", file=sys.stderr)
        return 2
    return 0 if report["passed"] else 1
