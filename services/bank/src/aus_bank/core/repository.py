"""Queries against Mock AU Core Banking (SIMULATED).

Every function takes the CIF ID from the session, so a query can only ever return that
customer's rows. There is deliberately no "get customer" call: each tool reads only the
fields it needs.
"""

from typing import Any

Row = dict[str, Any]


async def list_accounts(conn, cif_id: str) -> list[Row]:
    rows = await conn.fetch(
        "SELECT account_no, slot, account_type, balance FROM bank.accounts"
        " WHERE cif_id = $1 ORDER BY slot",
        cif_id,
    )
    return [dict(r) for r in rows]


async def get_fixed_deposits(conn, cif_id: str) -> list[Row]:
    rows = await conn.fetch(
        "SELECT fd_id, principal, rate_pct, start_date, maturity_date FROM bank.fixed_deposits"
        " WHERE cif_id = $1 ORDER BY maturity_date",
        cif_id,
    )
    return [dict(r) for r in rows]


async def get_loans(conn, cif_id: str) -> list[Row]:
    rows = await conn.fetch(
        "SELECT loan_id, loan_type, outstanding, emi, emis_paid, emis_left, next_due_date"
        " FROM bank.loans WHERE cif_id = $1 ORDER BY loan_id",
        cif_id,
    )
    return [dict(r) for r in rows]


async def list_debit_cards(conn, cif_id: str) -> list[Row]:
    rows = await conn.fetch(
        "SELECT d.card_id, d.account_no, d.last4, d.card_type, d.status, d.ecom_on, d.pos_on,"
        " d.atm_on, a.account_type FROM bank.debit_cards d"
        " JOIN bank.accounts a USING (account_no) WHERE d.cif_id = $1 ORDER BY d.card_id",
        cif_id,
    )
    return [dict(r) for r in rows]


async def list_credit_cards(conn, cif_id: str) -> list[Row]:
    rows = await conn.fetch(
        "SELECT card_id, card_account_no, last4, card_type, status, outstanding, credit_limit,"
        " due_date, bill_date FROM bank.credit_cards WHERE cif_id = $1 ORDER BY card_id",
        cif_id,
    )
    return [dict(r) for r in rows]


async def recent_transactions(conn, cif_id: str, account_no: str, limit: int) -> list[Row]:
    rows = await conn.fetch(
        "SELECT txn_date, description, cr_dr, amount, product FROM bank.transactions"
        " WHERE cif_id = $1 AND account_no = $2 ORDER BY txn_date DESC, txn_id DESC LIMIT $3",
        cif_id, account_no, limit,
    )  # fmt: skip
    return [dict(r) for r in rows]


async def search_transactions(
    conn, cif_id: str, account_nos: list[str], cr_dr: str | None, low, high, since, until,
    contains: str | None,
) -> list[Row]:  # fmt: skip
    """Every transaction on the given accounts that passes the filters, newest first. The
    caller's own accounts only: cif_id is part of the WHERE clause, not just the account."""
    rows = await conn.fetch(
        "SELECT account_no, txn_date, description, cr_dr, amount, product"
        " FROM bank.transactions"
        " WHERE cif_id = $1 AND account_no = ANY($2::text[])"
        " AND ($3::text IS NULL OR cr_dr = $3)"
        " AND ($4::numeric IS NULL OR amount >= $4) AND ($5::numeric IS NULL OR amount <= $5)"
        " AND ($6::date IS NULL OR txn_date >= $6) AND ($7::date IS NULL OR txn_date <= $7)"
        " AND ($8::text IS NULL OR description ILIKE '%' || $8 || '%')"
        " ORDER BY txn_date DESC, txn_id DESC",
        cif_id, account_nos, cr_dr, low, high, since, until, contains,
    )  # fmt: skip
    return [dict(r) for r in rows]


async def accounts_with_credit(conn, cif_id: str, contains: str, until) -> list[str]:
    rows = await conn.fetch(
        "SELECT DISTINCT account_no FROM bank.transactions"
        " WHERE cif_id = $1 AND cr_dr = 'CR' AND description ILIKE '%' || $2 || '%'"
        " AND txn_date <= $3",
        cif_id, contains, until,
    )  # fmt: skip
    return [r["account_no"] for r in rows]


CARD_TABLES = {"debit": "bank.debit_cards", "credit": "bank.credit_cards"}
CARD_STATE_COLUMNS = {
    "debit": {"status", "ecom_on", "pos_on", "atm_on"},
    "credit": {"status"},
}


async def lock_card(conn, cif_id: str, kind: str, card_id: str) -> Row | None:
    """Read and lock the card row inside the caller's transaction."""
    columns = "card_id, last4, card_type, status" + (
        ", ecom_on, pos_on, atm_on" if kind == "debit" else ""
    )
    row = await conn.fetchrow(
        f"SELECT {columns} FROM {CARD_TABLES[kind]}"
        " WHERE cif_id = $1 AND card_id = $2 FOR UPDATE",
        cif_id, card_id,
    )  # fmt: skip
    return dict(row) if row else None


async def set_card_state(conn, cif_id: str, kind: str, card_id: str, **state: Any) -> Row:
    """Change status or channel switches and return the new row. Idempotent."""
    unknown = set(state) - CARD_STATE_COLUMNS[kind]
    if unknown:
        raise ValueError(f"cannot change {unknown} on a {kind} card")
    names = list(state)
    sets = ", ".join(f"{n} = ${i + 3}" for i, n in enumerate(names))
    row = await conn.fetchrow(
        f"UPDATE {CARD_TABLES[kind]} SET {sets}, updated_at = now()"
        " WHERE cif_id = $1 AND card_id = $2 RETURNING *",
        cif_id, card_id, *[state[n] for n in names],
    )  # fmt: skip
    if row is None:
        raise LookupError("card not found for this customer")
    return dict(row)


async def add_notification(conn, cif_id: str, call_id: str, kind: str, body: str) -> None:
    await conn.execute(
        "INSERT INTO control.notifications (cif_id, call_id, kind, body) VALUES ($1, $2, $3, $4)",
        cif_id, call_id, kind, body,
    )  # fmt: skip


_EARLIER = (
    " AND s.call_id <> $2 AND (s.channel LIKE 'eval%') = $3 AND {when} > now() - interval '30 days'"
)


async def past_handoffs(conn, cif_id: str, call_id: str, test_call: bool) -> list[Row]:
    """This customer's requests passed to a team on earlier calls, newest first."""
    rows = await conn.fetch(
        "SELECT (h.created_at AT TIME ZONE 'Asia/Kolkata')::date AS day, h.department, h.reason,"
        " h.status, h.packet->>'summary' AS summary"
        " FROM control.handoffs h JOIN control.sessions s USING (call_id)"
        " WHERE s.cif_id = $1"
        + _EARLIER.format(when="h.created_at")
        + " AND (h.packet->>'verified')::boolean"  # only what a verified caller asked for
        " ORDER BY h.created_at DESC LIMIT 3",
        cif_id, call_id, test_call,
    )  # fmt: skip
    return [dict(r) for r in rows]


async def last_call_lines(conn, cif_id: str, call_id: str, test_call: bool) -> list[Row]:
    """What the caller said on their last three calls, newest call first, as redacted when it was
    stored. "Do you know why I called last time?" (AU-20261229-011525)."""
    rows = await conn.fetch(
        "WITH calls AS (SELECT i.interaction_id, i.started_at FROM audit.interactions i"
        " JOIN control.sessions s USING (call_id) WHERE s.cif_id = $1"
        + _EARLIER.format(when="i.started_at")
        + " ORDER BY i.started_at DESC LIMIT 3)"
        " SELECT c.interaction_id, (c.started_at AT TIME ZONE 'Asia/Kolkata')::date AS day,"
        " t.text_redacted AS said FROM calls c JOIN audit.turns t USING (interaction_id)"
        " WHERE t.speaker = 'caller' ORDER BY c.started_at DESC, t.seq",
        cif_id, call_id, test_call,
    )  # fmt: skip
    return [dict(r) for r in rows]


async def past_card_actions(conn, cif_id: str, call_id: str, test_call: bool) -> list[Row]:
    """Card actions done for this customer on earlier calls, newest first."""
    rows = await conn.fetch(
        "SELECT (p.used_at AT TIME ZONE 'Asia/Kolkata')::date AS day, p.action, p.card_kind,"
        " p.result->>'reference' AS reference"
        " FROM control.pending_actions p JOIN control.sessions s USING (call_id)"
        " WHERE p.cif_id = $1"
        + _EARLIER.format(when="p.used_at")
        + " AND p.used_at IS NOT NULL AND p.result->>'reference' IS NOT NULL"
        " ORDER BY p.used_at DESC LIMIT 3",
        cif_id, call_id, test_call,
    )  # fmt: skip
    return [dict(r) for r in rows]
