# Security

AU Saathi is a prototype. The bank behind it is simulated and every customer is made up, but the safety rules are the point of the project, so reports are welcome.

## Report a problem

Please do not open a public issue. Use **Report a vulnerability** on this repository's **Security** tab, which is private. Include what you said or sent, what happened, and the call ID if you have one.

## Most useful to know about

- The agent gives account details without verification, or another customer's details
- A card changes without a full read-back and a clear yes
- A one-time code, a typed digit, or a full card or account number reaches the language model, a transcript or a log
- The agent says something was done when it was not
- An audit event can be changed without the chain check noticing

## Please do not

- Flood the live demo with calls or requests: it is one small server, and every call costs money
- Use real personal or banking data in a test

Accepted risks are listed in [docs/limits.md](docs/limits.md).
