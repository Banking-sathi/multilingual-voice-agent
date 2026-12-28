"""Is the system sound right now? Read-only checks of the data, the records and the live site.

    uv run poe system-check                                     # database and knowledge base
    uv run poe system-check --site https://au-sathi.prashantsh.in   # and the public site

Every query runs in a read-only transaction as the service's own role, and no model is called,
so it costs nothing and is safe while people are calling. Exit code 1 if anything failed.
"""

import argparse
import asyncio
import json
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import asyncpg
import httpx

from aus_bank.audit.chain import verify_chain
from aus_bank.config import get_settings
from aus_bank.db.pool import connect_kwargs
from aus_bank.security.pii import PiiKeys
from aus_mockdata.kb import build
from aus_mockdata.loader import COLUMNS, LOAD_ORDER, build_rows
from aus_mockdata.spec import KB_BUILT

PASS, WARN, FAIL = "ok", "WARN", "FAIL"
CARD_STATE = {"status", "ecom_on", "pos_on", "atm_on"}  # changed by calls: compared on its own


@dataclass
class Finding:
    level: str
    name: str
    detail: str = ""


def expect_zero(name: str, count: int, level: str = FAIL, detail: str = "") -> Finding:
    return Finding(PASS if count == 0 else level, name, "" if count == 0 else f"{count} {detail}")


# name, level when it is not zero, what the number counts, query
ZERO_CHECKS = (
    ("Every transaction belongs to its account's owner", FAIL, "transactions",
     "SELECT count(*) FROM bank.transactions t WHERE NOT EXISTS (SELECT 1 FROM ("
     " SELECT account_no AS n, cif_id FROM bank.accounts UNION ALL"
     " SELECT fd_id, cif_id FROM bank.fixed_deposits UNION ALL"
     " SELECT loan_id, cif_id FROM bank.loans UNION ALL"
     " SELECT card_account_no, cif_id FROM bank.credit_cards) p"
     " WHERE p.n = t.account_no AND p.cif_id = t.cif_id)"),
    ("Every debit card belongs to its account's owner", FAIL, "cards",
     "SELECT count(*) FROM bank.debit_cards d JOIN bank.accounts a USING (account_no)"
     " WHERE a.cif_id <> d.cif_id"),
    ("No customer has two cards with the same last four digits", WARN, "pairs",
     "SELECT count(*) FROM (SELECT cif_id, last4 FROM (SELECT cif_id, last4 FROM bank.debit_cards"
     " UNION ALL SELECT cif_id, last4 FROM bank.credit_cards) c GROUP BY 1, 2"
     " HAVING count(*) > 1) x"),
    ("No impossible amounts", FAIL, "rows",
     "SELECT (SELECT count(*) FROM bank.accounts WHERE balance < 0)"
     " + (SELECT count(*) FROM bank.credit_cards WHERE outstanding < 0 OR credit_limit <= 0"
     "    OR outstanding > credit_limit)"
     " + (SELECT count(*) FROM bank.loans WHERE outstanding < 0 OR emi <= 0)"
     " + (SELECT count(*) FROM bank.fixed_deposits WHERE principal <= 0 OR rate_pct <= 0)"),
    ("Every card has a saved starting state for the demo reset", FAIL, "cards",
     "SELECT count(*) FROM (SELECT card_id FROM bank.debit_cards UNION ALL"
     " SELECT card_id FROM bank.credit_cards) c WHERE NOT EXISTS"
     " (SELECT 1 FROM bank.card_baseline b WHERE b.card_id = c.card_id)"),
    ("Cards are as loaded (a call may have changed one)", WARN, "cards changed",
     "SELECT (SELECT count(*) FROM bank.debit_cards d JOIN bank.card_baseline b USING (card_id)"
     " WHERE (d.status, d.ecom_on, d.pos_on, d.atm_on) IS DISTINCT FROM"
     " (b.status, b.ecom_on, b.pos_on, b.atm_on)) + (SELECT count(*) FROM bank.credit_cards k"
     " JOIN bank.card_baseline b USING (card_id) WHERE k.status <> b.status)"),
    ("Every completed card action is in the audit trail", FAIL, "actions",
     "SELECT count(*) FROM control.pending_actions p JOIN control.sessions s USING (call_id)"
     " WHERE p.result->>'reference' IS NOT NULL AND s.ended_at IS NOT NULL AND NOT EXISTS"
     " (SELECT 1 FROM audit.events e WHERE e.interaction_id = s.interaction_id"
     " AND e.type = 'action.executed'"
     " AND e.result_summary->>'reference' = p.result->>'reference')"),
    ("No reference number was used twice", FAIL, "references",
     "SELECT count(*) FROM (SELECT result_summary->>'reference' FROM audit.events"
     " WHERE type = 'action.executed' GROUP BY 1 HAVING count(*) > 1) x"),
    ("No caller line holds five or more digits in a row", FAIL, "lines",
     "SELECT count(*) FROM audit.turns WHERE speaker = 'caller'"
     " AND text_redacted ~ '[0-9०-९]{5,}'"),
    ("Every ended call has its closing record", FAIL, "calls",
     "SELECT count(*) FROM audit.interactions i WHERE ended_at IS NOT NULL AND (disposition"
     " IS NULL OR NOT EXISTS (SELECT 1 FROM audit.events e"
     " WHERE e.interaction_id = i.interaction_id AND e.type = 'call.ended'))"),
    ("No call was left open", WARN, "calls older than an hour",
     "SELECT count(*) FROM audit.interactions WHERE ended_at IS NULL"
     " AND started_at < now() - interval '1 hour'"),
    ("No handover is still ringing", WARN, "handovers older than an hour",
     "SELECT count(*) FROM control.handoffs WHERE status = 'ringing'"
     " AND created_at < now() - interval '1 hour'"),
    ("No customer is locked out", WARN, "customers",
     "SELECT count(*) FROM control.verification_locks WHERE locked_until > now()"),
    ("No bank error on a real call in the last 7 days", WARN, "errors",
     "SELECT count(*) FROM audit.events e JOIN audit.interactions i USING (interaction_id)"
     " WHERE e.type = 'error' AND NOT i.synthetic AND e.ts > now() - interval '7 days'"),
)  # fmt: skip


def differences(want: list[tuple], got: list[tuple]) -> int:
    """Rows in one list and not the other. 7.5 and 7.50 are equal, as in the database."""
    def key(row: tuple) -> tuple:
        return tuple(bytes(v) if isinstance(v, memoryview) else v for v in row)

    return len(set(map(key, want)) ^ set(map(key, got))) + abs(len(want) - len(got))


async def check_workbook(conn, keys: PiiKeys) -> Finding:
    """The database holds exactly the workbook's rows (card state and encrypted copies apart)."""
    rows, wrong = build_rows(None, keys), {}
    for table in LOAD_ORDER:
        cols = [c for c in COLUMNS[table] if c not in CARD_STATE and not c.endswith("_enc")]
        at = [COLUMNS[table].index(c) for c in cols]
        want = [tuple(r[i] for i in at) for r in rows[table]]
        got = [tuple(r) for r in await conn.fetch(f"SELECT {', '.join(cols)} FROM bank.{table}")]
        if n := differences(want, got):
            wrong[table] = n
    total = sum(len(rows[t]) for t in LOAD_ORDER)
    name = f"The database matches the workbook ({total:,} rows)"
    return Finding(FAIL if wrong else PASS, name, f"differs: {wrong}" if wrong else "")


def audit_findings(chains: dict[str, list[dict]], salt: bytes) -> list[Finding]:
    """The tamper check on every call, and a clear yes before every action."""
    broken = [i for i, events in chains.items() if not verify_chain(salt, events)[0]]
    unasked = []
    for interaction_id, events in chains.items():
        said_yes = False
        for e in events:
            if e["type"] == "confirmation.received":
                said_yes = (e["result_summary"] or {}).get("reply") == "yes"
            elif e["type"] == "action.executed":
                if not said_yes:
                    unasked.append(interaction_id)
                said_yes = False  # one yes, one action
    count = sum(len(e) for e in chains.values())
    return [
        Finding(FAIL if broken else PASS,
                f"The audit chain is unbroken ({len(chains):,} calls, {count:,} events)",
                ", ".join(broken[:5])),
        Finding(FAIL if unasked else PASS, "Every card action followed a clear yes",
                ", ".join(unasked[:5])),
    ]  # fmt: skip


async def read_chains(conn) -> dict[str, list[dict]]:
    chains: dict[str, list[dict]] = defaultdict(list)
    for r in await conn.fetch("SELECT * FROM audit.events ORDER BY interaction_id, seq"):
        e = dict(r)
        for k in ("args_masked", "result_summary"):
            e[k] = json.loads(e[k]) if e[k] else None
        chains[e["interaction_id"]].append(e)
    return chains


def check_kb() -> Finding:
    """kb/built is what kb/source builds to today, so no answer comes from an old file."""
    with tempfile.TemporaryDirectory() as tmp:
        build(built=Path(tmp) / "built")
        fresh = {p.name: p.read_text("utf-8") for p in (Path(tmp) / "built").iterdir()}
    built = {p.name: p.read_text("utf-8") for p in KB_BUILT.iterdir()}
    stale = [name for name, text in fresh.items() if built.get(name) != text]
    return Finding(FAIL if stale else PASS, "The knowledge base is built from its source",
                   f"run poe kb-build: {', '.join(stale)}" if stale else "")  # fmt: skip


# path, statuses that are right for someone with no password
SITE = (
    ("/ready", {200}), ("/app/", {200}), ("/try/customers", {200}),
    ("/console/interactions", {401}), ("/demo/sms", {401}), ("/demo/bindings", {401}),
    ("/plivo/answer", {403}), ("/session/start", {404}), ("/tools/get_rate", {404}),
    ("/docs", {404}), ("/.env", {404}), ("/.git/config", {404}),
)  # fmt: skip


async def check_site(base: str) -> list[Finding]:
    async with httpx.AsyncClient(base_url=base.rstrip("/"), timeout=10) as http:

        async def one(path: str, right: set[int]) -> Finding:
            try:
                status = (await http.get(path)).status_code
                detail = "" if status in right else f"answered {status}"
            except httpx.HTTPError as exc:
                detail = type(exc).__name__
            what = "open" if 200 in right else "closed to the public"
            return Finding(FAIL if detail else PASS, f"{path} is {what}", detail)

        return list(await asyncio.gather(*(one(path, right) for path, right in SITE)))


async def run(site: str | None) -> list[Finding]:
    inside = check_inside()
    if not site:
        return await inside
    found, outside = await asyncio.gather(inside, check_site(site))
    return found + outside


async def check_inside() -> list[Finding]:
    s = get_settings()
    dsn = s.database_url.get_secret_value()
    findings = [check_kb()]
    conn = await asyncpg.connect(dsn, **connect_kwargs(dsn))
    try:
        async with conn.transaction(readonly=True):
            findings.append(await check_workbook(conn, PiiKeys.from_settings(s)))
            for name, level, what, sql in ZERO_CHECKS:
                findings.append(expect_zero(name, await conn.fetchval(sql), level, what))
            salt = s.audit_hash_salt.get_secret_value().encode()
            findings += audit_findings(await read_chains(conn), salt)
    finally:
        await conn.close()
    return findings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", help="also check this public address")
    findings = asyncio.run(run(parser.parse_args().site))
    for f in findings:
        print(f"{f.level:<5} {f.name}" + (f": {f.detail}" if f.detail else ""))
    failed, warned = (sum(f.level == x for f in findings) for x in (FAIL, WARN))
    print(f"\n{len(findings)} checks: {failed} failed, {warned} to look at")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
