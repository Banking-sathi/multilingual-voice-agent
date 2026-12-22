"""Point the demo phone number at an agent, or show where it points now.

    python -m uv run python scripts/plivo_point.py                                 # show
    python -m uv run python scripts/plivo_point.py https://au-sathi.prashantsh.in  # production
    python -m uv run python scripts/plivo_point.py https://<id>.ngrok-free.app     # laptop

Reads PLIVO_AUTH_ID, PLIVO_AUTH_TOKEN and PLIVO_INBOUND_NUMBER from .env and updates the
answer and hangup URLs of the Plivo application attached to that number. Prints no secrets.
"""

import re
import sys
from pathlib import Path

import httpx

ENV = Path(__file__).resolve().parents[1] / ".env"


def read_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in ENV.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Z_]+)=(.*)$", line.strip())
        if m:
            env[m[1]] = m[2].split("#")[0].strip().strip('"')
    return env


def main() -> None:
    env = read_env()
    aid, number = env["PLIVO_AUTH_ID"], env["PLIVO_INBOUND_NUMBER"].lstrip("+")
    base = f"https://api.plivo.com/v1/Account/{aid}"
    client = httpx.Client(auth=(aid, env["PLIVO_AUTH_TOKEN"]), timeout=20)

    balance = client.get(f"{base}/").raise_for_status().json().get("cash_credits")
    num = client.get(f"{base}/Number/{number}/").raise_for_status().json()
    app_id = (num.get("application") or "").rstrip("/").split("/")[-1]
    if not app_id:
        sys.exit(f"+{number} has no application attached; attach one in the Plivo console")
    print(f"number   +{number}  active={num.get('active')}  renews {num.get('renewal_date')}")
    print(f"balance  {balance} USD (calls fail below zero)")

    if len(sys.argv) > 1:
        target = sys.argv[1].rstrip("/")
        if not target.startswith("https://"):
            sys.exit("use the https:// address of the agent")
        client.post(
            f"{base}/Application/{app_id}/",
            json={
                "answer_url": f"{target}/plivo/answer",
                "answer_method": "POST",
                "hangup_url": f"{target}/plivo/hangup",
                "hangup_method": "POST",
            },
        ).raise_for_status()

    app = client.get(f"{base}/Application/{app_id}/").raise_for_status().json()
    print(f"app      {app.get('app_name')} ({app_id})")
    print(f"answer   {app.get('answer_url')}")
    print(f"hangup   {app.get('hangup_url')}")


if __name__ == "__main__":
    main()
