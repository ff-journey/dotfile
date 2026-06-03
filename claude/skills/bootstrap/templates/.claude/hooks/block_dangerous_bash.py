# /// script
# requires-python = ">=3.10"
# ///
"""PreToolUse Bash matcher: block destructive / irreversible commands.

Conservative by design — false positives are recoverable via escape hatch
(CLAUDE_SKIP_HOOK=block_dangerous_bash); a missed destructive command is not.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _lib import allow, block, check_skip, read_hook_input  # noqa: E402

HOOK_NAME = "block_dangerous_bash"

DANGEROUS_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\brm\s+-[a-z]*r[a-z]*f\b", re.IGNORECASE), "rm -rf (recursive force delete)"),
    (re.compile(r"\brm\s+-[a-z]*f[a-z]*r\b", re.IGNORECASE), "rm -fr (recursive force delete)"),
    (re.compile(r"\bsudo\s+rm\s+-[a-z]*r", re.IGNORECASE), "sudo rm -r (recursive delete as root)"),
    (re.compile(r"\bchmod\s+-R\s+0?7{3}\b"), "chmod -R 777 (world-writable recursively)"),
    (
        re.compile(r"\b(curl|wget)\b[^|;&]*\|\s*(sh|bash|zsh|sudo\s+sh|sudo\s+bash)\b"),
        "piping remote script to shell (curl|sh / wget|sh)",
    ),
    (
        re.compile(r"\bgit\s+push\b[^;&|]*--force(?!-with-lease)\b"),
        "git push --force (use --force-with-lease)",
    ),
    # Standalone -f short flag: must be a whole token (\s-f\b) so it never eats
    # --force / --force-with-lease substrings. Other force-push forms
    # (+refspec, --mirror, --delete) are a known conservative gap, not expanded here.
    (
        re.compile(r"\bgit\s+push\b[^;&|]*\s-f\b"),
        "git push -f (force push, use --force-with-lease)",
    ),
    (re.compile(r"\bgit\s+reset\s+--hard\b"), "git reset --hard (loses uncommitted work)"),
    (re.compile(r"\bgit\s+clean\s+-[a-z]*f\b", re.IGNORECASE), "git clean -f (deletes untracked)"),
    (re.compile(r"\bgit\s+branch\s+-D\b"), "git branch -D (force delete branch)"),
    # SQL DDL: only flag when called via a DB client at start of command, avoid false positives on echo/grep/text.
    (
        re.compile(
            r"^\s*(psql|mysql|sqlite3|mongosh|pg_query)\b[^|;&]*\b(DROP|TRUNCATE)\s+(TABLE|DATABASE|SCHEMA)\b",
            re.IGNORECASE | re.MULTILINE,
        ),
        "destructive SQL DDL via DB client",
    ),
    (re.compile(r"\bdd\b[^;&|]*\bof=/dev/"), "dd writing to /dev (device wipe)"),
    (re.compile(r"\bmkfs(\.\w+)?\s"), "mkfs (filesystem format)"),
    (re.compile(r">\s*/dev/sd[a-z]"), "redirect to raw disk device"),
    (re.compile(r":\s*\(\s*\)\s*\{[^}]*:\s*\|\s*:[^}]*\}\s*;"), "fork bomb"),
]


def main() -> None:
    if check_skip(HOOK_NAME):
        allow()
    data = read_hook_input()
    if data.get("tool_name") != "Bash":
        allow()
    command = data.get("tool_input", {}).get("command", "")
    if not command:
        allow()
    for pattern, reason in DANGEROUS_PATTERNS:
        if pattern.search(command):
            block(
                HOOK_NAME,
                f"{reason}\n  command: {command}\n"
                f"  override: set CLAUDE_SKIP_HOOK={HOOK_NAME} for this session if intentional",
            )
    allow()


if __name__ == "__main__":
    main()
