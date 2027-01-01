# Contributing

Thank you for looking at AU Saathi. Small, focused changes are the easiest to review.

## Set up

You need Python 3.12, and Node 20 or newer for the website.

```bash
python -m pip install --user uv
python -m uv sync --all-packages
python -m uv run poe check        # lint and unit tests; needs no keys or database
```

To talk to the agent you also need your own Supabase, OpenAI and Sarvam keys: see "Run it yourself" in the [README](README.md).

## Make a change

1. Start a branch from `develop` and open the pull request against `develop`. A merge to `main` deploys the live site.
2. Found a bug? First add a test that fails: a case in `evals/cases/`, or a unit test. Then fix it.
3. Run `poe check`. If you changed the website, also run `poe console-build`.
4. If you changed a test case or a sentence the bank speaks, run `poe site-data`.
5. Explain why in the pull request, not only what.

## Rules a change must keep

- The language model never gets a customer ID, a session token, a full account or card number, or a one-time code.
- Every data read and every action goes through the control layer in `services/bank`.
- Code decides whether the caller said yes, and only after the full read-back.
- The server writes read-backs and outcomes, and does all arithmetic on money.
- Audit events are written before an action, and are never changed or deleted.
- Every rate and charge lives in `kb/source/rates_at_a_glance.csv`.
- No real customer data and no secrets, in code, tests, issues or screenshots.

The reasons are in [control-layer.md](docs/design/control-layer.md).
