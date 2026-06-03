# Bilateral-review ledger

Append-only. The cross-conversation maintenance paradigm relies on bilateral
review (you spin up a separate audit session). Audit命题 A found this had
ZERO active trigger — only passive disclaimers. Hook `review_checkpoint` (M3)
adds the missing active stop.

When CLAUDE.md (architecture/glossary) or a spec's plan.md changes, the edit
is blocked BEFORE it happens (PreToolUse) unless this file has a line with
TODAY's date — a review record or an explicit WAIVE. Appending such a line
satisfies the checkpoint for the rest of the day. STATELESS date-rule: no
session/flag state (the prior once-per-session design failed in dogfood 3×).

**Waive-spam is intentionally VISIBLE**: every waive is an append line here,
auditable. The gate makes the bad path visible, not impossible.

HONEST SCOPE (C2): the hook enforces the checkpoint is not silently skipped
and actively prompts you to review. It does NOT verify a review happened or
was good — you are the reviewer; that is by design, not a hidden gap.

Format:
`<YYYY-MM-DD> <CLAUDE.md|specs/NNN/plan.md> — reviewed: <outcome> | WAIVED: <reason>`

<!-- entries below, newest last -->
