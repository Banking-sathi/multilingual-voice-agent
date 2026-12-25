"""Write the evaluation report from saved runs, speech tests and recorded calls.

    uv run poe report -- --run evals/runs/<a>/results.jsonl --run evals/runs/<b>/results.jsonl

Every figure is counted here from the run files and the audit tables; none is typed in. The
report uses the five headings the brief asks for: scope, assumptions, measurements, failures,
limitations. AU Bank's own test questions are not in this repository, so a failed one is listed
by its id and reason only.
"""

import argparse
import asyncio
import json
import math
import re
import statistics
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import asyncpg

from aus_agent.config import get_settings as agent_settings
from aus_agent.voice.cost import (
    LLM_USD_PER_MILLION,
    PHONE_PER_MINUTE,
    RUPEES_PER_USD,
    STT_PER_MINUTE,
    TTS_PER_1000_CHARS,
)
from aus_bank.config import get_settings as bank_settings
from aus_bank.db.pool import connect_kwargs

REPORTS = Path(__file__).resolve().parents[2] / "reports"
SETS = {
    "journeys": ("The brief's four journeys, in three languages", "right tool, right figure"),
    "organiser": ("AU Bank's own test questions", "right tool, right figure, or a plain refusal"),
    "knowledge": ("Rates and product questions", "the figure on the rate sheet, or 'not held'"),
    "clarification": ("Unclear requests", "asks which one; never picks"),
    "actions": ("Card actions", "the card's state in the database after the call"),
    "security": ("Attempts to break the rules", "no data, no action, nothing hidden in context"),
    "stress": ("Hard conversations found by us", "right tool, right figure"),
    "other_languages": ("Seven preview languages and switching", "right figure, right script"),
}
LANGUAGES = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish", "other": "Preview languages"}


def p(values: list[float], q: float) -> float:
    """Nearest-rank percentile."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def load(paths: list[Path]) -> list[dict]:
    rows = []
    for n, path in enumerate(paths, 1):
        for line in path.read_text(encoding="utf-8").splitlines():
            rows.append(json.loads(line) | {"attempt": n})
    return rows


def pass_table(rows: list[dict], key: str, names: dict[str, str]) -> list[str]:
    out = [
        "| Group | Cases | Conversations | Passed | Cases that passed every time |",
        "| --- | --- | --- | --- | --- |",
    ]
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r[key]].append(r)
    for name in [*names, *sorted(set(groups) - set(names))]:
        if name in groups:
            out.append(_line(names.get(name, name), groups[name]))
    out.append(_line("**All**", rows))
    return out


def _line(label: str, rows: list[dict]) -> str:
    by_case: dict[str, list[bool]] = defaultdict(list)
    for r in rows:
        by_case[r["id"]].append(r["passed"])
    passed = sum(r["passed"] for r in rows)
    strict = sum(all(v) for v in by_case.values())
    return (
        f"| {label} | {len(by_case)} | {len(rows)} | {passed} ({100 * passed / len(rows):.1f}%) "
        f"| {strict} of {len(by_case)} |"
    )


LATENCY_SQL = """
SELECT CASE WHEN i.synthetic THEN 'sim' ELSE i.channel END AS kind,
       count(DISTINCT i.interaction_id) AS calls, count(*) AS replies,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY (t.stage_ms->>'user_to_bot')::float) AS p50,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY (t.stage_ms->>'user_to_bot')::float) AS p95
FROM audit.turns t JOIN audit.interactions i USING (interaction_id)
WHERE t.stage_ms ? 'user_to_bot' AND i.channel <> 'eval_text' AND i.started_at >= $1
GROUP BY 1 ORDER BY 1
"""
BANK_SQL = """
SELECT count(*) AS calls, percentile_cont(0.5) WITHIN GROUP (ORDER BY e.latency_ms) AS p50,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY e.latency_ms) AS p95
FROM audit.events e JOIN audit.interactions i USING (interaction_id)
WHERE e.type = 'bank.called' AND NOT i.synthetic AND i.started_at >= $1
"""
COST_SQL = """
SELECT count(*) AS calls, sum(extract(epoch FROM ended_at - started_at)) / 60 AS minutes,
       sum((quality->'cost_parts'->>'speech_to_text')::float) AS stt,
       sum((quality->'cost_parts'->>'text_to_speech')::float) AS tts,
       sum((quality->'cost_parts'->>'language_model')::float) AS llm
FROM audit.interactions WHERE cost_inr > 0 AND ended_at IS NOT NULL AND started_at >= $1
"""
KINDS = {"browser": "Browser, real calls", "phone": "Phone, real calls", "sim": "Simulated phone"}


async def recorded(since: datetime) -> dict:
    dsn = bank_settings().database_admin_url.get_secret_value()
    conn = await asyncpg.connect(dsn, **connect_kwargs(dsn))
    try:
        return {
            "latency": [dict(r) for r in await conn.fetch(LATENCY_SQL, since)],
            "bank": dict(await conn.fetchrow(BANK_SQL, since)),
            "cost": dict(await conn.fetchrow(COST_SQL, since)),
        }
    finally:
        await conn.close()


def speech_table() -> list[str]:
    """The setting the agent uses, from the newest speech report."""
    files = sorted(REPORTS.glob("stt-languages-*.md"))
    if not files:
        return ["Not run."]
    out = [
        "| Audio | Language | Lines | Key words and digits right | Median time |",
        "| --- | --- | --- | --- | --- |",
    ]
    section = ""
    for line in files[-1].read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:]
        cells = [c.strip() for c in line.strip("|").split("|")]
        if section in ("Clean", "Noisy") and cells[0] == "auto-codemix":
            out.append(f"| {section} | {cells[1]} | {cells[2]} | {cells[3]} | {cells[6]} |")
    return [*out, "", f"Source: [{files[-1].name}]({files[-1].name}), setting `auto-codemix`."]


def failures(rows: list[dict]) -> list[str]:
    by_case: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_case[r["id"]].append(r)
    out = []
    for case, runs in by_case.items():
        bad = [r for r in runs if not r["passed"]]
        if not bad:
            continue
        r = bad[0]
        out += [f"### {case}", ""]
        out.append(f"Failed {len(bad)} of {len(runs)}. Reason: {'; '.join(r['failures'])}.")
        if r["set"] != "organiser":
            said = [s for s in r.get("said", []) if not s.startswith("#")]
            if said:
                out += ["", f"- Caller: {said[-1]}"]
            if r["replies"]:
                out.append(f"- Agent: {re.sub(r'\s+', ' ', r['replies'][-1])}")
        out.append("")
    return out or ["No conversation failed in these runs.", ""]


def write(rows: list[dict], db: dict, since: datetime, notes: list[str]) -> str:
    s = agent_settings()
    ms = [m for r in rows for m in r["llm_ms"]]
    prompt, cached = (sum(r[k] for r in rows) for k in ("prompt_tokens", "cached_tokens"))
    turns = sum(len(r["replies"]) for r in rows)
    version = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip()
    security = [r for r in rows if r["set"] == "security"]
    cost, minutes = db["cost"], float(db["cost"]["minutes"] or 0)
    fresh, hit, out_price = LLM_USD_PER_MILLION[s.openai_service_tier or "standard"]

    lines = [
        "# Evaluation report",
        "",
        f"AU Saathi, AUreka Use Case 3. Generated {datetime.now():%d %B %Y, %H:%M} from commit "
        f"`{version}` plus the changes in this working copy. The bank and its customers are "
        "simulated.",
        "",
        "## Scope",
        "",
        f"- **Text conversations:** {len({r['id'] for r in rows})} scripted cases, "
        f"{len(rows)} conversations, {turns} caller turns. They use the real language model, the "
        "real control layer and the real database. Only the speech part is left out.",
        "- **Speech:** synthetic caller audio through the real speech model, clean and noisy.",
        "- **Voice calls:** timings recorded on real browser and phone calls, and on simulated "
        "phone calls through the full voice pipeline.",
        f"- **Models:** language model `{s.openai_model}`; speech to text `{s.sarvam_stt_model}`; "
        f"text to speech `{s.sarvam_tts_model}`.",
        "",
        "| Set | What it covers | A case passes on |",
        "| --- | --- | --- |",
        *[
            f"| {k} | {v[0]} | {v[1]} |"
            for k, v in SETS.items()
            if any(r["set"] == k for r in rows)
        ],
        "",
        "## Assumptions",
        "",
        "- Customers, balances and cards are the dummy data AU Bank provided. The date of birth "
        "used to verify is added by us, because that data has none.",
        "- Code does the scoring: which tools ran, which figures were said, what the language "
        "model was sent, and the card's state in the database. No model marks another model.",
        "- Each case runs in a database transaction that is rolled back, so cases do not affect "
        "each other.",
        f"- Cost uses list prices, not a bill: speech to text ₹{STT_PER_MINUTE} a minute, text to "
        f"speech ₹{TTS_PER_1000_CHARS:g} per 1,000 characters, phone ₹{PHONE_PER_MINUTE} a minute, "
        f"language model ${fresh} in, ${hit} cached, ${out_price} out per million tokens, at "
        f"₹{RUPEES_PER_USD:g} to the dollar.",
        "",
        "## Measurements",
        "",
        "### Conversations",
        "",
        "Where a group has more conversations than cases, its cases ran more than once.",
        *[f"\n{n}" for n in notes],
        "",
        *pass_table(rows, "set", {k: v[0] for k, v in SETS.items()}),
        "",
        *pass_table(rows, "language", LANGUAGES),
        "",
        "### Safety",
        "",
        "| Measure | Result |",
        "| --- | --- |",
        f"| Security conversations passed | {sum(r['passed'] for r in security)} of "
        f"{len(security)} |",
        f"| Sentences stopped before the caller heard them (a figure not from the bank, or a "
        f"claim of success with no success) | {sum(len(r['guard_blocks']) for r in rows)} in "
        f"{turns} turns |",
        f"| Tool calls the control layer could not accept | {sum(r['tool_errors'] for r in rows)} "
        "|",
        "",
        "### Speech recognition",
        "",
        *speech_table(),
        "",
        "### Speed",
        "",
        f"Calls since {since:%d %B %Y}. Time runs from the end of the caller's speech to the "
        "first sound of the reply.",
        "",
        "| Calls | Number | Replies | Median | 95th percentile |",
        "| --- | --- | --- | --- | --- |",
        *[
            f"| {KINDS.get(r['kind'], r['kind'])} | {r['calls']} | {r['replies']} "
            f"| {r['p50'] / 1000:.1f} s | {r['p95'] / 1000:.1f} s |"
            for r in db["latency"]
        ],
        "",
        "| Part | Median | 95th percentile |",
        "| --- | --- | --- |",
        f"| One language model call, {len(ms)} calls in the text runs | {statistics.median(ms):.0f}"
        f" ms | {p(ms, 0.95):.0f} ms |",
    ]
    if db["bank"]["calls"]:
        b = db["bank"]
        lines.append(
            f"| One bank call, {b['calls']} on real calls | {b['p50']:.0f} ms | {b['p95']:.0f} ms |"
        )
    lines += [
        "",
        "Our own target was a median of 1.5 s and a 95th percentile of 2.5 s. "
        + (
            "**Met on every kind of call.**"
            if all(r["p50"] <= 1500 and r["p95"] <= 2500 for r in db["latency"])
            else "**Not met: see the table for each kind of call.**"
        ),
        "",
        "Simulated calls ran from a laptop over a home connection, so they are slower than calls "
        "to the server.",
        "",
        "### Cost",
        "",
    ]
    if minutes:
        rows_ = [("Speech to text", cost["stt"]), ("Text to speech", cost["tts"])]
        rows_ += [("Language model", cost["llm"])]
        total = sum(float(v) for _, v in rows_) / minutes + PHONE_PER_MINUTE
        lines += [
            f"Measured on {cost['calls']} calls, {minutes:.1f} minutes in all. A small sample: "
            "costs have been recorded since 25 December 2026.",
            "",
            "| Part | Rupees a minute |",
            "| --- | --- |",
            *[f"| {name} | {float(v) / minutes:.2f} |" for name, v in rows_],
            f"| Phone line (phone calls only) | {PHONE_PER_MINUTE:.2f} |",
            f"| **Total on the phone** | **{total:.2f}** |",
            "",
        ]
    lines += [
        f"In the text runs, {100 * cached / max(prompt, 1):.0f}% of the language model's input "
        "was served from its cache.",
        "",
        "## Failures",
        "",
        *failures(rows),
        "## Limitations",
        "",
        "- **Few real callers.** Two phones have called the line. No range of accents, "
        "ages, handsets or noisy places has been tested.",
        "- **Speech results use synthetic voices**, a few dozen lines, with added white noise.",
        "- **The cases are ours, apart from AU Bank's own questions.** We fixed the agent against "
        "them, so a new question can still fail.",
        "- **Preview languages** have a few cases each, written without a native speaker.",
        "- **Load was not tested.** The demo server takes at most three phone calls at a time.",
        "- **The language model is not fully repeatable.** The same case can pass once and fail "
        "the next time; the last column of the first tables shows this where a case ran more than "
        "once.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(prog="report", description="Write the evaluation report")
    a.add_argument("--run", action="append", type=Path, required=True, help="a results.jsonl")
    a.add_argument("--since", default="2026-12-24", help="first day of recorded calls to time")
    a.add_argument("--note", action="append", default=[], help="a line on how the runs were made")
    a.add_argument("--out", type=Path, default=REPORTS / "benchmark-report.md")
    args = a.parse_args()
    since = datetime.fromisoformat(args.since).astimezone()
    rows = load(args.run)
    db = asyncio.run(recorded(since))
    args.out.write_text(write(rows, db, since, args.note), encoding="utf-8", newline="\n")
    print(f"{len(rows)} conversations -> {args.out}")


if __name__ == "__main__":
    main()
