# /// script
# requires-python = ">=3.10"
# ///
"""PostToolUse Edit|Write|MultiEdit on specs/**/tasks.md (Hook 5a).

Enforce tasks.md shape: when `## Implementation Tasks` is present, `## Test Cases`
must also be present AND non-empty. Plan-time TDD anchor: test cases declared
before implementation tasks.

In refactor phase (.tdd_phase=refactor), changes to tasks.md trigger a warn
only — refactor shouldn't reshape the plan.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _lib import allow, block, check_skip, read_hook_input, read_tdd_phase, warn  # noqa: E402

HOOK_NAME = "tdd_tasks_shape"
TASKS_PATH_RE = re.compile(r"(?:^|[\\/])specs[\\/][^\\/]+[\\/]tasks\.md$")
SECTION_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)


def section_body(text: str, heading: str) -> str | None:
    """Return content under `## heading` until next `## ` or EOF. None if absent."""
    pat = re.compile(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s+|\Z)", re.MULTILINE | re.DOTALL)
    m = pat.search(text)
    return m.group(1) if m else None


def is_non_empty(body: str) -> bool:
    """Body has non-empty, non-comment, non-whitespace content."""
    for line in body.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("<!--") or s.startswith("-->"):
            continue
        return True
    return False


def main() -> None:
    if check_skip(HOOK_NAME):
        allow()
    data = read_hook_input()
    if data.get("tool_name") not in ("Edit", "Write", "MultiEdit"):
        allow()
    file_path = (data.get("tool_input", {}).get("file_path", "") or "").replace("\\", "/")
    if not TASKS_PATH_RE.search(file_path):
        allow()

    p = Path(file_path)
    if not p.exists():
        allow()
    text = p.read_text(encoding="utf-8")

    impl_body = section_body(text, "Implementation Tasks")
    if impl_body is None:
        allow()
    if not is_non_empty(impl_body):
        allow()

    if read_tdd_phase() == "refactor":
        warn(
            HOOK_NAME,
            f"tasks.md modified during refactor phase ({file_path}) — refactor should not reshape the plan",
        )

    test_body = section_body(text, "Test Cases")
    if test_body is None:
        block(
            HOOK_NAME,
            f"{file_path} has `## Implementation Tasks` but no `## Test Cases` section.\n"
            f"  TDD plan-time rule: declare test cases before implementation tasks.",
        )
    if not is_non_empty(test_body):
        block(
            HOOK_NAME,
            f"{file_path}: `## Test Cases` section is empty.\n"
            f"  Add at least one test case before declaring implementation tasks.",
        )

    # M4: RESUME ANCHOR — cold-start resumability. Existence gated here (same
    # proven section-presence pattern); truthfulness is NOT verifiable and
    # stays human (C2 acknowledged).
    anchor_body = section_body(text, "STATUS / RESUME ANCHOR")
    if anchor_body is None or not is_non_empty(anchor_body):
        block(
            HOOK_NAME,
            f"{file_path}: missing/empty `## STATUS / RESUME ANCHOR` section.\n"
            f"  A cold session must resume from this file alone — fill state /"
            f" next-step / known-debt (copy skeleton from specs/_template/tasks.md).",
        )
    allow()


if __name__ == "__main__":
    main()
