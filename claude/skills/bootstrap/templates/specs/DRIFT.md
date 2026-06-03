# Drift ledger

Append-only. One line per DAY that touches `src/` — the gate is
TIER-AGNOSTIC (fires on any src edit; motivating case is the mid/light
Light-SDD tiers that produce no tasks.md, but heavy-tier records here too).
Turns invisible cumulative CLAUDE.md / spec drift into a VISIBLE debt list,
batch-reconciled at the next heavy spec or on a cadence.

Hook `drift_ledger` (M2, STATELESS date-rule): a `src/` edit is blocked
unless this file contains a line with TODAY's date (YYYY-MM-DD); appending
such a line satisfies the gate for the rest of the day. No session/flag
state (the prior once-per-session design's cross-invocation shared state
failed in dogfood 3×). Honest scope (C2): the hook enforces a dated drift
line was *recorded*, NOT that "impact: none" is truthful — human/bilateral.

Format: `<YYYY-MM-DD> touched <area> — CLAUDE.md/spec impact: none | deferred→#NN | done`

<!-- entries below, newest last -->
