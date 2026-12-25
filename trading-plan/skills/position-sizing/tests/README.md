# Tests — position-sizing

Deterministic, offline regression tests for `scripts/sizing.py`. Stdlib `unittest`, no dependencies, no
fixtures — the script fetches nothing and parses no state file, so every input is written inline.

```
python3 -m unittest discover -s trading-plan/skills/position-sizing/tests
```

## Where the expected values come from

Hand arithmetic on made-up numbers. The base case — capital 20 000 at 1% risk gives R = 200; a stop at
40.00 with ATR 1.00 puts the window's ceiling at 43.00, a distance of 3.00 → 66 shares — is checkable on
paper, and every other case changes one input from it so the reason for the new answer is visible.
The config in the tests carries the limits written in `trading-plan:trading-rules`.

## What the layers cover

- **Size** — the risk budget, each limit that cuts it (concentration, cluster, cash), a fund exempt
  from the per-issuer cap, a cut to zero, and a cluster already over its cap clamped to zero rather
  than a negative position.
- **Committed cap** — the one limit that blocks instead of cutting, tested on the size actually taken.
- **Readings** — cost in R and the full-R position; none of them is a limit.
- **Entry window** — the ceiling, each of the three floors binding in turn, no window when the floor
  is above the ceiling, and a floor whose input is missing reported absent rather than zero.
- **Refusals** — missing aggregate risk or holdings, an add-on, no usable ATR.
- **Reserve** — the cash limit is measured without it; omitted or negative is refused.
- **Pinned** (`test_pinned.py`, `pinned_0_11.json`) — every field 0.11.0 returned is unchanged. Never re-record.
- **Config and CLI** — every key required, `clusters` even when empty, the file found from the
  working directory (not from `CLAUDE_PROJECT_DIR`), and a missing file named by its path.
