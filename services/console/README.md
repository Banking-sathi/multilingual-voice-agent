# Ops console

A small React single-page app, served by the bank service. It holds the public site (home, how it's built, test cases, a call from the browser) and the bank team's console, which shows what the voice cannot: control decisions, the audit trail, handoff context and analytics. Everything on it is labelled as simulated data.

Design: [console-and-analytics.md](../../docs/design/console-and-analytics.md).

## Run it

| Command | What it does |
| --- | --- |
| `uv run poe console-build` | Installs and builds the app into `dist/` (needs Node 20+) |
| `uv run poe phone` or `uv run poe voice` | Serves the bank, the console API and the app on http://127.0.0.1:8001/app/ |
| `uv run poe console-dev` | Hot-reload development on http://localhost:5173/app/ (proxies the API to :8001) |

With `CONSOLE_PASSWORD` set, the app shows a sign-in page; without it, it only answers on this machine.

## Public pages

No password. Styles are in `src/site.css`; the words and measured figures are in `src/site/content.ts`, each with its date and source.

| Page | Shows |
| --- | --- |
| Home (`#/`) | Start a call as a test customer, things to ask, a card block in each of the ten languages, the steps of a call, what the AI cannot do, results |
| How it's built (`#/built`) | The three parts, verification levels, how figures and names are handled, where the time goes in one reply, tools used, known limits |
| Test cases (`#/tests`) | Results by group, and every scripted conversation with what must be true for it to pass |
| Try a call (`#/try`) | The browser call. `?c=` picks the customer, `&go=1` starts it, `&ask=3` shows a question to begin with |

The test cases and the language samples come from the code, not from hand-written text. After changing a case or a bank sentence run `uv run poe site-data`; a unit test fails until you do. Add `--run <results.jsonl>` to record which cases passed and when.

## Console pages

| Page | Shows |
| --- | --- |
| Live call | Transcript as it happens (large type for projection), verification ladder L0 to L3, reply language, pending read-back, transfer, control decisions, time to reply per turn against the 2.5 s friction line. Jumps to each new call |
| Agent desk | Transfers with the summary, verification, actions already done, last lines before the transfer; Accept and Mark resolved |
| Calls | Filterable list; each call's record, transcript, numbered decision trail and **Verify audit chain** |
| Analytics | Tiles (calls, resolved, kept with the agent, reply times) and panels for outcomes, needs, unresolved needs, friction, verification, card actions, ratings, transfers, languages, refusals and checks, speed. Opens on real calls |
| Customer data | What each test customer holds, view only |
| Demo controls | Link a phone to a demo customer, simulated SMS inbox, fault injection, one-click reset of the demo customers |

## Notes

- Data comes from the bank service's `/console` API and a server-sent event stream.
- The live call page is projected during the demo: large type, high contrast, colour-coded verdicts.
- One shared password protects it. There are no user accounts or roles yet.

## Backend API

Served by the bank service. During `poe phone` or `poe voice`: http://127.0.0.1:8001. Auth: header `x-console-password`, or the cookie from `POST /console/login`; with no `CONSOLE_PASSWORD` set, localhost only.

| Method and path | Returns |
| --- | --- |
| `POST /console/login` `{password}` | Sets the console cookie |
| `GET /console/live-calls` | Calls in progress (started in the last 30 minutes, not ended) |
| `GET /console/live?interaction_id=` | Server-sent events: `event` (audit), `turn` (transcript line), `handoff` |
| `GET /console/interactions?traffic=real\|eval\|all&disposition=&channel=&limit=` | Call list, newest first |
| `GET /console/interactions/{id}` | Record, transcript, event timeline, handoffs |
| `POST /console/interactions/{id}/verify` | Recomputes the audit hash chain |
| `GET /console/handoffs?status=&traffic=` | Transferred calls with context packet and last 6 lines |
| `POST /console/handoffs/{id}` `{status: accepted\|resolved}` | Agent desk buttons |
| `GET /console/analytics` and `/console/analytics/{panel}?traffic=&days=` | Panels: outcomes, needs, unresolved, friction, escalations, verification, actions, language, latency, controls |
| `GET /console/customers`, `GET /console/customers/{cif_id}` | What each test customer holds; one customer with transactions |
| `GET /demo/line` | The phone number to call |
| `GET/POST /demo/bindings`, `POST /demo/bindings/remove` | Link a phone to a demo customer |
| `GET /demo/sms?cif_id=` | Simulated SMS inbox |
| `POST/DELETE /demo/faults` | Fault injection |
| `GET /demo/reset` | How the twelve demo customers (`DEMO_CIFS` in `demo_reset.py`) differ from the loaded data: card state, locks, open read-backs, SMS, remembered language, armed fault, live calls |
| `POST /demo/reset` `{unlink_phones, force}` | Puts them back. Refused with 409 while a call on one of them is in progress, unless `force` |

The reset restores card state from `bank.card_baseline`, which `poe data-load` writes. After migration 0007 on a database that was already loaded, run `uv run poe data-baseline` once (it changes nothing else).

Friction does not yet count a caller who has to say the same thing twice.
