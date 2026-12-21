# RAG Span Lab

**Did retrieval miss the answer, or did the answer get cut from the context?** RAG Span Lab compares the exact passages a question needs with the chunks that would reach an AI assistant. It tells you which words are missing and whether changing the rank cutoff or word budget can recover them.

Replay a ranked list from your search pipeline or compare local BM25 baselines. No model calls, embeddings, API keys or third-party Python dependencies are required.

## Try it

Use Python 3.11+ and Git in a virtual environment.

```sh
python -m pip install git+https://github.com/tomamateimihaii/rag-span-lab.git
rag-span-lab --demo --html report.html
```

Open `report.html` and expand **no-docks**. In the synthetic bike-share support trace, the first chunk costs 35 words. The second contains the required policy but costs another 31. Both rank in the top three. With a 48-word limit the second one never reaches the assistant. The report shows a minimum of two results and 66 words.

The demo compares seven labeled questions. The first number in each window setting is the chunk size in words. The second is the overlap.

| Setting | Complete cases | Intact cases | Total words used | Repeated positions |
| --- | ---: | ---: | ---: | ---: |
| Recorded example | 4/7 | 3/7 | 168 | 2 |
| 16:0 | 6/7 | 3/7 | 320 | 0 |
| 16:5 | 4/7 | 2/7 | 328 | 50 |
| 28:6 | 5/7 | 5/7 | 206 | 6 |

The planner finds that 16-word windows without overlap can cover all seven cases with five results and an 80-word budget. Verify the prediction with a second run.

```sh
rag-span-lab --demo --top-k 5 --budget 80 --min-complete 100 --html expanded.html
```

The example trace still misses **dispute**. None of its ranked chunks contains the evidence. Increasing the budget alone can't recover it.

## Evaluate your own documents

**1. Label the passages.** Put UTF-8 `.txt`, `.md` or `.rst` files under a directory such as `docs/`. A tiny example for `docs/guide.md` is

```text
To close an account, open Settings and choose Close account.
A confirmation email arrives within ten minutes.
```

Create `cases.jsonl` with one JSON object per line. Each case needs a unique string ID, a query and one or more required passages. A case can draw evidence from multiple files.

```jsonl
{"id":"arrival","query":"When does the confirmation email arrive?","evidence":[{"source":"guide.md","quote":"within ten minutes."}]}
```

**2. Compare candidate windows.** Keep the budget fixed while changing the splitter.

```sh
rag-span-lab docs cases.jsonl --window 8:0 --window 8:3 --top-k 2 --budget 16 --html windows.html
```

**3. Replay your actual retriever.** Write `ranked.jsonl` with the same IDs, one row per query. List the returned chunks in descending rank order, before applying the context limit. Use an empty array for an empty result. Save enough candidates to diagnose misses below your normal cutoff.

```jsonl
{"id":"arrival","chunks":[{"source":"guide.md","start":0,"end":10},{"source":"guide.md","quote":"A confirmation email arrives within ten minutes."}]}
```

```sh
rag-span-lab docs cases.jsonl --replay ranked.jsonl --top-k 2 --budget 16 --html replay.html
```

The second chunk brings the total to 17 words. At 16 words the example reports a budget miss. With `--budget 17` it reports an intact passage. You can combine `--replay` with repeated `--window` flags to compare your results against BM25 in one report.

[Sample documents](src/rag_span_lab/sample/docs) · [Labeled cases](src/rag_span_lab/sample/cases.jsonl) · [Ranked example](src/rag_span_lab/sample/trace.jsonl)

## Interpret a case

| Outcome | What happened | What to check |
| --- | --- | --- |
| Intact | Each quote occurs in full inside at least one admitted chunk. | Review answer quality separately. |
| Joined | All required words arrived, but a quote spans several chunks. | Check reading order and split boundaries. |
| Budget | The top results cover the evidence before the word cap. | Reduce earlier chunks or increase the cap. |
| Rank | Completing the evidence requires a deeper result. | Check both the minimum rank and word count. |
| Absent | Even the full ranked list misses required words. | Inspect the corpus, index, search terms and trace depth. |

The score counts distinct **source positions**. Matching the same phrase in another document or another occurrence earns no credit. Overlapping labels count once. Context cost counts every admitted word, including overlap. The evaluator takes the longest prefix of the top results that fits. It stops at the first oversized chunk. It never skips ahead or cuts a chunk in half.

A complete case is either intact or joined. The best setting maximizes complete cases, then intact cases, then minimizes total context words and duplicated words. Exact ties keep the first setting. Use held-out questions to check a setting after tuning it.

## Data and limits

- Paths are relative to the document directory, with forward slashes. The loader skips dotfiles, dot directories and symlink entries. Markdown markup remains part of the text.
- For both evidence and chunks, provide an exact quote or zero-based word offsets `start` inclusive and `end` exclusive. Whitespace separates words. Quotes are case-sensitive and keep punctuation. If a quote repeats, add `"occurrence": 2` for the second match. Pass both a quote and offsets to catch stale labels.
- Baselines split each document independently. BM25 uses case-folded word terms, distinct query terms and only positive matches. It breaks score ties by source and offsets. Without a trace or explicit settings the defaults are `80:0`, `80:16`, `160:32`, top five and 400 words.
- The budget measures words in retrieved text. Model tokens, fixed instructions and separators require separate accounting. The planner holds rankings fixed. A truncated trace cannot show what would rank beyond its last recorded result.
- Reports contain case IDs, relative source names, offsets and metrics. Query strings and document text stay out of the report. Choose non-sensitive IDs and review filenames before sharing. The HTML file is self-contained and existing files are protected.

## Use in CI

```sh
rag-span-lab docs cases.jsonl --replay ranked.jsonl --top-k 2 --budget 17 --min-complete 95 --json
```

Exit code 0 means the check passed. Code 1 means the best run fell below the requested percentage. Code 2 indicates invalid data, arguments or a file error. To gate your production retriever alone, supply only its replay. The JSON report includes each case's `needed_rank` and `needed_words`. Each run's `options` lists the smallest combinations of rank and word limits reaching the target. An empty list means no limits can achieve it from those results. Without a positive threshold, the planner targets all cases and the gate is disabled.

## Background and tests

[Chroma's chunking research](https://www.trychroma.com/research/evaluating-chunking) examines how retrieval quality and redundant context vary with chunking. [LangChain issue #34804](https://github.com/langchain-ai/langchain/issues/34804) illustrates why checking the chunks a pipeline actually returns is useful. This project measures labeled word positions and cannot determine whether a generated answer is correct.

```sh
git clone https://github.com/tomamateimihaii/rag-span-lab.git
cd rag-span-lab
python -m pip install .
python -m unittest discover -s tests -v
```

[MIT license](LICENSE)
