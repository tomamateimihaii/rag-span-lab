"""Resolve human evidence labels and recorded retrievals to source word intervals."""

import json
from pathlib import Path

from .types import Case, DataError, Span


def documents(root: Path) -> dict[str, list[str]]:
    """Only files in the corpus are addressable. Label text never becomes a path."""
    if root.is_symlink() or not root.is_dir():
        raise DataError("choose a regular directory of source documents")
    root = root.resolve()
    sources = {}

    def visit(folder):
        for path in sorted(folder.iterdir()):
            if path.name.startswith(".") or path.is_symlink():
                continue
            # A Windows junction may have is_symlink() == False.
            if path.resolve() != path.absolute():
                continue
            if path.is_dir():
                visit(path)
            elif path.is_file() and path.suffix.lower() in (".md", ".txt", ".rst"):
                try:
                    words = path.read_text(encoding="utf-8-sig").split()
                except UnicodeError:
                    raise DataError("a document is not UTF-8") from None
                if words:
                    sources[path.relative_to(root).as_posix()] = words

    visit(root)
    if not sources:
        raise DataError("no nonempty .md, .txt or .rst documents found")
    return sources


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate key")
    return result


def _invalid(_):
    raise ValueError("nonfinite JSON value")


def _lines(path, kind):
    seen = set()
    with path.open("rb") as stream:
        for index, raw in enumerate(stream, 1):
            if not raw.strip():
                continue
            location = f"{kind} line {index}"
            try:
                row = json.loads(
                    raw.decode("utf-8-sig"), object_pairs_hook=_unique, parse_constant=_invalid
                )
            except (ValueError, RecursionError):
                raise DataError(f"{location} requires UTF-8 JSON with unique keys") from None
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("id"), str)
                or not row["id"].strip()
            ):
                raise DataError(f"{location} needs a nonempty id string")
            try:
                row["id"].encode("utf-8")
            except UnicodeError:
                raise DataError(f"{location} has an invalid id") from None
            if row["id"] in seen:
                raise DataError(f"{location} repeats a case id")
            seen.add(row["id"])
            yield row, location


def locate(documents, label, location="span"):
    if not isinstance(label, dict) or label.keys() - {
        "source",
        "quote",
        "occurrence",
        "start",
        "end",
    }:
        raise DataError(f"{location} needs a source and a quote or word offsets")
    source = label.get("source")
    if not isinstance(source, str) or source not in documents:
        raise DataError(f"{location} references an unknown document")
    words = documents[source]
    quote = label.get("quote")
    if "quote" in label and (not isinstance(quote, str) or not quote.split()):
        raise DataError(f"{location} needs a nonempty quote")
    if "start" in label or "end" in label:
        start, end = label.get("start"), label.get("end")
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start < end <= len(words)
            or "occurrence" in label
        ):
            raise DataError(f"{location} has invalid word offsets")
        if quote is not None and words[start:end] != quote.split():
            raise DataError(f"{location} quote disagrees with offsets")
        return Span(source, start, end)

    if quote is None:
        raise DataError(f"{location} needs a quote or word offsets")
    target = quote.split()
    occurrence = label.get("occurrence", 1)
    if type(occurrence) is not int or occurrence < 1:
        raise DataError(f"{location} occurrence must be a positive integer")
    found = None
    count = 0
    for start in range(len(words) - len(target) + 1):
        if words[start] != target[0] or words[start : start + len(target)] != target:
            continue
        count += 1
        if count == occurrence:
            found = Span(source, start, start + len(target))
            if "occurrence" in label:
                return found
        elif found:
            raise DataError(f"{location} is ambiguous, add a one-based occurrence or word offsets")
    if found is None:
        raise DataError(f"{location} quote or occurrence was not found")
    return found


def load_cases(path, docs):
    cases = []
    for row, where in _lines(path, "cases"):
        if not isinstance(row.get("query"), str) or not row["query"].strip():
            raise DataError(f"{where} needs a nonempty query string")
        labels = row.get("evidence")
        if not isinstance(labels, list) or not labels:
            raise DataError(f"{where} needs a nonempty evidence array")
        spans = tuple(
            locate(docs, entry, f"{where} evidence {i}") for i, entry in enumerate(labels, 1)
        )
        cases.append(Case(row["id"], row["query"], spans))
    if not cases:
        raise DataError("no labeled cases found")
    return cases


def load_replay(path, docs, cases):
    expected = {case.id for case in cases}
    rankings = {}
    for row, where in _lines(path, "replay"):
        if row["id"] not in expected:
            raise DataError(f"{where} uses an unknown case id")
        if not isinstance(row.get("chunks"), list):
            raise DataError(f"{where} needs a chunks array")
        rankings[row["id"]] = [
            locate(docs, chunk, f"{where} chunk {i}") for i, chunk in enumerate(row["chunks"], 1)
        ]
    if expected != rankings.keys():
        raise DataError(
            "replay is missing cases, supply an empty chunks array for empty retrievals"
        )
    return rankings
