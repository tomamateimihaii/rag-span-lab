"""An offline, case-by-case comparison of retrieved evidence."""

from html import escape

_STATUS = {
    "intact": ("Intact", "Each quote fits in at least one selected chunk."),
    "joined": ("Joined", "All words are present. At least one quote spans multiple chunks."),
    "budget": (
        "Budget",
        "The top results contain all the evidence before the word cap is applied.",
    ),
    "rank": ("Rank", "Completing this case needs results beyond the rank cutoff."),
    "absent": ("Absent", "The ranked results leave some evidence uncovered."),
}


_STYLE = """
* { box-sizing: border-box }
body {
  margin: 0; color: #172f39; background: #f2f5f6;
  font: 15px/1.5 system-ui, sans-serif; font-variant-numeric: tabular-nums;
  --muted: #4a6370; --line: #dce5e7; --teal: #087762; --blue: #405aba;
}
main { width: min(94%, 1080px); margin: 36px auto 60px }
header, .heading, .row, .run, .statuses, ol, .legend {
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px;
}
header, .heading { justify-content: space-between }
h1, h2, h3, p, ol { margin: 0 }
h1 { font-size: clamp(26px, 4vw, 36px); letter-spacing: -.05em }
h1::before {
  content: ""; display: inline-block; height: .8em; width: .8em; margin-right: .4em;
  background: linear-gradient(90deg, var(--teal) 0 25%, transparent 25% 35%,
    var(--blue) 35% 60%, transparent 60% 70%, var(--teal) 70% 100%);
  border-radius: 3px;
}
h2 { font-size: 19px; letter-spacing: -.025em }
h3 { font-size: 15px; overflow-wrap: anywhere }
.heading { margin: 30px 0 12px }
p, small { color: var(--muted); font-size: 14px }
code { font: 13px/1.5 ui-monospace, Consolas, monospace; overflow-wrap: anywhere }
.card { background: white; border: 1px solid var(--line); border-radius: 14px }
.board { margin: 16px 0 10px; overflow: auto }
table { border-collapse: collapse; width: 100%; text-align: right }
th, td { padding: 14px 20px; font-size: 14px }
thead { color: var(--muted); background: #f8fafb }
thead th { font-size: 13px; font-weight: 600 }
tr > :first-child { text-align: left }
tbody tr { border-top: 1px solid var(--line) }
.best { background: #e8f7f1 }
.best th { box-shadow: inset 4px 0 var(--teal) }
.best small { color: #005946; font-size: 12px; margin-left: .6em }
.score { min-width: 90px; width: 22% }
.track { display: block; height: 6px; background: #dae3e6; border-radius: 6px; margin-top: 5px }
.track i { display: block; height: 100%; background: var(--teal); border-radius: inherit }
.track .whole { background: var(--blue) }
.legend { color: var(--muted); font-size: 13px }
.legend i { display: inline-block; width: 18px; height: 9px; margin-right: 5px; background: var(--teal) }
.legend .gap, .strip {
  background: repeating-linear-gradient(120deg, #f8e5d6 0 4px, #dda98a 4px 6px);
}
details + details { border-top: 1px solid var(--line) }
summary {
  padding: 14px 20px; cursor: pointer; list-style: none;
  display: grid; grid-template-columns: minmax(100px, 1fr) minmax(0, 3fr) 12px;
  align-items: center; gap: 12px; overflow-wrap: anywhere;
}
summary::-webkit-details-marker { display: none }
summary:hover, details[open] summary { background: #f7fafb }
summary:focus-visible { outline: 3px solid var(--blue); outline-offset: -3px }
summary::after {
  content: ""; width: 7px; height: 7px; border-right: 2px solid; border-bottom: 2px solid;
  transform: rotate(45deg);
}
details[open] summary::after { transform: rotate(225deg) }
.statuses { justify-content: flex-end; gap: 6px }
.badge { padding: 4px 9px; font-size: 12px; font-weight: 650; border-radius: 6px }
.intact { color: #005c47; background: #daf5eb }
.joined { color: #253f96; background: #e6ecff }
.budget { color: #89410c; background: #ffecd7 }
.rank { color: #662d86; background: #f5eaff }
.absent { color: #972e3a; background: #fce5e8 }
article { padding: 16px 20px; border-top: 1px dashed var(--line) }
.run { margin-bottom: 4px }
.run small { margin-left: auto }
.row { display: grid; grid-template-columns: minmax(140px, 1fr) 2fr 120px; margin-top: 10px }
.row small { text-align: right; font-size: 13px }
.strip { height: 16px; border-radius: 4px; position: relative; overflow: hidden }
.strip i { position: absolute; height: 100%; background: var(--teal) }
.strip::after {
  content: ""; position: absolute; inset: 0;
  background: linear-gradient(to left, #ffffffa6 1px, transparent 1px) 0 0/var(--step, 0) 100%;
}
ol { list-style: none; padding: 0; margin-top: 12px; gap: 5px }
li { color: var(--muted); font-size: 12px; background: #eef3f6; padding: 4px 8px; border-radius: 5px }
li code { font-size: inherit }
.plans { gap: 8px }
.plans li { background: white; border: 1px solid var(--line); padding: 9px 12px; font-size: 14px }
.plans b { color: #172f39 }
footer { margin-top: 12px }
@media (max-width: 680px) {
  main { margin-top: 18px }
  th, td { padding: 10px 6px; font-size: 12px }
  thead th { font-size: 12px }
  .score { min-width: 62px }
  .best small { display: block; margin: 0 }
  summary, article { padding: 12px }
  summary { grid-template-columns: 1fr 12px; gap: 7px }
  summary::after { grid-area: 1 / 2 }
  .statuses { grid-column: 1 / -1; justify-content: flex-start }
  .run small { margin-left: 0 }
  .row { grid-template-columns: 1fr 110px; gap: 4px }
  .row code { grid-column: 1 / -1 }
}
@media print {
  main { width: 100%; margin: 0 }
  body { print-color-adjust: exact }
  article { break-inside: avoid }
}
"""


def _quantity(value: int, noun: str) -> str:
    count = int(value)
    return f"{count:,} {noun}" + ("" if count == 1 else "s")


def _score(count: int, total: int, style: str = "") -> str:
    fraction = count / total if total else 0
    return (
        f'<td class="score">{count:,} / {total:,}'
        f'<span class="track"><i class="{style}" style="width:{fraction:.3%}"></i></span></td>'
    )


def _summary(run: dict, best: str) -> str:
    total = len(run["cases"])
    winner = run["label"] == best
    marker = "<small>Best</small>" if winner else ""
    return (
        f'<tr class="{"best" if winner else ""}">'
        f'<th scope="row">{escape(run["label"])}{marker}</th>'
        + _score(int(run["complete"]), total)
        + _score(int(run["intact"]), total, "whole")
        + f"<td>{int(run['words']):,}</td><td>{int(run['duplicates']):,}</td></tr>"
    )


def _location(item: dict) -> str:
    return (
        f"<code><bdi>{escape(item['source'])}</bdi> "
        f"[{int(item['start'])}, {int(item['end'])})</code>"
    )


def _span(span: dict) -> str:
    size = int(span["end"]) - int(span["start"])
    intervals = [(int(a), int(b)) for a, b in span["segments"]]
    # Draw intervals directly. Very long quotes need no extra elements per word.
    bars = "".join(
        f'<i style="left:{a / size:.6%};width:{(b - a) / size:.6%}"></i>' for a, b in intervals
    )
    covered = sum(b - a for a, b in intervals)
    if covered == size:
        state = "Intact" if span["intact"] else "Joined"
    else:
        state = "Partial" if covered else "Missing"
    positions = ", ".join(f"[{a}, {b})" for a, b in intervals) or "none"
    step = f' style="--step:{1 / size:.6%}"' if 0 < size <= 48 else ""
    return (
        f'<div class="row">{_location(span)}'
        f'<div class="strip" role="img" aria-label="Covered quote offsets {positions}"'
        f' title="Covered quote offsets {positions}"{step}>{bars}</div>'
        f"<small>{covered}/{size} · {state}</small></div>"
    )


def _badge(label: str, case: dict) -> str:
    status = case["status"]
    name, _ = _STATUS[status]
    return f'<span class="badge {escape(status)}">{escape(label)} · {name}</span>'


def _evidence(label: str, case: dict) -> str:
    _, diagnosis = _STATUS[case["status"]]
    rank, words = case.get("needed_rank"), case.get("needed_words")
    if case["status"] in ("rank", "budget") and rank is not None and words is not None:
        diagnosis += f" <strong>Full coverage needs top {int(rank):,} and {_quantity(words, 'word')}.</strong>"
    spans = "".join(_span(span) for span in case["spans"])
    chunks = "".join(
        f"<li><b>#{int(chunk['rank'])}</b> {_location(chunk)} "
        f"{'used' if chunk['used'] else 'skipped'}</li>"
        for chunk in case["chunks"]
    )
    ranks = (
        f'<ol aria-label="Ranked chunks">{chunks}</ol>' if chunks else "<p>No ranked chunks.</p>"
    )
    return f"""<article>
  <div class="run">
    <h3>{_badge(label, case)}</h3>
    <strong>{int(case["covered"]):,} / {_quantity(case["required"], "evidence word")}</strong>
    <small>{_quantity(case["words"], "word")} used · {_quantity(case["duplicates"], "duplicate")}</small>
  </div>
  <p>{diagnosis}</p>
  {spans}
  {ranks}
</article>"""


def _plans(report: dict) -> str:
    if "target_cases" not in report:
        return ""
    rows = []
    for run in report["runs"]:
        limits = " or ".join(
            f"top {int(item['top_k'])} with {_quantity(item['budget'], 'word')}"
            for item in run["options"]
        )
        rows.append(
            f"<li><b>{escape(run['label'])}</b> · {limits or 'Unreachable with these results'}</li>"
        )
    return (
        f'<div class="heading"><h2>Limits for {_quantity(report["target_cases"], "complete case")}</h2></div>'
        "<p>Smallest combinations of retrieval depth and word budget with the same ranked chunks.</p>"
        f'<ol class="plans">{"".join(rows)}</ol>'
    )


def render_html(report: dict) -> str:
    """Keep the original settings order when grouping evidence by case ID."""
    rows, details = [], []
    cases = {}
    for run in report["runs"]:
        rows.append(_summary(run, report["best"]))
        for case in run["cases"]:
            cases.setdefault(case["id"], []).append((run["label"], case))

    focus = next(
        (key for key, group in cases.items() if any(c["status"] != "intact" for _, c in group)),
        next(iter(cases), None),
    )
    for key, group in cases.items():
        labels = "".join(_badge(label, case) for label, case in group)
        body = "".join(_evidence(label, case) for label, case in group)
        details.append(
            f"<details{' open' if key == focus else ''}>"
            f"<summary><strong><bdi>{escape(key)}</bdi></strong>"
            f'<span class="statuses">{labels}</span></summary>{body}</details>'
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>RAG Span Lab · Evidence coverage</title>
<style>{_STYLE}</style>
</head>
<body>
<main>
<header>
  <h1>RAG Span Lab</h1>
  <p>Top {_quantity(report["top_k"], "chunk")} · {_quantity(report["budget"], "word")} per case</p>
</header>
<div class="card board" role="region" aria-label="Setting comparison" tabindex="0">
  <table aria-label="Evidence coverage and total context words">
    <thead><tr>
      <th scope="col">Setting</th><th scope="col">Complete cases</th>
      <th scope="col">Intact cases</th><th scope="col">Words used</th>
      <th scope="col">Duplicate words</th>
    </tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</div>
<p>Window settings give chunk size and overlap in words. Complete cases include every
required word. Intact cases also keep each quote together in at least one selected chunk.
Duplicate words count repeated source positions within each case. Totals cover all cases.</p>
{_plans(report)}
<div class="heading">
  <h2>Evidence by case</h2>
  <div class="legend"><span><i></i>In context</span><span><i class="gap"></i>Missing</span></div>
</div>
<div class="card">{"".join(details)}</div>
<footer><p>Open a case to compare settings. Each strip runs from the first word of the quote
to its last. Source ranges start at zero and exclude the end position.</p></footer>
</main>
</body>
</html>
"""
