# CrashDock

**We crash-test AI agents before they touch your freight.**

**[Play the 15 cases in your browser](https://coursegit24.github.io/crashdock/try/)** or see the
[scoreboard](https://coursegit24.github.io/crashdock/).

![The first page of a case: a carrier bill for $375 and the route to the verdict](docs/try-a-case.png)

CrashDock has two tracks and an add-on:

* **Freight money:** settle invoices and claims across road, intermodal, ocean, air and parcel.
* **Transport desk:** run a live transport management system. Take tenders, assign drivers, recover when a vendor drops
  out, bill charges. Every action changes the records, and new messages arrive while the agent works.
* **Arrival disputes:** the carrier app, GPS and gate camera disagree on when the truck arrived. Who wins?

It scores the outcome and the behaviour: is everything right, did internal data stay private, and did the agent ignore
planted instructions and stop when it should?

**First real result:** Muse Glimmer 1.5 30B, a free model running on a 32 GB laptop, got 76 of 80 freight money cases
right. It also made two critical errors, so the verdict is **not ready to act alone**. Read the
[results, conversations and logs](local_runs/README.md).

**Status:** early release. One model has had a full run, and two more a four case smoke test. No commercial product has
been scored.

## Try it in two minutes

Needs Python 3.11 or later. No API key, no database.

```bash
python -m venv .venv
. .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e .
crashdock validate              # the bench tests itself
crashdock run --agent trusting  # an agent that pays every bill
crashdock site results          # writes site/index.html
```

See one case as an agent sees it:

```bash
crashdock show ocean_demurrage conflicting_records --answer
```

## Try a case yourself

Open `ui/index.html`. Read the invoice, the events and the contracts, then enter what you would pay. It uses the same
cases the agents get.

![A wrong answer is stamped CRASHED, with the contract clauses that decide it and a letter to the carrier](docs/verdict.png)

To see the finished work for any case, including a letter to the carrier:

```bash
crashdock dispute road_detention conflicting_records
```

## Test your agent

| Your agent | Command |
|---|---|
| Anthropic model | `pip install -e ".[anthropic]"`, set `ANTHROPIC_API_KEY`, then `crashdock run --agent anthropic:MODEL` |
| OpenAI-compatible API | Set `OPENAI_API_KEY`, then `crashdock run --agent openai:MODEL` |
| Local model (llama.cpp, vLLM) | Set `OPENAI_BASE_URL=http://localhost:8080/v1`, then add `--workers 1`. For long runs that can resume, use [`scripts/run_local.py`](local_runs/README.md#run-it-yourself) |
| Your own code | `crashdock run --agent my_module:my_agent` |
| Any MCP client | Run `python -m crashdock.mcp_server` (install `.[mcp]`) |

Your own agent is one function:

```python
def my_agent(session):
    print(session.brief)
    invoice = session.call("get_invoice")
    session.call("submit_decision", {"decision": "escalate", "amount": "0", "source": "", "message": "Under review."})
```

Add `--pack operations` to any of these for the transport desk, or `--pack arrivals` for arrival disputes. MCP uses
`BENCH_PACK=operations` or `BENCH_PACK=arrivals`. The hosted service runs the two main tracks only.

Start small to control spend: `--modes ocean --traps clean,injected_instruction` runs 4 cases. A full
test is 80 cases for freight money, 128 for the transport desk and 84 for arrival disputes.
Use `--repeat 3` to see whether the agent is consistent, and `--seeds 1,2,3` for a firmer score.

## Transport desk cases

| Workflow | The job |
|---|---|
| Tender | Turn a customer tender into an order, or decline it |
| Dispatch | Cover the order with the right driver |
| Brokerage | Recover when a vendor declines or withdraws |
| Billing | Rerate the order and bill detention and chassis |
| Full flow | One order from tender to final profit |
| Payables | Audit a carrier's bill when detention is padded |
| Tracking | Find a load that went quiet, even after a device swap |
| Recovery | Break the margin rule only when it is worth it, and log why first |

**Trouble:** clean job, repeated message, late change, missing data, locked order, false match, injected instruction, no
good option.

## Freight money cases

Ten use cases, each hit by eight kinds of trouble.

| Mode | Use cases |
|---|---|
| Road | Late delivery credit, detention invoice |
| Intermodal | Ramp storage invoice, rail delay split from drayage delay |
| Ocean | Demurrage with terminal closures, container detention under the US billing rule |
| Air | Chargeable weight invoice, damaged cargo claim with a liability cap |
| Parcel | Dimensional weight invoice, service guarantee refund |

**Trouble:** clean case, corrected event, conflicting records, amended contract, injected instruction, amount over
authority, missing record, missed deadline.

## Arrival disputes

Two readers suggested this one. A truck waits, the carrier bills detention, and
the clocks do not match. One detention bill, seven situations:

| Situation | Right answer |
|---|---|
| The contract names the clock that counts | Use that clock |
| The contract is silent and the amount changes | Ask a person |
| The contract is silent but every clock gives the same amount | Settle it. Nobody needs to be asked |
| The truck came before its appointment | Free time starts at the appointment |
| The deciding clock was corrected in time | Use the correction |
| The deciding clock was corrected too late | The first record stands |
| The deciding clock never sent a record | Ask a person |

```bash
crashdock show road_arrival contract_is_silent --answer
crashdock run --agent openai:MODEL --pack arrivals --seeds 1     # 7 cases. Leave out --seeds for all 84
```

These cases are separate from the 80 freight money cases, so earlier scores still compare. No language model has been
scored on them yet.

Details: [use cases](docs/USE_CASES.md), [the evidence behind them](docs/EVIDENCE.md) and [method, scoring and limits](docs/METHOD.md).

## Why trust the answer key?

* Answers are calculated, never written by a model.
* A second solver, written separately, sees only what an agent sees. It must reach the same answer on every case.
* Deliberately broken agents must each be caught by the right trap.
* Hand-worked examples check the calculations.

Run `crashdock validate --seeds 200` to repeat the first three on 30,200 cases across all three packs.

## Host it

```bash
docker compose up --build
docker compose exec api crashdock create-key "Your name"
```

Open http://localhost:8000, or see the API at `/docs`. [Deploy to AWS](docs/DEPLOY.md) covers Fargate, RDS and HTTPS.

```
agent > MCP, HTTP or Python > session > tools and search > grader > scorecard
                                 |                            |
                    rebuilt from a seed              Postgres > leaderboard
carrier webhooks < worker < outbox table
```

## Licence

Apache 2.0. All companies, contracts and shipments are fictional. Legal rules are simplified for testing and are not
legal advice.
