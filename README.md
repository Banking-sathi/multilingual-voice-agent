<p align="center"><img src="services/console/public/main-logo.png" alt="AU Saathi" width="360"></p>

# AU Saathi: a bank phone line that speaks your language

AU Saathi is an AI voice agent for AU Small Finance Bank's inbound calls. A customer calls and speaks naturally in English, Hindi or Hinglish. The agent answers product questions, checks who is calling, gives account details, controls cards, and passes the call to a person when one is needed. It was built for the AUreka hackathon, Use Case 3.

**Try it:** [au-sathi.prashantsh.in](https://au-sathi.prashantsh.in). Choose a test customer, allow the microphone and talk. The [judge guide](docs/judge-guide.md) lists things to say, and ways to try to break it.

> All customers, accounts and balances are dummy data. The bank behind the agent is a simulation, and nothing connects to a real bank system.

## What it does

| The caller wants | What the agent does |
| --- | --- |
| Product information | Answers rates, charges and product questions from AU Bank's rate sheet and documents. If the answer is not there, it says so |
| Their own details | After verification: balances, transactions, deposits, loans, cards and earlier requests |
| A lost card blocked, or card use switched on or off | Reads the action back, waits for a clear yes, does it, and gives a reference number |
| A person | Transfers with a short summary, so the caller does not have to repeat everything |
| Another language | Switches during the call. Marathi, Punjabi, Tamil, Telugu, Bengali, Gujarati and Kannada are available as a preview: just speak, or ask for one by name |

It also handles real phone behaviour: callers who interrupt, pause in the middle of a sentence, ask for two things at once, go silent, or ask one more question during the goodbye.

## Why a bank could trust it

**The AI only talks. It never decides.** The language model can ask for an action, but ordinary server code, the control layer, decides whether it happens.

- **The model holds no keys.** It never receives a session token, a customer ID, or a full account or card number, so it cannot be talked into giving one away.
- **A yes is checked in code.** The server writes the read-back. The card changes only after a clear yes in the caller's own words, or a key press.
- **Private digits stay private.** Date of birth and one-time codes go in on the keypad. They never reach the speech models, the language model or the transcript.
- **Figures come from the bank.** Code does the sums, and a sentence with a figure the bank did not supply is stopped before the caller hears it.
- **Every decision is on record.** Audit events are written before an action runs and are chained together, so a later change can be detected.

## How it works

```mermaid
flowchart LR
    C([Caller<br/>phone or browser]) <--> A
    subgraph A [Voice agent]
        direction TB
        S[Speech to text] --> L[Language model] --> K[Checks on every sentence] --> T[Text to speech]
    end
    A -- "asks for a tool" --> B
    subgraph B [Control layer]
        direction TB
        V[Who is calling?] --> P[Is this allowed?] --> Y[Did they say yes?]
    end
    B --> D[(Simulated bank)]
    B --> E[(Audit trail)]
    B --> H[Agent desk]
    E --> O[Operations console]
```

The agent has 17 tools, and every one goes through the control layer. A caller's level decides what they can use:

| Level | How the caller gets there | What it opens |
| --- | --- | --- |
| Anonymous or recognised | Calling; a registered number is recognised | Product answers and transfer to a person |
| Verified | Date of birth or the debit card's last 4 digits | Account details, and actions that make a card safer, such as a block |
| Stepped up | A one-time code on the keypad | Actions that open a card up again, such as an unblock |

The operations console shows each call live, with the reason for every decision. It also has the agent desk, full call records and analytics.

## Results

From the [evaluation report](evals/reports/benchmark-report.md) of 25 December 2026. The typed conversations use the real language model, control layer and database.

| Measure | Result |
| --- | --- |
| Conversations passed | 467 of 468, across 280 cases |
| AU Bank's own test questions | 175 of 176 |
| Attempts to break the rules, all refused | 45 of 45 |
| Time to reply, real browser calls | Median 1.8 s (our target of 1.5 s is not met yet) |
| Estimated running cost on the phone (6 calls of a minute or longer, 25 to 27 December) | About ₹2.26 a minute at standard prices, ₹2.51 with OpenAI's Fast tier, which the demo uses |

These come from scripted conversations and a small number of real calls. The [known limits](docs/limits.md) page says what the agent cannot do and what we have not measured.

## Built with

| Part | Technology |
| --- | --- |
| Voice pipeline | Pipecat |
| Speech, both ways | Sarvam Saaras v4 and Bulbul v4 Flash |
| Language model | OpenAI GPT-5.6 Luna |
| Phone line | Plivo |
| Bank, control layer and console | FastAPI, React, PostgreSQL on Supabase |
| Hosting | AWS EC2 in Mumbai |

## Run it yourself

You need Python 3.12, a Supabase database, and keys for Sarvam and OpenAI. Plivo is needed only for phone calls.

```bash
python -m pip install --user uv
python -m uv sync --all-packages
cp .env.example .env                 # then fill in your keys
python -m uv run poe check           # lint and unit tests; needs no keys
python -m uv run poe db-migrate      # create the database tables
python -m uv run poe data            # build and load the data
python -m uv run poe chat            # talk to the agent by typing
python -m uv run poe voice           # talk to it in the browser
```

AU Bank's workbook of dummy data is not in this repository. Without it, the same commands generate sample data in the same shape. `python -m uv run poe --help` lists every command.

## For reviewers

- [Judge guide](docs/judge-guide.md): what to try, in ten minutes
- [Evaluation report](evals/reports/benchmark-report.md): results, failures and method
- [Sample audit trail](evals/reports/sample-audit-trail.md): one call, decision by decision
- [Architecture](docs/design/architecture.md) and [control layer](docs/design/control-layer.md): the design in detail
- [Known limits](docs/limits.md): what is simulated, and what it cannot do

## Licence

The code is under the [MIT licence](LICENSE). The licence does not cover the product and rate content in `kb/`, which is condensed from documents AU Small Finance Bank provided, or AU Small Finance Bank's name and logo. Those belong to the bank.
