"""Export one test call's audit trail as a document, with its hash chain checked.

    uv run poe audit-export -- AU-20261225-003520

Only eval and simulated calls can be exported: a real caller's record stays in the database.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

import asyncpg

from aus_bank.audit.chain import HASHED_FIELDS, verify_chain
from aus_bank.config import get_settings
from aus_bank.db.pool import connect_kwargs

OUT = Path(__file__).resolve().parents[2] / "reports" / "sample-audit-trail.md"
CHANNELS = {
    "eval_audio": "simulated phone call through the full voice pipeline",
    "eval_text": "typed test conversation, through the same agent and control layer as a call",
}
SPEAKERS = {"caller": "Caller", "agent": "Agent", "human": "Colleague"}


def _json(value):
    return json.loads(value) if isinstance(value, str) else value


def _cell(value) -> str:
    """A dict as 'key: value' pairs, safe inside a Markdown table."""
    if not value:
        return ""
    if isinstance(value, dict):
        value = ", ".join(
            f"{k}: {', '.join(map(str, v)) if isinstance(v, list) else v}"
            for k, v in value.items()
            if v not in (None, "", [])
        )
    return str(value).replace("|", "/").replace("\n", " ")


async def export(interaction_id: str) -> str:
    s = get_settings()
    dsn = s.database_admin_url.get_secret_value()
    conn = await asyncpg.connect(dsn, **connect_kwargs(dsn))
    try:
        i = await conn.fetchrow(
            "SELECT * FROM audit.interactions WHERE interaction_id = $1", interaction_id
        )
        if i is None or not i["synthetic"]:
            raise SystemExit("No such test call. Only eval and simulated calls can be exported.")
        turns = await conn.fetch(
            "SELECT ts, speaker, text_redacted FROM audit.turns WHERE interaction_id = $1"
            " ORDER BY seq",
            interaction_id,
        )
        rows = await conn.fetch(
            f"SELECT {', '.join(HASHED_FIELDS)}, prev_hash, hash FROM audit.events"
            " WHERE interaction_id = $1 ORDER BY seq",
            interaction_id,
        )
    finally:
        await conn.close()

    events = [
        {k: _json(v) if k in ("args_masked", "result_summary") else v for k, v in dict(r).items()}
        for r in rows
    ]
    salt = s.audit_hash_salt.get_secret_value().encode()
    intact, _ = verify_chain(salt, events)
    if not intact:
        raise SystemExit("The hash chain does not verify: not exported.")
    # The same check on a changed copy, to show that it notices.
    changed = [dict(e) for e in events]
    at = next(
        (n for n, e in enumerate(changed) if e["type"] == "action.executed"), len(changed) // 2
    )
    changed[at]["reason"] = "edited"
    noticed, bad_seq = verify_chain(salt, changed)

    record = [
        ("Interaction", interaction_id),
        ("Channel", CHANNELS.get(i["channel"], i["channel"])),
        ("Started (UTC)", f"{i['started_at']:%d %B %Y, %H:%M:%S}"),
        ("Length", f"{(i['ended_at'] - i['started_at']).total_seconds():.0f} s"),
        ("Caller", i["caller_masked"]),
        ("Languages", ", ".join(i["languages"])),
        ("What the caller needed", ", ".join(_json(i["intents"])).replace("_", " ")),
        ("Verified to", f"L{i['auth_level_max']} ({i['auth_method']})"),
        ("Outcome", i["disposition"]),
        ("Actions done", "; ".join(_cell(a) for a in _json(i["actions"])) or "none"),
        ("Summary, written by code", i["summary"]),
        ("Estimated cost", f"₹{i['cost_inr']}" if i["cost_inr"] is not None else "not recorded"),
    ]
    lines = [
        "# Sample audit trail",
        "",
        f"One {CHANNELS.get(i['channel'], i['channel'])}, as the audit tables hold it. "
        "The customer is dummy data. Digits typed on the keypad are not here because they are "
        "never written down: the trail records only that a check passed or failed.",
        "",
        "## The record",
        "",
        "| Field | Value |",
        "| --- | --- |",
        *[f"| {k} | {_cell(v)} |" for k, v in record],
        "",
        "## What was said",
        "",
        *(
            ["In a typed test the words are saved together at the end, so their times are close."]
            if i["channel"] == "eval_text"
            else []
        ),
        "",
        "| Time | Who | Words |",
        "| --- | --- | --- |",
        *[
            f"| {t['ts']:%H:%M:%S} | {SPEAKERS.get(t['speaker'], t['speaker'])} "
            f"| {_cell(t['text_redacted'])} |"
            for t in turns
        ],
        "",
        "## What was decided and done",
        "",
        "Each event is written before the step it allows. `L0` to `L3` is how far the caller was "
        "verified at that moment.",
        "",
        "| No. | Time | By | Event | Tool | Decision | Level | Detail | Hash |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for e in events:
        decision = " ".join(str(x) for x in (e["decision"], e["reason"]) if x)
        detail = "; ".join(x for x in (_cell(e["args_masked"]), _cell(e["result_summary"])) if x)
        lines.append(
            f"| {e['seq']} | {e['ts']:%H:%M:%S} | {e['actor']} | {e['type']} | {e['tool'] or ''} "
            f"| {decision} | {'' if e['auth_level'] is None else 'L' + str(e['auth_level'])} "
            f"| {detail} | `{bytes(e['hash']).hex()[:10]}` |"
        )
    lines += [
        "",
        "## Check that nothing was changed",
        "",
        f"Each hash covers its event and the hash before it. All {len(events)} hashes were "
        "recomputed for this export and match.",
        "",
        f"As a test, one word was changed in a copy of event {events[at]['seq']}. The check "
        + (
            f"then failed at event {bad_seq}, as it should."
            if not noticed
            else "did not notice, which is a fault."
        ),
        "",
        "The console does the same check for any call: open the call under **Interactions** and "
        "press **Verify audit chain**.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(prog="audit-export", description="Export a test call's audit trail")
    a.add_argument("interaction_id")
    a.add_argument("--out", type=Path, default=OUT)
    args = a.parse_args()
    args.out.write_text(asyncio.run(export(args.interaction_id)), encoding="utf-8", newline="\n")
    print(f"Written to {args.out}")


if __name__ == "__main__":
    main()
