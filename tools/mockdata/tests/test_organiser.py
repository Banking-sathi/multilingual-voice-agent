"""The reader for the dummy-data workbook AU Bank provided, on a small made-up file in the same
layout. The real file is not in git, so these tests never need it."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from cryptography.fernet import Fernet
from openpyxl import Workbook

from aus_bank.security.pii import PiiKeys
from aus_mockdata.loader import build_rows
from aus_mockdata.organiser import OrganiserDataError, read_organiser
from aus_mockdata.workbook import write_workbook

MASTER = [
    "Customer Name", "Mobile No", "CIF ID", "Savings Acct 1", "Savings Acct 1 Type", "Balance 1",
    "Savings Acct 2", "Savings Acct 2 Type", "Balance 2", "Savings Acct 3", "Savings Acct 3 Type",
    "Balance 3", "FD Balance", "FD Interest Rate", "FD Maturity Date", "Loan Balance",
    "EMI Amount", "EMIs Paid", "EMIs Left", "Emi Due Date", "Debit Card Last4", "ECOM", "POS",
    "ATM", "Credit Card Last4", "Credit Card Type", "CC Outstanding", "CC Limit", "CC Due Date",
    "CC Bill Date",
]  # fmt: skip
FULL = [
    "Asha Rao", 9000000001, "CIF100001", "10020030001", "Digital", 946213, "10020030002",
    "Royale", 439895, None, None, None, 2337433, "6.62%", "14-May-2028", 246493, 9164, 15, 37,
    datetime(2027, 9, 9), "0257", "Disabled", "Enabled", "Disabled", "0106", "Zenith+", 110785,
    200000, datetime(2026, 12, 15), "23-May-2026",
]  # fmt: skip
BARE = [
    "Ravi Jain", 9000000002, "CIF100002", "10020030003", "BSBDA", 1200, None, None, None, None,
    None, None, None, None, None, None, None, None, None, None, None, None, None, None, "0496",
    None, 143019, 200000, datetime(2026, 10, 24), "25-Nov-2026",
]  # fmt: skip
TXNS = [
    ("10020030001", "30-Jan-2026", "Dividend Credit", "Credit", 15672),
    ("10020030001", "10-Feb-2026", "NEFT Transfer", "Debit", 43382),
    ("10020030003", "05-Apr-2026", "Salary Credit", "Credit", 820),
]


def _file(tmp_path, master=(FULL, BARE), txns=TXNS):
    wb = Workbook()
    ws = wb.active
    ws.title = "Customer_Master"
    ws.append(MASTER)
    for row in master:
        ws.append(row)
    ws = wb.create_sheet("Last_5_Transactions")
    ws.append(["Account No", "Txn Date", "Txn Description", "Txn Type", "Amount"])
    for row in txns:
        ws.append(row)
    path = tmp_path / "provided.xlsx"
    wb.save(path)
    return path


def test_provided_values_are_kept_and_gaps_are_filled_the_same_way_each_time(tmp_path):
    ds = read_organiser(_file(tmp_path))
    full, bare = ds.customers
    assert (full.cif_id, full.name, full.mobile) == ("CIF100001", "Asha Rao", "9000000001")
    assert [(a.number, a.type.value, a.balance) for a in full.accounts] == [
        ("10020030001", "Digital", Decimal("946213.00")),
        ("10020030002", "Royale", Decimal("439895.00")),
    ]
    fd, loan, cc, dc = full.fixed_deposit, full.loan, full.credit_card, full.debit_card
    assert (fd.principal, fd.rate_pct, fd.maturity_date) == (
        Decimal("2337433.00"), Decimal("6.62"), date(2028, 5, 14),
    )  # fmt: skip
    assert fd.start_date is None  # not in the file, so not invented
    assert (loan.loan_type, loan.emis_left, loan.next_due_date) == ("Loan", 37, date(2027, 9, 9))
    assert (dc.last4, dc.ecom_on, dc.pos_on, dc.atm_on) == ("0257", False, True, False)
    assert (cc.last4, cc.card_type, cc.bill_date) == ("0106", "Zenith+", date(2026, 5, 23))
    # what we add: a date of birth, and keys nobody is told
    assert date(1950, 1, 1) <= full.dob <= date(2005, 1, 1)
    assert full.dob == read_organiser(_file(tmp_path)).customers[0].dob
    assert not fd.number.isdigit() and not loan.number.isdigit()

    assert bare.debit_card is None and bare.fixed_deposit is None and bare.loan is None
    assert bare.credit_card.card_type == ""
    assert [(t.account_number, t.cr_dr) for t in ds.transactions] == [
        ("10020030001", "DR"),
        ("10020030001", "CR"),
        ("10020030003", "CR"),
    ]  # fmt: skip  (newest first within an account)


def test_it_goes_through_our_workbook_and_loader(tmp_path):
    pii_keys = PiiKeys(hash_key=b"k", fernet_key=Fernet.generate_key())
    ours = tmp_path / "ours.xlsx"
    write_workbook(read_organiser(_file(tmp_path)), ours)
    rows = build_rows(ours, pii_keys)
    assert len(rows["customers"]) == 2 and len(rows["accounts"]) == 3
    assert len(rows["debit_cards"]) == 1  # the customer without a card gets no row
    assert [r[3] for r in rows["credit_cards"]] == ["Zenith+", ""]
    assert rows["fixed_deposits"][0][4] is None  # no booking date
    assert {r[6] for r in rows["transactions"]} == {"savings"}


def test_a_transaction_for_an_unknown_account_stops_the_load(tmp_path):
    bad = [*TXNS, ("99999999999", "05-Apr-2026", "UPI Transfer", "Debit", 10)]
    with pytest.raises(OrganiserDataError, match="unknown account"):
        read_organiser(_file(tmp_path, txns=bad))
