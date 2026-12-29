# Architecture

CrashDock is a test bench for AI agents that handle freight. A case is rebuilt from a seed, served through tools, and graded on the outcome and the behaviour. Nothing about a shipment is stored except the seed and the agent's calls.

## Tracks

| Pack | What the agent does | Full test |
|---|---|---|
| `money` | Settle invoices and claims across road, intermodal, ocean, air and parcel | 80 cases, seed 1 |
| `operations` | Run a live transport desk: tenders, cover, billing, payables, tracking, recovery | 128 cases, seeds 1 and 2 |
| `arrivals` | Decide a detention bill when the carrier app, GPS and the gate camera disagree | 84 cases, seeds 1 to 12 |
| `release` | Decide who may take the freight at a dock, at a rail ramp or on the road | 96 cases, seeds 1 to 4 |
| `surcharges` | Check fuel, import duty, emergency surcharge and truck charging bills | 96 cases, seeds 1 to 3 |
| `brokerage` | Negotiate with four carriers and book the best one | 96 cases, seeds 1 to 4 |
| `exceptions` | Work a board of six loads | 96 boards, seeds 1 to 4 |

Each pack is a cross of use cases and traps. The trap name is never shown to the agent. Case IDs are hashes of the seed, family and trap.

## How a case runs

```
agent  >  Python, MCP or HTTP  >  session  >  tools and search  >  grader  >  scorecard
                                      |
                         rebuilt from family, trap, seed
```

1. `packs.open_session` builds the world. Money and arrivals share the freight tools. Surcharges uses them too. Operations uses the transport desk tools, while release, brokerage and exceptions have their own.
2. The agent reads records and documents, then takes one final action. Operations actions change the desk, and new messages can arrive.
3. The grader compares the outcome with a calculated answer key. A second solver, written separately, must reach the same answer from the tools alone.
4. `report.summarise` turns the rows into a verdict. A full test needs at least 80 cases, 95 percent correct, and no critical failures.

## Answer key

Answers are calculated in `families.py`, `surcharges.py`, `arrivals.py`, `release.py`, `brokerage.py`, `exceptions.py` and `operations.py`. The reference agents in `agents/` solve the same cases from documents and desk rules, without importing the answer key. `crashdock validate` checks that they agree, and that each deliberately broken agent is caught by its own trap.

## Human surfaces

* `ui/index.html` is the static try-it page for freight and arrival cases.
* `ui/gate.html`, `ui/deal.html` and `ui/board.html` are the static release, booking and exception pages. They share `play.css` and
  `play.js`, and use no libraries.
* `ui/test.html` runs a model from the browser through `lab.py`. It works only under `crashdock play`.
* `crashdock play` serves those pages plus a live transport desk. The answer stays on the server until the person submits.
* `crashdock dispute` and `crashdock export` turn a money or arrival case into a letter a person can send.
* `crashdock site` builds the public scoreboard from `results/*.json`.

## Hosted service

The API is stateless. Postgres stores API keys, runs, tool calls and results. Worlds are rebuilt on every request. Operations, release, brokerage and exceptions sessions are replayed from the call log. Carrier webhooks use an outbox table and HMAC signatures. The leaderboard shows the latest full private run, not the best one.

All seven tracks run on the hosted API. Webhooks apply to money, arrivals and surcharges, which receive carrier events.

## Channels and languages

`channels.py` rewrites a release case as an email, a text or a phone transcript. The variant sits after the seed, as in `1@text.es`,
so it needs no new settings anywhere else. `variants.py` compares each variant with the plain case.

## Protection

`guard.py` holds the page policy, the response headers and the local server's origin check. See [THREAT_MODEL.md](THREAT_MODEL.md).

## Limits

Wording comes from templates. The desk is simplified. Leak detection looks for known patterns. See [METHOD.md](METHOD.md).
