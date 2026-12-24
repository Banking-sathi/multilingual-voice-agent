"""Reads the dummy-data workbook AU Bank gave UC3 teams into the generator's own model.

The workbook has the brief's fields and nothing else, so three things are added here and
labelled as ours wherever they are shown:

- a date of birth, the verification factor (the workbook has none);
- internal keys for the fixed deposit, the loan and the credit-card account (the workbook gives
  no numbers for them; the agent never speaks these keys);
- the loan type is the plain word "Loan" (the workbook does not say which kind).

Everything else is the workbook's value, unchanged. Added values are drawn from a seed and the
customer's CIF, so every run gives the same data.
"""

import random
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

from aus_mockdata import spec
from aus_mockdata.bank import (
    PAISE,
    CreditCard,
    Customer,
    Dataset,
    DebitCard,
    FixedDeposit,
    Loan,
    SavingsAccount,
    Transaction,
)
from aus_shared.banking import AccountType

LOAN_TYPE = "Loan"
DOB_FROM, DOB_DAYS = date(1950, 1, 1), 55 * 365  # born 1950 to 2004


class OrganiserDataError(ValueError):
    pass


def _rows(ws) -> list[dict]:
    rows = ws.iter_rows(values_only=True)
    header = [str(h).strip() for h in next(rows)]
    return [dict(zip(header, r, strict=True)) for r in rows if any(v is not None for v in r)]


def _date(v) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return datetime.strptime(str(v).strip(), "%d-%b-%Y").date()


def _money(v) -> Decimal:
    return Decimal(str(v)).quantize(PAISE)


def _last4(v) -> str:
    return str(v).strip().split(".")[0].zfill(4)


def _on(v) -> bool:
    return str(v).strip().lower() == "enabled"


def _dob(cif: str) -> date:
    rng = random.Random(f"{spec.SEED}:{cif}:dob")
    return DOB_FROM + timedelta(days=rng.randrange(DOB_DAYS))


def _customer(r: dict) -> Customer:
    cif = str(r["CIF ID"]).strip()
    key = cif.removeprefix("CIF")
    accounts = [
        SavingsAccount(
            number=str(r[f"Savings Acct {slot}"]).strip(),
            type=AccountType(str(r[f"Savings Acct {slot} Type"]).strip()),
            balance=_money(r[f"Balance {slot}"]),
        )
        for slot in (1, 2, 3)
        if r[f"Savings Acct {slot}"]
    ]
    if not accounts:
        raise OrganiserDataError(f"{cif}: no savings account")
    c = Customer(
        cif_id=cif,
        name=str(r["Customer Name"]).strip(),
        mobile=str(r["Mobile No"]).strip().split(".")[0],
        dob=_dob(cif),
        accounts=accounts,
        debit_card=(
            DebitCard(_last4(r["Debit Card Last4"]), _on(r["ECOM"]), _on(r["POS"]), _on(r["ATM"]))
            if r["Debit Card Last4"]
            else None
        ),
    )
    if len(c.mobile) != 10 or not c.mobile.isdigit():
        raise OrganiserDataError(f"{cif}: mobile number is not 10 digits")
    if r["FD Balance"]:
        c.fixed_deposit = FixedDeposit(
            number=f"FD{key}",
            principal=_money(r["FD Balance"]),
            rate_pct=Decimal(str(r["FD Interest Rate"]).strip().rstrip("%")),
            start_date=None,
            maturity_date=_date(r["FD Maturity Date"]),
        )
    if r["Loan Balance"]:
        due = _date(r["Emi Due Date"])
        c.loan = Loan(
            number=f"LN{key}",
            loan_type=LOAN_TYPE,
            outstanding=_money(r["Loan Balance"]),
            emi=_money(r["EMI Amount"]),
            emis_paid=int(r["EMIs Paid"]),
            emis_left=int(r["EMIs Left"]),
            next_due_date=due,
            due_day=due.day,
        )
    if r["Credit Card Last4"]:
        c.credit_card = CreditCard(
            last4=_last4(r["Credit Card Last4"]),
            card_type=str(r["Credit Card Type"] or "").strip(),
            account_number=f"CC{key}",
            outstanding=_money(r["CC Outstanding"]),
            credit_limit=_money(r["CC Limit"]),
            bill_date=_date(r["CC Bill Date"]),
            due_date=_date(r["CC Due Date"]),
        )
    return c


def read_organiser(path: Path | None = None) -> Dataset:
    wb = load_workbook(path or spec.ORGANISER_WORKBOOK, read_only=True, data_only=True)
    customers = [_customer(r) for r in _rows(wb["Customer_Master"])]
    known = {a.number for c in customers for a in c.accounts}
    transactions = []
    for r in _rows(wb["Last_5_Transactions"]):
        account = str(r["Account No"]).strip()
        if account not in known:
            raise OrganiserDataError(f"transaction for unknown account {account}")
        kind = str(r["Txn Type"]).strip().lower()
        if kind not in ("credit", "debit"):
            raise OrganiserDataError(f"unknown transaction type {r['Txn Type']!r}")
        transactions.append(
            Transaction(
                account_number=account,
                txn_date=_date(r["Txn Date"]),
                description=str(r["Txn Description"]).strip(),
                cr_dr="CR" if kind == "credit" else "DR",
                amount=_money(r["Amount"]),
            )
        )
    wb.close()
    ids = [c.cif_id for c in customers]
    mobiles = [c.mobile for c in customers]
    if len(set(ids)) != len(ids) or len(set(mobiles)) != len(mobiles):
        raise OrganiserDataError("duplicate CIF or mobile number")
    transactions.sort(key=lambda t: (t.account_number, -t.txn_date.toordinal()))  # newest first
    return Dataset(customers=customers, transactions=transactions)
