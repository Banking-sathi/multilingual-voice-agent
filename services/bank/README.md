# Bank service

**Mock AU Core Banking (SIMULATED)**, the control layer in front of it, the knowledge service and the console API. One FastAPI application, PostgreSQL behind it.

Design: [control-layer.md](../../docs/design/control-layer.md), [mock-bank.md](../../docs/design/mock-bank.md), [knowledge-base.md](../../docs/design/knowledge-base.md).

## Modules

Paths are inside `src/aus_bank/`.

| Module | Responsibility |
| --- | --- |
| `api/` | HTTP routes: tools, sessions, console, customer data, demo controls, public browser calls, health |
| `control/` | The only path from the agent to bank data: sessions, verification, `policy.yaml`, two-step actions, masking |
| `core/` | Queries on the simulated bank, and derived figures such as totals. Internal only |
| `audit/` | Append-only event log with a hash chain, interaction records, redacted turns |
| `knowledge/` | Rates table and approved passages, loaded from `kb/built/` at startup |
| `telephony/` | Plivo transfer call and the table of desk numbers |
| `security/` | Hashing and encryption of personal data at rest |
| `db/` | Connection pool and Alembic migrations |
| `web_calls.py` | Tickets and limits for browser calls |
| `faults.py` | Makes chosen calls slow, fail or time out, for tests and demos |

## Interfaces

- `POST /tools/{tool_name}`: called by the agent service with a per-call credential and the call ID. Returns the standard result envelope.
- `POST /session/start`, `POST /session/end`: called by the agent's telephony code with the caller number and call ID.
- `POST /session/keypad`: keypad digits from the agent's keypad router.
- `GET /console/...`: data and the live feed for the console.
- `/demo/...`: demo controls: link a number, read simulated SMS, inject a fault, reset the demo customers.
- `/try/...`: the public browser call.
