## What changed, and why

## How it was checked

- [ ] `poe check` passes
- [ ] A bug fix has a test that failed before the fix
- [ ] `poe site-data` was run, if a test case or a bank sentence changed
- [ ] No secrets and no real customer data

## Safety rules

- [ ] Customer data and actions still go only through the control layer
- [ ] The language model gets no new identifier, code or full number
