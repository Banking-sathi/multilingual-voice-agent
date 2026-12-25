"""The console's customer data page: every simulated customer and what they hold. Read only.

Plain joins, no database view: it is one page, and the code shows what is left out. Like the
rest of the console it is masked: phone and account numbers are cut to their last four digits
in SQL, and birth dates are not selected at all.
"""

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from aus_bank.api.deps import DbDep, require_console_access
from aus_bank.demo_reset import DEMO_CIFS

router = APIRouter(
    prefix="/console/customers",
    tags=["console"],
    dependencies=[Depends(require_console_access)],
)


def _list(columns: str, table: str, order: str) -> str:
    """The customer's rows of one product, as a JSON list."""
    return (
        f"COALESCE((SELECT json_agg(p ORDER BY {order}) FROM (SELECT {columns}"
        f" FROM bank.{table} t WHERE t.cif_id = c.cif_id) p), '[]'::json)"
    )


CUSTOMERS_SQL = f"""
SELECT c.cif_id AS id, c.full_name AS name, right(c.mobile_last4, 4) AS phone_last4,
  c.preferred_language AS language, c.cif_id = ANY($1) AS test,
  {_list("slot, account_type AS type, right(account_no, 4) AS last4, balance",
         "accounts", "p.slot")} AS accounts,
  {_list("principal, rate_pct AS rate, start_date AS starts, maturity_date AS matures",
         "fixed_deposits", "p.matures")} AS deposits,
  {_list("loan_type AS type, outstanding, emi, emis_paid, emis_left, next_due_date AS due",
         "loans", "p.due")} AS loans,
  {_list("card_type AS type, last4, outstanding, credit_limit, due_date AS due, status",
         "credit_cards", "p.last4")} AS credit_cards,
  {_list("card_type AS type, last4, status, ecom_on, pos_on, atm_on",
         "debit_cards", "p.last4")} AS debit_cards
FROM bank.customers c
WHERE $2::text IS NULL OR c.cif_id = $2
ORDER BY array_position($1, c.cif_id), c.cif_id
"""  # fmt: skip

TRANSACTIONS_SQL = """
SELECT txn_date AS date, product, right(account_no, 4) AS last4, description, cr_dr, amount
FROM bank.transactions WHERE cif_id = $1 ORDER BY txn_date DESC, txn_id DESC LIMIT 200
"""


def _customer(row: Any) -> dict:
    return {k: json.loads(v) if k in PRODUCTS and isinstance(v, str) else v
            for k, v in dict(row).items()}  # fmt: skip


PRODUCTS = frozenset({"accounts", "deposits", "loans", "credit_cards", "debit_cards"})


@router.get("")
async def list_customers(db: DbDep) -> list[dict]:
    """Every customer with their products. The ones a visitor can call as come first."""
    async with db.acquire() as conn:
        rows = await conn.fetch(CUSTOMERS_SQL, list(DEMO_CIFS), None)
    return [_customer(r) for r in rows]


@router.get("/{cif_id}")
async def get_customer(cif_id: str, db: DbDep) -> dict:
    """One customer, with their transactions, newest first."""
    async with db.acquire() as conn:
        row = await conn.fetchrow(CUSTOMERS_SQL, list(DEMO_CIFS), cif_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no such customer")
        transactions = await conn.fetch(TRANSACTIONS_SQL, cif_id)
    return _customer(row) | {
        "transactions": [
            dict(t) | {"date": t["date"].isoformat(), "amount": float(t["amount"])}
            for t in transactions
        ]
    }
