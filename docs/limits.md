# Known limits and third-party services

What this prototype does not do, what we have not measured, and whose services it uses. The bank is simulated throughout: "Mock AU Core Banking (SIMULATED)". Nothing connects to a real bank system.

## What the line cannot do

| Limit | What happens instead |
| --- | --- |
| It cannot move money, book or close a deposit, take a loan application or raise a dispute | It offers the right team, with a summary of the call |
| It cannot see a foreclosure amount, an FD's maturity pay-out or renewal instruction, the minimum due on a card, lounge visits used, or why a payment or EMI failed. The provided data does not hold them | It says what it can see, says plainly that it cannot see the rest, and offers a colleague |
| It switches a debit card's online use on or off as a whole, not domestic and international separately, and not contactless by itself | It says so and offers the cards team |
| It gives no account details to a number that is not registered | Product answers and a transfer still work |
| A browser call cannot be moved to a desk phone | The agent desk gets a callback with the call's context |

## Dates in the provided data

Many due dates in the dummy data have already passed (26 of 52 loans, 45 of 82 credit cards on 25 December 2026). The agent gives the last due date on record, and says it cannot see a later one. The data does not show whether a payment was made, so it never says a payment is overdue.

## Data and content

| Item | Where it comes from |
| --- | --- |
| Customers, balances, cards, transactions | The dummy-data workbook AU Bank provided for Use Case 3. It is not in this repository. Without it, `tools/mockdata` generates data in the same shape |
| Rates and charges | "Rates at a Quick Glance", provided by AU Bank, effective 23 April 2026 |
| Product answers | Condensed by us from the three knowledge-base documents AU Bank provided. Where two documents disagree, the text gives both |
| Date of birth | Added by us as the verification factor. The provided data has none |
| Card block status, one-time codes, SMS | Simulated. A code is shown on the demo page or the console; nothing is sent |

The provided documents do not give a tax-saver deposit rate, a recurring deposit rate, or the benefits of any credit card. The agent says it does not have them.

## What we have not measured

- **Real callers.** The evals are text conversations with the real language model, tools and database. Speech was checked with synthetic audio and our own test calls, not with a range of real accents, noise and handsets.
- **Seven preview languages** (Marathi, Punjabi, Tamil, Telugu, Bengali, Gujarati, Kannada). The bank's sentences and the test callers' lines were written by us and checked with a language model and synthetic speech. No native speaker has checked them. `poe native-review` writes the sheet for that.
- **Recognising a language the caller did not name.** Measured on synthetic voices only. A very short or heavily mixed line can be missed; the caller can still ask for the language by name. Marathi, Punjabi and Gujarati are the closest to Hindi and are missed most easily.
- **Cost.** Each call record holds an estimate from usage at list prices, not a bill. Calls before 25 December 2026 have none, and no recorded need or summary.
- **Load.** The demo server is one small machine and takes at most five phone calls and five browser calls at a time. We have not tested five at once.
- **How sure the speech service is.** Sarvam's realtime service gives no confidence score. The agent asks the caller to repeat when it hears speech but gets no words, or when the words make no sense. A clear-sounding mishearing can still pass as a real request.

## Risks we accept in the prototype

- One speech provider does both listening and speaking. If it is down, calls fail; there is no second provider.
- The language model and the voice service receive the balances and amounts they speak. They never receive a customer ID, a full account or card number, a keypad entry or a one-time code.
- Speech recognition can mishear. Nothing runs on a mishearing alone: a card action needs a read-back and a clear yes, checked in code.
- The operations console and the demo controls share one password. There are no user accounts or roles. Anyone who has it can see live one-time codes and reset the demo customers. All customer data is dummy data. A bank deployment would use staff sign-in and roles.
- Two safety rules rest on the language model following its instructions, not on code: no verification for a caller who says they are not the account holder, and no switching payments on while someone seems to be coaching the caller. The read-back and the clear yes still apply, in code.

## Third-party services

| Service | Used for |
| --- | --- |
| Sarvam AI (Saaras v4, Bulbul v4 Flash, Sarvam Translate) | Speech to text, text to speech, preview-language translation |
| OpenAI (GPT-5.6 Luna) | Understanding the caller, choosing tools, wording answers |
| Plivo | The phone line and keypad |
| Supabase (PostgreSQL) | The mock bank's data and the audit trail |
| Amazon Web Services (EC2) | Hosting |
| Pipecat, FastAPI, React | Open-source frameworks |
