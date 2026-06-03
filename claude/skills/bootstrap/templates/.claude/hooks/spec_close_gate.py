# /// script
# requires-python = ">=3.10"
# ///
"""PostToolUse Edit|Write|MultiEdit on specs/**/tasks.md (spec-close gate).

WHY (C1): spec-close reconciliation is a FEATURE-period concern. Putting it as
SKILL.md prose (bootstrap-period) would never fire. So it is a hook rendered
INTO the project, triggered deterministically — same proven shape as 5a
(tdd_tasks_shape requires a section; this requires an attestation artifact).

Trigger: when a spec's tasks.md `## Definition of Done` section is fully
checked ([x], >=1, language-agnostic) AND the sibling RECONCILED.md is missing
OR lacks a required non-empty section -> exit 2.

HONEST SCOPE (C2): this gate only enforces that the reconciliation pass was
PERFORMED AND RECORDED (artifact exists, sections non-empty). It does NOT and
CANNOT verify the reconciliation is semantically correct — that still requires
bilateral review. grep/diff are aids, not proofs. (blind#2 封口)

PostToolUse: exit 2 cannot un-write tasks.md; it is loud feedback so the next
step produces RECONCILED.md (same semantics as 5a).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _lib import allow, block, check_skip, read_hook_input  # noqa: E402

HOOK_NAME = "spec_close_gate"
TASKS_RE = re.compile(r"(?:^|[\\/])specs[\\/][^\\/]+[\\/]tasks\.md$")
REQUIRED_SECTIONS = (
    "plan↔code",
    "CLAUDE.md promotion",
    "code-comment knowledge",
    "live↔template",
    "scope-limit ack",
)


def _section_body(text: str, heading: str) -> str | None:
    pat = re.compile(
        rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s+|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    m = pat.search(text)
    return m.group(1) if m else None


def _non_empty(body: str) -> bool:
    for line in body.splitlines():
        s = line.strip()
        if not s or s.startswith("<!--") or s.startswith("-->"):
            continue
        return True
    return False


def _dod_all_checked(tasks_text: str) -> bool:
    """True iff the `## Definition of Done` section has >=1 checkbox and zero
    unchecked. LANGUAGE-AGNOSTIC: anchors on the stable English heading
    `## Definition of Done` (present in specs/_template/tasks.md AND any spec
    derived from it), NOT on a localized '硬门' subsection. The previous
    `^###\\s+硬门` regex made the gate permanently dormant in every rendered
    project (only clue_cli's hand-written Chinese subsection matched) — a
    dogfood-masked SEV-1; this is its fix."""
    m = re.search(
        r"^##\s+Definition of Done\s*$(.*?)(?=^##\s+|\Z)",
        tasks_text,
        re.MULTILINE | re.DOTALL,
    )
    if not m:
        return False
    body = m.group(1)  # includes any ###硬门/###软门 subsections verbatim
    checked = len(re.findall(r"^\s*-\s*\[x\]", body, re.MULTILINE | re.IGNORECASE))
    unchecked = len(re.findall(r"^\s*-\s*\[ \]", body, re.MULTILINE))
    return checked >= 1 and unchecked == 0


def main() -> None:
    if check_skip(HOOK_NAME):
        allow()
    data = read_hook_input()
    if data.get("tool_name") not in ("Edit", "Write", "MultiEdit"):
        allow()
    fp = (data.get("tool_input", {}).get("file_path", "") or "").replace("\\", "/")
    if not TASKS_RE.search(fp):
        allow()

    tasks_path = Path(fp)
    if not tasks_path.exists():
        allow()
    tasks_text = tasks_path.read_text(encoding="utf-8")

    if not _dod_all_checked(tasks_text):
        allow()  # spec not closed yet — gate dormant

    recon = tasks_path.parent / "RECONCILED.md"
    if not recon.exists():
        block(
            HOOK_NAME,
            f"Definition of Done fully checked but {recon} is missing.\n"
            f"  spec-close requires a reconciliation attestation. Copy "
            f"specs/_template/RECONCILED.md and fill all sections.\n"
            f"  (Gate enforces the pass was RECORDED, not that it is correct — "
            f"semantic correctness still needs bilateral review.)",
        )
    rtext = recon.read_text(encoding="utf-8")
    missing = []
    for sec in REQUIRED_SECTIONS:
        body = _section_body(rtext, sec)
        if body is None or not _non_empty(body):
            missing.append(sec)
    if missing:
        block(
            HOOK_NAME,
            f"{recon} present but these sections are missing/empty: {missing}\n"
            f"  Every reconciliation section must be addressed (N/A + reason is OK).",
        )
    allow()


if __name__ == "__main__":
    main()
