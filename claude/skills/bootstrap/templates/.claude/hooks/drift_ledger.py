# /// script
# requires-python = ">=3.10"
# ///
"""PreToolUse Edit|Write|MultiEdit (M2): drift-debt ledger — STATELESS date rule.

Closes audit命题 B. MOTIVATING case: mid/light Light-SDD tiers produce no
tasks.md → spec_close_gate never fires → that highest-frequency path had ZERO
doc/CLAUDE.md forcing function. SCOPE: TIER-AGNOSTIC (fires on ANY src/ edit;
heavy-tier benefits too — spec_close_gate is orthogonal). Turns invisible
cumulative drift into a VISIBLE append-only ledger.

RE-ARCHITECTED (option 2): the prior once-per-session design relied on
cross-invocation shared state (session flag under a project-root-derived
dir). That fragile class failed in dogfood THREE times. This version is
STATELESS:

  - editing `specs/DRIFT.md` itself  -> allow (that's how you record)
  - editing a src module             -> DRIFT.md must contain a line with
                                         TODAY's date (YYYY-MM-DD); else block
  - anything else                    -> allow

Cadence is once-per-DAY (not per-session): one drift line per day per project
that touches src. No session_id, no flag files, no $CLAUDE_PROJECT_DIR/cwd
state dir. Ledger located via find_project_root() — the SAME resolution every
working hook already proves reliable in production.

HONEST SCOPE (C2): enforces a dated drift line was RECORDED, not that
"impact: none" is truthful. Truthfulness stays human/bilateral.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _lib import (  # noqa: E402
    ConfigError,
    allow,
    block,
    check_skip,
    find_project_root,
    load_config,
    read_hook_input,
    today_iso,
)

HOOK_NAME = "drift_ledger"
LEDGER_REL = "specs/DRIFT.md"


def _as_list(v) -> list[str]:
    if v is None:
        return []
    return list(v) if isinstance(v, list) else [v]


def _pattern_regex(pattern: str) -> re.Pattern[str]:
    parts = pattern.split("{module}")
    if len(parts) != 2:
        raise ValueError(f"pattern needs one {{module}}: {pattern!r}")
    return re.compile("^" + re.escape(parts[0]) + r"(?P<m>.+)" + re.escape(parts[1]) + "$")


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
        allow()  # recording drift is always allowed (it satisfies the gate)

    try:
        cfg = load_config()
    except ConfigError as e:
        block(HOOK_NAME, f"cannot run drift ledger with invalid config:\n{e}")
    # 0.10 tier-aware: scan src_pattern across all tiers (prefixed by
    # path_prefix). Hit any tier → counts as src edit.
    tiers = cfg.get("tiers") or []
    is_src = False
    for tier in tiers:
        prefix = tier.get("path_prefix", "")
        for p in _as_list(tier.get("src_pattern")):
            full_pat = (prefix + "/" + p) if prefix else p
            try:
                if _pattern_regex(full_pat).match(rel):
                    is_src = True
                    break
            except ValueError:
                continue
        if is_src:
            break
    if not is_src:
        allow()  # not a src module of any tier

    ledger = root / LEDGER_REL
    today = today_iso()
    if ledger.exists() and today in ledger.read_text(encoding="utf-8"):
        allow()  # a drift line was recorded today — stay quiet

    block(
        HOOK_NAME,
        f"src/ edit with no drift-ledger entry for today ({today}).\n"
        f"  Append ONE line to {LEDGER_REL} (writing it satisfies the gate "
        f"for the rest of the day):\n"
        f"  `{today} touched <area> — CLAUDE.md/spec impact: none|deferred→#NN|done`\n"
        "  (M2 stateless date-rule: long-tail cumulative drift → visible debt "
        "list. The gate records the decision; it does NOT verify 'none' is "
        "true — that's your/bilateral call.)",
    )


if __name__ == "__main__":
    main()
