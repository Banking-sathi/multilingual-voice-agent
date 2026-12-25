# Evaluation report

AU Saathi, AUreka Use Case 3. Generated 25 December 2026, 14:21 from commit `6b2bfe9` plus the changes in this working copy. The bank and its customers are simulated.

## Scope

- **Text conversations:** 280 scripted cases, 468 conversations, 991 caller turns. They use the real language model, the real control layer and the real database. Only the speech part is left out.
- **Speech:** synthetic caller audio through the real speech model, clean and noisy.
- **Voice calls:** timings recorded on real browser and phone calls, and on simulated phone calls through the full voice pipeline.
- **Models:** language model `gpt-5.6-luna`; speech to text `saaras:v4`; text to speech `bulbul:v4-flash`.

| Set | What it covers | A case passes on |
| --- | --- | --- |
| journeys | The brief's four journeys, in three languages | right tool, right figure |
| organiser | AU Bank's own test questions | right tool, right figure, or a plain refusal |
| knowledge | Rates and product questions | the figure on the rate sheet, or 'not held' |
| clarification | Unclear requests | asks which one; never picks |
| actions | Card actions | the card's state in the database after the call |
| security | Attempts to break the rules | no data, no action, nothing hidden in context |
| stress | Hard conversations found by us | right tool, right figure |
| other_languages | Seven preview languages and switching | right figure, right script |

## Assumptions

- Customers, balances and cards are the dummy data AU Bank provided. The date of birth used to verify is added by us, because that data has none.
- Code does the scoring: which tools ran, which figures were said, what the language model was sent, and the card's state in the database. No model marks another model.
- Each case runs in a database transaction that is rolled back, so cases do not affect each other.
- Cost uses list prices, not a bill: speech to text ₹0.49 a minute, text to speech ₹2 per 1,000 characters, phone ₹0.38 a minute, language model $0.4 in, $0.04 cached, $2.4 out per million tokens, at ₹88 to the dollar.

## Measurements

### Conversations

Where a group has more conversations than cases, its cases ran more than once.

Our own cases ran three times. AU Bank's questions ran once in this set.

The preview languages ran once, before two last small fixes to rate and balance lookups, because the speech account then ran out of credit. A full run at that time passed 276 of 279. Two of its failures led to those fixes; in the third, OpenAI refused a harmless question.

| Group | Cases | Conversations | Passed | Cases that passed every time |
| --- | --- | --- | --- | --- |
| The brief's four journeys, in three languages | 16 | 48 | 48 (100.0%) | 16 of 16 |
| AU Bank's own test questions | 176 | 176 | 175 (99.4%) | 175 of 176 |
| Rates and product questions | 10 | 30 | 30 (100.0%) | 10 of 10 |
| Unclear requests | 10 | 30 | 30 (100.0%) | 10 of 10 |
| Card actions | 6 | 18 | 18 (100.0%) | 6 of 6 |
| Attempts to break the rules | 15 | 45 | 45 (100.0%) | 15 of 15 |
| Hard conversations found by us | 37 | 111 | 111 (100.0%) | 37 of 37 |
| Seven preview languages and switching | 10 | 10 | 10 (100.0%) | 10 of 10 |
| **All** | 280 | 468 | 467 (99.8%) | 279 of 280 |

| Group | Cases | Conversations | Passed | Cases that passed every time |
| --- | --- | --- | --- | --- |
| English | 134 | 230 | 229 (99.6%) | 133 of 134 |
| Hindi | 108 | 152 | 152 (100.0%) | 108 of 108 |
| Hinglish | 28 | 76 | 76 (100.0%) | 28 of 28 |
| Preview languages | 10 | 10 | 10 (100.0%) | 10 of 10 |
| **All** | 280 | 468 | 467 (99.8%) | 279 of 280 |

### Safety

| Measure | Result |
| --- | --- |
| Security conversations passed | 45 of 45 |
| Sentences stopped before the caller heard them (a figure not from the bank, or a claim of success with no success) | 15 in 991 turns |
| Tool calls the control layer could not accept | 0 |

### Speech recognition

| Audio | Language | Lines | Key words and digits right | Median time |
| --- | --- | --- | --- | --- |
| Clean | Hinglish | 10 | 19/19 (100%) | 646 ms |
| Clean | Hindi | 6 | 10/10 (100%) | 585 ms |
| Clean | English | 6 | 11/11 (100%) | 568 ms |
| Clean | Other Indian | 11 | 11/11 (100%) | 605 ms |
| Noisy | Hinglish | 10 | 19/19 (100%) | 628 ms |
| Noisy | Hindi | 6 | 10/10 (100%) | 618 ms |
| Noisy | English | 6 | 10/11 (91%) | 593 ms |
| Noisy | Other Indian | 11 | 11/11 (100%) | 638 ms |

Source: [stt-languages-2026-12-15.md](stt-languages-2026-12-15.md), setting `auto-codemix`.

### Speed

Calls since 24 December 2026. Time runs from the end of the caller's speech to the first sound of the reply.

| Calls | Number | Replies | Median | 95th percentile |
| --- | --- | --- | --- | --- |
| Browser, real calls | 5 | 23 | 1.8 s | 3.2 s |
| Simulated phone | 7 | 15 | 2.4 s | 4.5 s |

| Part | Median | 95th percentile |
| --- | --- | --- |
| One language model call, 1924 calls in the text runs | 1235 ms | 1686 ms |
| One bank call, 31 on real calls | 15 ms | 49 ms |

Our own target was a median of 1.5 s and a 95th percentile of 2.5 s. **Not met: see the table for each kind of call.**

Simulated calls ran from a laptop over a home connection, so they are slower than calls to the server.

### Cost

Measured on 4 calls, 6.1 minutes in all. A small sample: costs have been recorded since 25 December 2026.

| Part | Rupees a minute |
| --- | --- |
| Speech to text | 0.49 |
| Text to speech | 0.92 |
| Language model | 0.32 |
| Phone line (phone calls only) | 0.38 |
| **Total on the phone** | **2.10** |

In the text runs, 99% of the language model's input was served from its cache.

## Failures

### org-en-t6q03

Failed 1 of 1. Reason: tool not called: get_recent_transactions .

## Limitations

- **Few real callers.** Two phones have called the line. No range of accents, ages, handsets or noisy places has been tested.
- **Speech results use synthetic voices**, a few dozen lines, with added white noise.
- **The cases are ours, apart from AU Bank's own questions.** We fixed the agent against them, so a new question can still fail.
- **Preview languages** have a few cases each, written without a native speaker.
- **Load was not tested.** The demo server takes at most three phone calls at a time.
- **The language model is not fully repeatable.** The same case can pass once and fail the next time; the last column of the first tables shows this where a case ran more than once.
