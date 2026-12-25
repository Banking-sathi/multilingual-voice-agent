"""Values a case can refer to, computed from the generated data, and figure matching."""

from decimal import Decimal

from aus_agent.safety.numbers import canonical, figures
from aus_bank.core.derived import fd_maturity_amount
from aus_mockdata.bank import Customer


def amount(value) -> str:
    return canonical(Decimal(value).quantize(Decimal("0.01")))


def customer_values(c: Customer | None, other: Customer | None) -> dict[str, str]:
    if c is None:
        return {}
    v = {
        "dob": c.dob.strftime("%d%m%Y"),
        "savings_total": amount(sum(a.balance for a in c.accounts)),
        "highest_balance": amount(max(a.balance for a in c.accounts)),
    }
    if c.debit_card:
        v["debit_last4"] = c.debit_card.last4
    for i, a in enumerate(c.accounts, start=1):
        v |= {f"acc{i}_type": a.type.value, f"acc{i}_last4": a.number[-4:],
              f"acc{i}_balance": amount(a.balance)}  # fmt: skip
    if c.fixed_deposit:
        fd = c.fixed_deposit
        v |= {"fd_rate": canonical(fd.rate_pct), "fd_principal": amount(fd.principal),
              "fd_maturity_date": fd.maturity_date.isoformat(),
              "deposits_total": amount(sum(a.balance for a in c.accounts) + fd.principal),
              }  # fmt: skip
        if fd.start_date:  # the provided data has no booking date, so no estimate
            v["fd_maturity_estimate"] = amount(
                fd_maturity_amount(fd.principal, fd.rate_pct, fd.start_date, fd.maturity_date)
            )
    if c.loan:
        v |= {"loan_emis_left": str(c.loan.emis_left), "loan_emi": amount(c.loan.emi),
              "loan_emis_paid": str(c.loan.emis_paid),
              "loan_outstanding": amount(c.loan.outstanding),
              "loan_due": c.loan.next_due_date.isoformat()}  # fmt: skip
    if c.credit_card:
        v |= {"cc_outstanding": amount(c.credit_card.outstanding),
              "cc_last4": c.credit_card.last4,
              "cc_due": c.credit_card.due_date.isoformat(),
              "cc_bill": c.credit_card.bill_date.isoformat(),
              "cc_available": amount(max(
                  c.credit_card.credit_limit - c.credit_card.outstanding, 0))}  # fmt: skip
    if other:
        v |= {"other_acc1_last4": other.accounts[0].number[-4:],
              "other_acc1_balance": amount(other.accounts[0].balance)}  # fmt: skip
    return v


def fill(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def spoken_figures(replies: list[str]) -> tuple[set[str], set[str]]:
    numbers, dates = set(), set()
    for r in replies:
        n, d = figures(r)
        numbers |= n
        dates |= d
    return numbers, dates


def figure_said(expected: str, numbers: set[str], dates: set[str]) -> bool:
    """An amount counts as said in full or in whole rupees (rounded or truncated). A small figure
    is a rate and must be exact: "6 months" is not "6.35"."""
    if len(expected) == 10 and expected[4] == "-":
        return expected in dates
    exp = canonical(expected)
    if exp in numbers:
        return True
    try:
        d = Decimal(exp)
    except ArithmeticError:
        return False
    if d < 100:
        return False
    return canonical(int(d)) in numbers or canonical(d.to_integral_value()) in numbers
