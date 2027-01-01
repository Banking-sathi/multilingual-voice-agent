# Data

All customer data in this project is made up. There are two sources:

- **AU Bank's dummy workbook.** The live demo runs on it (decision 94). It is never committed: keep it in `data/organiser/`, which git ignores.
- **Our own generator.** Without that workbook, the same commands build data in the same shape.

`tools/mockdata` writes `raw/mock_au_core_banking.xlsx`, shaped as the brief describes:

| Sheet | Contents |
| --- | --- |
| `Customer_Master` | 100 synthetic customers: name, mobile, CIF ID, up to three savings accounts, fixed deposit, loan, debit card, credit card |
| `Last_5_Transactions` | 1,742 transactions |
| `Card_Mapping` | Account type to debit card type |
| `Data_Dictionary` | Meaning of every field |

Rules:

- Generated with a fixed seed, so the same command always gives the same data and the evals stay reproducible.
- Names, numbers and dates are invented. Mobile numbers are never dialled.
- Fields used only by our design (date of birth, card block status) are marked as simulated in the data dictionary.
- No real customer data of any kind goes in this folder.
