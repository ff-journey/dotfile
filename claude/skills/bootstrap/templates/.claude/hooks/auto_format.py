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
from _lib import ConfigError, allow, check_skip, load_config, read_hook_input, warn  # noqa: E402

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

    extensions = cfg.get("format_extensions", DEFAULT_FORMAT_EXTENSIONS)
    if Path(file_path).suffix not in extensions:
        allow()  # formatter doesn't handle this type — skip, never corrupt

    fmt_cmd = cfg.get("format_cmd")
    if not fmt_cmd:
        warn(HOOK_NAME, "format_cmd not set in .claude/hooks_config.json — skipping")

    try:
        result = subprocess.run(
            shlex.split(fmt_cmd) + [file_path],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SEC,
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
