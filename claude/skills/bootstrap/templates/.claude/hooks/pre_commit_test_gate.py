# /// script
# requires-python = ">=3.10"
# ///
"""PreToolUse Bash: block `git commit` if tests don't pass.

Commit detection (Fix 4): the old anchored regex `^\\s*git\\s+commit` missed
chained commands like `git add -A && git commit` (most common path) and could
false-match string literals. Replaced with shlex tokenization:

  - shlex.split handles quotes natively, so `echo "git commit"` becomes a
    single token "git commit" and never triggers (kills the string-literal FP).
  - Split tokens into segments on shell separators (&& || ; | newline).
  - A segment containing a `git` token AND an exact `commit` token (not
    `commit-tree`) triggers the gate — handles `git -C path commit` too.
  - shlex.split raising ValueError (malformed quotes) -> fail-SAFE: assume it
    could be a commit and run the gate. Prefer over-trigger (cost: one extra
    test run) over under-trigger (an ungated commit slips through).

Reads `test_cmd` from hooks_config.json.
"""

from __future__ import annotations

import shlex
import subprocess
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
)

HOOK_NAME = "pre_commit_test_gate"
TIMEOUT_SEC = 90
SEPARATORS = {"&&", "||", ";", "|", "\n", "&"}


def is_git_commit(command: str) -> bool:
    """True if any command segment is a `git ... commit` invocation."""
    try:
        tokens = shlex.split(command)
    except ValueError:
        return True  # malformed quotes -> fail-safe: gate it
    segment: list[str] = []
    segments = [segment]
    for tok in tokens:
        if tok in SEPARATORS:
            segment = []
            segments.append(segment)
        else:
            segment.append(tok)
    for seg in segments:
        if "git" in seg and "commit" in seg:  # exact token; 'commit-tree' excluded
            return True
    return False


def main() -> None:
    if check_skip(HOOK_NAME):
        allow()
    data = read_hook_input()
    if data.get("tool_name") != "Bash":
        allow()
    command = data.get("tool_input", {}).get("command", "")
    if not is_git_commit(command):
        allow()

    try:
        cfg = load_config()
    except ConfigError as e:
        # PreToolUse gate: fail-SAFE. Corrupt config must BLOCK the commit.
        block(HOOK_NAME, f"cannot gate commit with invalid config:\n{e}")

    # 0.10 multi-tier: collect (test_cmd, test_cwd) pairs from all tiers,
    # dedupe (same cmd + same cwd → merge), run sequentially. First non-zero
    # exit blocks the commit (plan P9 / spec AC6).
    project_root = find_project_root()
    tiers = cfg.get("tiers")
    if not isinstance(tiers, list) or not tiers:
        block(
            HOOK_NAME,
            "hooks_config.json missing 'tiers' (0.10 schema) — refusing commit without test gate",
        )

    pairs: list[tuple[str, str, str]] = []  # (test_cmd, test_cwd_rel, tier_name)
    seen: set[tuple[str, str]] = set()
    for tier in tiers:
        tc = tier.get("test_cmd")
        if not tc:
            continue  # tier opts out of pre-commit testing (e.g. java skeleton:skip)
        cwd_rel = tier.get("test_cwd", tier.get("path_prefix", ""))
        key = (tc, cwd_rel)
        if key in seen:
            continue
        seen.add(key)
        pairs.append((tc, cwd_rel, tier.get("name", "?")))

    if not pairs:
        block(
            HOOK_NAME,
            "no tier declares test_cmd — refusing commit without any test gate",
        )

    for test_cmd, cwd_rel, tier_name in pairs:
        cwd = project_root / cwd_rel if cwd_rel else project_root
        try:
            result = subprocess.run(
                shlex.split(test_cmd),
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SEC,
                cwd=cwd,
            )
        except subprocess.TimeoutExpired:
            block(HOOK_NAME, f"tier {tier_name}: test command timed out after {TIMEOUT_SEC}s")
        except FileNotFoundError:
            block(
                HOOK_NAME,
                f"tier {tier_name}: test command not found: {test_cmd.split()[0]}",
            )

        if result.returncode != 0:
            tail = (result.stdout + result.stderr).strip().splitlines()[-20:]
            block(
                HOOK_NAME,
                f"tier {tier_name}: tests failed (exit {result.returncode}) — commit blocked\n"
                f"  cmd: {test_cmd}\n  cwd: {cwd}\n  tail:\n    "
                + "\n    ".join(tail)
                + f"\n  override: set CLAUDE_SKIP_HOOK={HOOK_NAME} if you really need to commit broken tests",
            )

    allow()


if __name__ == "__main__":
    main()
