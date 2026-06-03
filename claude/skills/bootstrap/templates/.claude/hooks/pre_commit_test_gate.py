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
from _lib import ConfigError, allow, block, check_skip, load_config, read_hook_input  # noqa: E402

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
    test_cmd = cfg.get("test_cmd")
    if not test_cmd:
        block(HOOK_NAME, "test_cmd not set in .claude/hooks_config.json — refusing commit without test gate")

    try:
        result = subprocess.run(
            shlex.split(test_cmd),
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SEC,
        )
    except subprocess.TimeoutExpired:
        block(HOOK_NAME, f"test command timed out after {TIMEOUT_SEC}s")
    except FileNotFoundError:
        block(HOOK_NAME, f"test command not found: {test_cmd.split()[0]}")

    if result.returncode != 0:
        tail = (result.stdout + result.stderr).strip().splitlines()[-20:]
        block(
            HOOK_NAME,
            f"tests failed (exit {result.returncode}) — commit blocked\n"
            f"  cmd: {test_cmd}\n  tail:\n    " + "\n    ".join(tail) +
            f"\n  override: set CLAUDE_SKIP_HOOK={HOOK_NAME} if you really need to commit broken tests",
        )
    allow()


if __name__ == "__main__":
    main()
