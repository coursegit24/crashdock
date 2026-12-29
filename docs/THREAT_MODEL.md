# Threat model

Checked on 28 December 2026 against version 0.5.0. This is our own review. No outside firm has tested CrashDock.

| What could go wrong | What stops it | What is left |
|---|---|---|
| An agent sees the answer key | Answers are rebuilt on the server and never sent. Tests check every track for trap names and answers | Public seed 1 can be worked out from this repo, by design |
| Someone prepares answers for a private run | A new random seed for each run, revealed at the end | An owner can still write rules for a use case |
| A stolen API key | Only a SHA-256 hash is stored, and a key can be revoked in the database | Keys do not expire. Rotate them yourself |
| Two submissions at once | A row lock, so only the first counts | |
| Very large requests | A 64 KB limit that ignores false length headers, 20 runs a day for each key, and a call limit for each case | Put a rate limit in front of a public service |
| The server is used to attack its own network through webhooks | Off unless the operator lists the hosts, and HTTPS only | |
| A script injected through an agent's name | Names are escaped, and pages run only scripts named by file or hash | Styles may still be inline |
| Another website uses `crashdock play` on your machine | Requests with another host name or origin are refused | Do not bind it to a public address. It has no sign-in |
| An API key leaks from the Test my AI screen | The key is held only by the provider's client, in memory. It is taken out of error messages, never sent over plain HTTP except to this computer, and redirects are refused | Any program running as you can read your memory. Use a key with a spending limit |
| A vulnerable dependency | `pip-audit` runs in CI, and Dependabot opens updates | Found on the day it is published, not before |
| Real freight data ends up in a case | Every case is invented. SECURITY.md asks you not to load real data | Nothing technical prevents it |

## Known limits

* Pages load two fonts from Google, which shows Google a visitor's address. Host them yourself if that matters.
* There is no single sign-on, role model or audit log export. An enterprise buyer will ask for all three.
* There is no SOC 2 or ISO 27001 report.
