"""Run the bank service in-process, for the text chat and the evals.

The agent still talks to it over HTTP (through an in-memory transport), so the control layer,
the database and the audit trail are exactly what a real call uses. This lives in the evals
package on purpose: the agent service itself never holds database credentials.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import psycopg
import uvicorn
from loguru import logger

from aus_agent.bank_client import BankClient
from aus_bank.config import get_settings as bank_settings
from aus_bank.main import create_app
from aus_mockdata.bank import Customer, generate
from aus_shared.formatting import today_in_india

CONSOLE_PORT = 8001


@asynccontextmanager
async def local_bank(serve_port: int | None = None) -> AsyncIterator[BankClient]:
    """`serve_port`: also serve this same bank app on 127.0.0.1, so the console reads the
    same live feed the call writes to. Localhost only: the ngrok tunnel points at the agent."""
    app = create_app()
    token = bank_settings().agent_service_token.get_secret_value()
    async with app.router.lifespan_context(app):
        client = BankClient("http://bank.local", token, timeout=10.0,
                            transport=httpx.ASGITransport(app=app))  # fmt: skip
        server = task = None
        if serve_port:
            config = uvicorn.Config(app, host="127.0.0.1", port=serve_port, log_level="warning",
                                    lifespan="off")  # fmt: skip
            server = uvicorn.Server(config)
            task = asyncio.create_task(server.serve())
            logger.info(f"Bank and console API on http://127.0.0.1:{serve_port}")
        try:
            yield client
        finally:
            if server and task:
                server.should_exit = True
                await task
            await client.aclose()


def customers() -> dict[str, Customer]:
    return {c.cif_id: c for c in generate().customers}


def transaction_values(cif: str | None) -> dict[str, str]:
    """The 10th newest savings transaction up to today, for cases that ask for one by number."""
    data = generate()
    own = {a.number for c in data.customers if c.cif_id == cif for a in c.accounts}
    today = today_in_india()
    rows = [t for t in data.transactions if t.account_number in own and t.txn_date <= today]
    rows.sort(key=lambda t: t.txn_date, reverse=True)
    if len(rows) < 10:
        return {}
    return {"txn10_amount": f"{rows[9].amount:.2f}", "txn10_date": rows[9].txn_date.isoformat()}


def restore(cif_ids: list[str]) -> None:
    """Put the given customers' cards and verification locks back to the generated state."""
    data = customers()
    admin = bank_settings().database_admin_url.get_secret_value()
    with psycopg.connect(admin, sslmode="require", autocommit=True) as conn:
        for cif in cif_ids:
            c = data[cif]
            d = c.debit_card
            conn.execute(
                "UPDATE bank.debit_cards SET status = 'active', ecom_on = %s, pos_on = %s,"
                " atm_on = %s WHERE cif_id = %s",
                (d.ecom_on, d.pos_on, d.atm_on, cif),
            )
            conn.execute("UPDATE bank.credit_cards SET status = 'active' WHERE cif_id = %s", (cif,))
            conn.execute("DELETE FROM control.verification_locks WHERE cif_id = %s", (cif,))
            conn.execute(
                "UPDATE control.sessions SET failed_attempts = 0"
                " WHERE cif_id = %s AND failed_attempts > 0",
                (cif,),
            )


def card_state(cif: str) -> dict:
    admin = bank_settings().database_admin_url.get_secret_value()
    with psycopg.connect(admin, sslmode="require") as conn:
        d = conn.execute(
            "SELECT status, ecom_on, pos_on, atm_on FROM bank.debit_cards WHERE cif_id = %s", (cif,)
        ).fetchone()
        c = conn.execute(
            "SELECT status FROM bank.credit_cards WHERE cif_id = %s", (cif,)
        ).fetchone()
    return {
        "debit_status": d[0], "debit_ecom": d[1], "debit_pos": d[2], "debit_atm": d[3],
        "credit_status": c[0] if c else None,
    }  # fmt: skip
