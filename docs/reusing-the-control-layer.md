# Reusing the control layer

The control layer decides what a voice agent may do. It does not depend on the phone line, the speech services or the language model, so the same pattern can guard another agent, in a clinic or a government office for example. It is not a separate package yet: today you copy it and change the parts below.

## The path of one request

`handle_tool_call` in `services/bank/src/aus_bank/control/gateway.py` is the only way in:

1. Load the session of this call. The caller's identity comes from here, never from the language model.
2. Ask the policy whether this request is allowed at the caller's level.
3. Write the request and the decision to the audit trail.
4. If it is allowed, run the handler, with a time limit.
5. Write the result to the audit trail. A timeout or an error becomes `unavailable`, never a success.

## What to keep

| File in `aus_bank/` | Why |
| --- | --- |
| `control/gateway.py` | The single path above |
| `control/policy.py` | Reads the rules and compares levels |
| `control/registry.py` | Connects a request name to its handler |
| `control/confirmation.py` | Decides yes, no or unclear from the caller's own words |
| `control/masking.py` | Hides long numbers and secret arguments |
| `audit/chain.py`, `audit/writer.py` | The hash-chained, append-only log |

The shared types are in `packages/shared/src/aus_shared/`: levels in `auth.py`, results in `envelope.py`, events in `events.py`, request names in `tools.py`.

## What to change

| Part | Where |
| --- | --- |
| The list of requests | `ToolName`, `PUBLIC_TOOLS` and `VERIFIED_TOOLS` in `aus_shared/tools.py` |
| The level each request needs | `control/policy.yaml` |
| What each request does | `control/handlers/` |
| The descriptions the language model sees | `services/agent/src/aus_agent/tools.py` |
| Sentences for read-backs and outcomes | `control/phrases.py` |
| How a caller proves who they are | `control/verification.py` |

## Add a request

1. Add a name to `ToolName`. Put it in `PUBLIC_TOOLS` if no identity check is needed.
2. Add a line with `min_level` to `policy.yaml`.
3. Write the handler and mark it with `@tool(ToolName.YOUR_REQUEST)`. Read the customer from `ctx.session`, never from `args`.
4. Describe it for the language model in the agent's `tools.py`.
5. Add a unit test for a refusal as well as for a success.

## Keep these three rules

- A request never carries a customer ID, a level, or a claim that the caller agreed.
- An action takes two requests: prepare, which writes the read-back, and confirm, which checks the caller's own words.
- The log is written before the action, not after it.

The full design is in [control-layer.md](design/control-layer.md).
