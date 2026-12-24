"""The data shape the brief describes. Generators and tests both read these numbers.

The brief's figures do not fit savings accounts alone: 100 customers with up to three accounts
and the last five transactions each allow at most 1,500 rows, yet it says 1,742. The transaction
sheet is keyed by account number, and fixed deposits, loans and credit cards have account numbers
too, so the sheet holds the last five transactions of every product (decision 45).
"""

from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
DATA_RAW = REPO_ROOT / "data" / "raw"
KB_SOURCE = REPO_ROOT / "kb" / "source"
KB_BUILT = REPO_ROOT / "kb" / "built"

SEED = 20261211
AS_OF = date(2026, 12, 10)  # the data is a snapshot taken on this day

CUSTOMERS = 100
TRANSACTIONS = 1742
MAX_ACCOUNTS_PER_CUSTOMER = 3
MAX_TRANSACTIONS_PER_ACCOUNT = 5

# Three customers who hold every product, so demos and docs can rely on them. In the workbook
# AU Bank provided they are Amit Kumar, Swati Menon and Ayush Gupta; the generator gives the
# same three CIFs every product, so the IDs mean the same thing with either data source.
DEMO_CUSTOMERS = {"CIF100012": 2, "CIF100025": 3, "CIF100031": 2}  # CIF -> savings accounts
FIRST_CIF = 100001  # CIF100001 ... CIF100100, as in the provided workbook

WORKBOOK_NAME = "mock_au_core_banking.xlsx"

# The dummy-data workbook AU Bank gave UC3 teams (decision 94). It is kept out of git: copy it
# to data/organiser/ and every data command uses it; without it the generator's data is used.
ORGANISER_DIR = REPO_ROOT / "data" / "organiser"
ORGANISER_WORKBOOK = ORGANISER_DIR / "Inbound_Voice_Agent_Dummy_Data.xlsx"


def organiser_mode() -> bool:
    return ORGANISER_WORKBOOK.exists()


def workbook_path() -> Path:
    """Where our own layout of the data is written and read. The provided data never lands in
    the committed data/raw/ folder."""
    if organiser_mode():
        return ORGANISER_DIR / "au_core_banking.xlsx"
    return DATA_RAW / WORKBOOK_NAME


SHEETS = ("About", "Customer_Master", "Last_5_Transactions", "Card_Mapping", "Data_Dictionary")
SIMULATED_NOTICE = (
    "SIMULATED DATA. Every name, number and balance in this workbook is invented for the AUreka "
    "hackathon prototype. It does not describe any real person or any real AU Small Finance Bank "
    "customer, account or product term."
)
