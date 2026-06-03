# /// script
# requires-python = ">=3.10"
# ///
"""PreToolUse Edit|Write|MultiEdit (M3): bilateral-review checkpoint —
STATELESS date rule.

Closes audit命题 A: bilateral review had ZERO active trigger — only passive
disclaimers. M3 is the missing ACTIVE stop: changing architecture-level docs
or a spec plan is BLOCKED (PreToolUse = before the write) until a review
outcome / explicit WAIVE is recorded in REVIEW.md.

Trigger files: project-root `CLAUDE.md`, or any `specs/**/plan.md`.

RE-ARCHITECTED (option 2): the prior once-per-session design relied on
cross-invocation shared state — that fragile class failed in dogfood THREE
times. This version is STATELESS:

  - editing `REVIEW.md` itself  -> allow (that's how you record)
  - editing a trigger file      -> REVIEW.md must contain a line with TODAY's
                                   date (YYYY-MM-DD); else block (before write)
  - anything else               -> allow

Cadence is once-per-DAY. No session_id, no flag files, no
$CLAUDE_PROJECT_DIR/cwd state dir. Ledger located via find_project_root() —
the SAME resolution every working hook proves reliable in production.

HONEST SCOPE (C2): enforces the checkpoint is not silently skipped and
prompts you to review; does NOT verify a review happened / was good — you are
the reviewer, by design. Waive-spam is intentionally VISIBLE (every waive is
an auditable append line in REVIEW.md). PreToolUse exit 2 = TRUE ACTIVE STOP
(prevents the change before it happens — what closes命题 A; PostToolUse would
be mere post-hoc feedback).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _lib import (  # noqa: E402
    allow,
    block,
    check_skip,
    find_project_root,
    read_hook_input,
    today_iso,
)

HOOK_NAME = "review_checkpoint"
LEDGER_REL = "REVIEW.md"
PLAN_RE = re.compile(r"^specs/[^/]+/plan\.md$")


def main() -> None:
    if check_skip(HOOK_NAME):
        allow()
    data = read_hook_input()
    if data.get("tool_name") not in ("Edit", "Write", "MultiEdit"):
        allow()
    fp = (data.get("tool_input", {}).get("file_path", "") or "").replace("\\", "/")
    if not fp:
        allow()

    root = find_project_root()
    try:
        rel = Path(fp).resolve().relative_to(root).as_posix()
    except ValueError:
        allow()

    if rel == LEDGER_REL:
        allow()  # recording the review/waive is always allowed

    is_trigger = rel == "CLAUDE.md" or bool(PLAN_RE.match(rel))
    if not is_trigger:
        allow()

    ledger = root / LEDGER_REL
    today = today_iso()
    if ledger.exists() and today in ledger.read_text(encoding="utf-8"):
        allow()  # a review/waive was recorded today — stay quiet

    block(
        HOOK_NAME,
        f"{rel} change — BILATERAL-REVIEW checkpoint (audit命题 A), no "
        f"REVIEW.md entry for today ({today}).\n"
        f"  Append ONE line to {LEDGER_REL} (writing it satisfies the "
        f"checkpoint for the rest of the day):\n"
        f"  `{today} {rel} — reviewed: <outcome> | WAIVED: <reason>`\n"
        "  Spin up your separate audit session, or WAIVE explicitly (waives "
        "are visible/auditable in REVIEW.md — that is the point).\n"
        "  (Gate enforces the checkpoint is not silently skipped; it does NOT "
        "verify the review was done/good — you are the reviewer, by design.)",
    )


if __name__ == "__main__":
    main()
