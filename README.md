# Big-Order Desk

A large order just arrived. Should you say yes?

Big-Order Desk is an AI agent for early-stage founders. It covers one decision: whether to
accept, renegotiate or decline a large order. It runs three checks and shows the evidence
for each, and the founder makes the call.

| Check | Question | Method |
|---|---|---|
| Price | Is the price above what the order really costs us? | Relevant costing: only the costs the order adds, plus what it displaces |
| Credit | Can this customer pay? | Ratios and warning signs from the customer's published accounts |
| Funding | Can we fund the work until they pay? | Week-by-week cash curve on top of the current position |

Built for the [AI Agents for Founders Challenge, HETIC 2026](https://ai-agents-founders-hetic-26.devpost.com/).

## Status

Early build. The calculation engine is in progress. The report reader, the interface and
the deployed demo are not built yet.

## Design rules

- **Code does the arithmetic.** Every figure comes from plain Python using `Decimal`. A
  language model never calculates.
- **The founder decides.** The engine reports a status per check (`ok`, `watch`, `concern`,
  `unknown`). It never returns an accept or decline verdict.
- **Evidence is shown.** Each finding carries the numbers behind it and, where the input
  provides one, a page reference into the customer's report.
- **Thresholds are rules of thumb.** The defaults are common starting points, not standards.
  They vary by industry and can be changed.

## Development

Requires Python 3.10 or later and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check .
```

Changes reach `main` through pull requests. `main` is protected.

## AI disclosure

- **Runtime models:** none yet. When added, the agent will run only on free tiers or
  open-weight models, as the challenge's Equal Access AI Policy requires. This section will
  list each model, its provider, its role, the plan used and the calls per run.
- **AI-assisted building:** Claude Code (Anthropic) is used to help write and review the
  code in this repository.

## Licence

MIT. See [LICENSE](LICENSE).
