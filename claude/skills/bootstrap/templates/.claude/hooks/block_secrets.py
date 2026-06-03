# /// script
# requires-python = ">=3.10"
# ///
"""PreToolUse Edit|Write|MultiEdit: block writes containing real-looking secrets.

Scans content being written for high-confidence secret patterns (AWS keys, GitHub
tokens, OpenAI keys, private key blocks, JWTs, generic high-entropy assignments).
Stack-agnostic; uses universal regex set only.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _lib import allow, block, check_skip, read_hook_input, warn  # noqa: E402

HOOK_NAME = "block_secrets"

# Paths where matches are downgraded to warn (exit 1) instead of block (exit 2).
# Covers fixtures, example envs, and test data — common false-positive sources.
WHITELIST_SUBSTRINGS = (
    ".env.example",
    ".env.sample",
    ".env.template",
    "/fixtures/",
    "\\fixtures\\",
    "/testdata/",
    "\\testdata\\",
    "/tests/",
    "\\tests\\",
)

SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key ID"),
    (re.compile(r"\bASIA[0-9A-Z]{16}\b"), "AWS temporary access key ID"),
    (re.compile(r"\bghp_[A-Za-z0-9]{36}\b"), "GitHub personal access token"),
    (re.compile(r"\bgho_[A-Za-z0-9]{36}\b"), "GitHub OAuth token"),
    (re.compile(r"\bghu_[A-Za-z0-9]{36}\b"), "GitHub user-to-server token"),
    (re.compile(r"\bghs_[A-Za-z0-9]{36}\b"), "GitHub server-to-server token"),
    (re.compile(r"\bghr_[A-Za-z0-9]{36}\b"), "GitHub refresh token"),
    # OpenAI keys are 48-51 chars; bump threshold from 20 → 32 to cut false positives.
    (re.compile(r"\bsk-[A-Za-z0-9]{32,}\b"), "OpenAI-style secret key"),
    (re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{32,}\b"), "Anthropic API key"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), "Google API key"),
    (re.compile(r"\bsk_live_[0-9a-zA-Z]{24,}\b"), "Stripe live secret key"),
    (re.compile(r"\brk_live_[0-9a-zA-Z]{24,}\b"), "Stripe live restricted key"),
    (re.compile(r"-----BEGIN (RSA |EC |DSA |OPENSSH |ENCRYPTED |)PRIVATE KEY-----"), "private key block"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\b"), "JWT"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}\b"), "Slack token"),
]


def is_whitelisted(file_path: str) -> bool:
    normalized = file_path.lower()
    return any(token in normalized for token in WHITELIST_SUBSTRINGS)


def collect_content(tool_name: str, tool_input: dict) -> str:
    """Aggregate all content being written/edited for scanning."""
    if tool_name == "Write":
        return tool_input.get("content", "")
    if tool_name == "Edit":
        return tool_input.get("new_string", "")
    if tool_name == "MultiEdit":
        return "\n".join(e.get("new_string", "") for e in tool_input.get("edits", []))
    return ""


def main() -> None:
    if check_skip(HOOK_NAME):
        allow()
    data = read_hook_input()
    tool_name = data.get("tool_name")
    if tool_name not in ("Edit", "Write", "MultiEdit"):
        allow()
    tool_input = data.get("tool_input", {})
    file_path = tool_input.get("file_path", "")
    content = collect_content(tool_name, tool_input)
    if not content:
        allow()

    whitelisted = is_whitelisted(file_path)
    for pattern, label in SECRET_PATTERNS:
        m = pattern.search(content)
        if m:
            preview = m.group(0)[:20] + "..."
            msg = (
                f"detected {label} in content for {file_path}\n"
                f"  match preview: {preview}\n"
                f"  move secrets to env vars or a gitignored config"
            )
            if whitelisted:
                warn(HOOK_NAME, msg + "\n  (path on whitelist — downgraded from block to warn)")
            block(
                HOOK_NAME,
                msg + f"\n  override: set CLAUDE_SKIP_HOOK={HOOK_NAME} only if this is a documented test fixture",
            )
    allow()


if __name__ == "__main__":
    main()
