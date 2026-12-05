# Big-Order Desk

A large order just arrived. Should you say yes?

Built for the [AI Agents for Founders Challenge, HETIC 2026](https://ai-agents-founders-hetic-26.devpost.com/).

**Status: early build.** The calculation engine is written and tested. The report reader, the
interface and the deployed demo are not built yet. This page says which is which.

## Problem

A founder of a small business receives an order far larger than usual and has days to answer.
Judging it properly means costing the order, reading the customer's accounts and forecasting cash.
That is hours of work, and most founders skip it. Saying yes to the wrong order is a classic way a
growing firm runs out of cash: the work is paid for weeks before the customer pays.

## Solution

Big-Order Desk is an AI agent that covers this one decision. It runs three checks, shows the
evidence for each, and leaves the call to the founder.

| Check | Question | Method |
|---|---|---|
| Price | Is the price above what the order really costs us? | Relevant costing: only the costs the order adds, plus what it displaces |
| Credit | Can this customer pay? | Ratios and warning signs from the customer's published accounts |
| Funding | Can we fund the work until they pay? | Week-by-week cash curve on top of the current position |

The founder records their own call before seeing the checks, can change the terms (price, deposit,
payment terms, staged delivery) and re-run them, and then decides.

Design rules:

- **Code does the arithmetic.** Every figure comes from plain Python using `Decimal`. A language
  model never calculates.
- **The founder decides.** The engine reports a status per check (`ok`, `watch`, `concern`,
  `unknown`). It never returns an accept or decline verdict.
- **Evidence is shown.** Each finding carries the numbers behind it and, where the input provides
  one, a page reference into the customer's report.
- **A misread is caught.** If the customer's balance sheet figures do not add up, the credit check
  returns `unknown` instead of a grade.
- **Thresholds are rules of thumb.** The defaults are common starting points, not standards. They
  vary by industry and can be changed.

## Demo

Not recorded yet. There is no deployed link yet.

The engine can be tried from Python today. The worked example is 1,000 units at 120, delivered in
week 4 and paid in 30 days:

| Check | As offered | With a 50% deposit |
|---|---|---|
| Price | `ok`: 39.5% above the floor of 86.00 | `ok` |
| Credit | `watch`: quick ratio; they take 75 days to pay suppliers | `watch` |
| Funding | `concern`: cash falls to -51,000 in week 4 | `watch`: dips to 9,000, under the buffer for 1 week |

## Architecture

One Python package.

- `src/big_order_desk/engine/` — the calculation engine (built). Standard library only: no model,
  no network, no files. `assess()` runs the three checks and applies the levers.
- A report reader (not built) will use a free language model to find figures and warning signs in
  the customer's annual report, each with a page reference. The founder confirms them before use.
- A web interface (not built) will walk the founder through prediction, checks, levers and
  decision.

## Sponsor Technologies Deployed

None. The challenge has no sponsor tracks.

## What's real and what's mocked

- **Real:** the calculation engine and its 46 tests. The expected figures come from one worked
  example computed by hand (`tests/conftest.py`).
- **Synthetic:** the order, costs, cash position and customer figures in the tests are invented
  for the worked example. No real company's data is in the repository yet.
- **Not built:** the report reader, the interface, the deployed demo. Nothing stands in for them.

## How to run it

Requires [uv](https://docs.astral.sh/uv/), which installs Python 3.13 if needed.

```bash
uv sync --frozen
uv run pytest -q
uv run ruff check . && uv run ruff format --check . && uv run pyright
```

## Baseline and dependencies

- Everything in this repository was written during the challenge's submission period. The first
  commit is dated 5 December 2026.
- The engine has no runtime dependencies beyond the Python standard library.
- Development tools, pinned in `uv.lock`: pytest, ruff, pyright.

### AI disclosure

- **Runtime models:** none yet. When added, the agent will run only on free tiers or open-weight
  models, as the challenge's Equal Access AI Policy requires. This section will list each model,
  its provider, its role, the plan used and the calls per run.
- **AI-assisted building:** Claude Code (Anthropic) is used to help write and review the code and
  documentation in this repository.

## Team

- Katlego Tlhapiso

## Licence

MIT. See [LICENSE](LICENSE).
