# /// script
# requires-python = ">=3.10"
# ///
"""PostToolUse Edit|Write|MultiEdit: auto-format the file just touched.

Warn-only (exit 1) on failure — never blocks Claude's workflow.
Reads `format_cmd` + `format_extensions` from hooks_config.json.

ROOT-CAUSE NOTE (Fix A): the original bug was passing an explicit file path
to the formatter (`fmt_cmd + [file_path]`), which OVERRIDES ruff's own
extension discovery. `ruff format somefile.json` formats JSON *as Python*
(4-space + magic trailing comma) and silently corrupts it into invalid JSON.
Mitigation: only invoke the formatter on extensions it actually handles
(`format_extensions`, default [".py"]). Non-matching files -> allow() (not
formatted, but never corrupted — unformatted > corrupted).

SINGLE-FORMATTER ASSUMPTION: this model supports exactly one formatter per
stack. A stack wanting ruff(.py) + prettier(.json/.md) is NOT supported here;
non-.py files simply go unformatted. Multi-formatter mapping is deferred to a
future version and MUST stay explicit (see SKILL.md), not silently inherited.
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
    check_skip,
    find_project_root,
    find_tier,
    load_config,
    read_hook_input,
    warn,
)

HOOK_NAME = "auto_format"
TIMEOUT_SEC = 30
DEFAULT_FORMAT_EXTENSIONS = [".py"]


def main() -> None:
    if check_skip(HOOK_NAME):
        allow()
    data = read_hook_input()
    if data.get("tool_name") not in ("Edit", "Write", "MultiEdit"):
        allow()
    file_path = data.get("tool_input", {}).get("file_path", "")
    if not file_path:
        allow()

    try:
        cfg = load_config()
    except ConfigError as e:
        # warn-only contract: never block the workflow. But be LOUD in the
        # warn channel — config corruption must not vanish silently.
        warn(HOOK_NAME, f"config invalid, formatting skipped:\n{e}")

    # 0.10 tier dispatch (plan P9 / KD13). Find which tier this file belongs
    # to; pull format_cmd / format_cwd / format_extensions from there.
    project_root = find_project_root()
    abs_path = Path(file_path).resolve()
    try:
        tier = find_tier(abs_path, project_root, cfg)
    except ConfigError as e:
        warn(HOOK_NAME, f"tier dispatch failed, formatting skipped:\n{e}")
    if tier is None:
        allow()  # file outside any tier — not our concern

    extensions = tier.get("format_extensions", DEFAULT_FORMAT_EXTENSIONS)
    if Path(file_path).suffix not in extensions:
        allow()  # formatter doesn't handle this type — skip, never corrupt

    fmt_cmd = tier.get("format_cmd")
    if not fmt_cmd:
        warn(HOOK_NAME, f"tier {tier.get('name', '?')}: format_cmd not set — skipping")

    # 0.10: subprocess cwd = tier.format_cwd (default = path_prefix); formatter
    # operates from the tier's working directory (plan P9: no `cd X && cmd`
    # in command string — cwd handles it).
    fmt_cwd_rel = tier.get("format_cwd", tier.get("path_prefix", ""))
    fmt_cwd = project_root / fmt_cwd_rel if fmt_cwd_rel else project_root

    try:
        result = subprocess.run(
            shlex.split(fmt_cmd) + [file_path],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SEC,
            cwd=fmt_cwd,
        )
    except subprocess.TimeoutExpired:
        warn(HOOK_NAME, f"format command timed out after {TIMEOUT_SEC}s on {file_path}")
    except FileNotFoundError:
        warn(HOOK_NAME, f"format command not found: {fmt_cmd.split()[0]}")

    if result.returncode != 0:
        warn(HOOK_NAME, f"format failed on {file_path}:\n{result.stderr or result.stdout}")
    allow()


if __name__ == "__main__":
    main()
