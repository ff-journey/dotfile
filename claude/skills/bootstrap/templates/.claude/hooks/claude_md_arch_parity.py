# /// script
# requires-python = ">=3.10"
# ///
"""PostToolUse Edit|Write|MultiEdit (M1): CLAUDE.md `## Module Map` <-> src
bijection. Closes the MECHANICAL slice of the "CLAUDE.md silently goes stale
vs code" gap (audit命题 D): module added/removed/renamed is the most common
long-tail architecture drift and it is deterministically checkable.

HONEST SCOPE (C2): structural NAME parity only. A module whose behavior
changed but whose name is unchanged is NOT caught here — semantic staleness
stays a human/bilateral-review concern (acknowledged, by design, not hidden).

Trigger: the touched file is `CLAUDE.md`, OR matches a src_pattern from
hooks_config.json. Either side changing re-checks the bijection.

FLAT-SRC PREMISE (declared, not silently assumed): module enumeration globs
`src_pattern` with `{module}`→`*` (one path segment), matching the project's
deliberate FLAT src layout (same single-segment `{module}` assumption used by
tdd_red_first). Nested `src/<pkg>/sub/mod.py` is intentionally out of scope —
the bootstrap convention is flat src; a stack needing nested layout must
revisit `{module}` semantics across all hooks, not just this one.
"""

from __future__ import annotations

import json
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
    warn,
)

HOOK_NAME = "claude_md_arch_parity"


def _as_list(v) -> list[str]:
    if v is None:
        return []
    return list(v) if isinstance(v, list) else [v]


def _pattern_regex(pattern: str) -> re.Pattern[str]:
    parts = pattern.split("{module}")
    if len(parts) != 2:
        raise ValueError(f"pattern needs exactly one {{module}}: {pattern!r}")
    return re.compile("^" + re.escape(parts[0]) + r"(?P<m>.+)" + re.escape(parts[1]) + "$")


def _src_modules(root: Path, patterns: list[str]) -> set[str]:
    mods: set[str] = set()
    for pat in patterns:
        glob = pat.replace("{module}", "*")
        rx = _pattern_regex(pat)
        for p in root.glob(glob):
            rel = p.relative_to(root).as_posix()
            mm = rx.match(rel)
            if not mm:
                continue
            stem = mm.group("m")
            base = stem.rsplit("/", 1)[-1]
            if base.startswith("_") or base.startswith("test_"):
                continue
            mods.add(base)
    return mods


def _listed_modules(claude_md: str) -> set[str] | None:
    """Module names from the `## Module Map` section. None if section absent."""
    m = re.search(r"^##\s+Module Map\s*$(.*?)(?=^##\s+|\Z)", claude_md, re.MULTILINE | re.DOTALL)
    if m is None:
        return None
    body = m.group(1)
    listed: set[str] = set()
    for line in body.splitlines():
        s = line.strip()
        if not s or s.startswith("<!--") or s.startswith("-->"):
            continue
        mm = re.match(r"-\s+`?([A-Za-z0-9_./]+?)`?\s+[—-]", s)
        if mm:
            listed.add(mm.group(1).rsplit("/", 1)[-1])
    return listed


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
        cfg = load_config()
    except ConfigError as e:
        block(HOOK_NAME, f"cannot check Module Map parity with invalid config:\n{e}")
    patterns = _as_list(cfg.get("src_pattern"))
    if not patterns:
        warn(HOOK_NAME, "src_pattern not set — skipping Module Map parity")

    # Robust relativization (same approach as tdd_red_first): resolve, then
    # relative_to(root). Avoids the ad-hoc string-splitting path bugs.
    try:
        rel = Path(fp).resolve().relative_to(root).as_posix()
    except ValueError:
        allow()  # outside project — not our concern
    is_claude_md = rel == "CLAUDE.md"
    is_src = any(_pattern_regex(p).match(rel) for p in patterns)
    if not (is_claude_md or is_src):
        allow()

    claude_path = root / "CLAUDE.md"
    if not claude_path.exists():
        allow()  # nothing to enforce against yet
    listed = _listed_modules(claude_path.read_text(encoding="utf-8"))
    if listed is None:
        block(HOOK_NAME, "CLAUDE.md has no `## Module Map` section (M1 requires it).")

    actual = _src_modules(root, patterns)
    if not actual:
        allow()  # no src modules yet — placeholder line is fine

    missing = sorted(actual - listed)  # in src, not documented
    orphan = sorted(listed - actual - {"_none"})  # documented, no such module
    if missing or orphan:
        block(
            HOOK_NAME,
            "CLAUDE.md `## Module Map` out of sync with src/ (structural drift):\n"
            f"  missing (add a line): {missing}\n"
            f"  orphan (remove the line): {orphan}\n"
            "  Module Map is a mechanical bijection — one line per src module.",
        )

    # Hooks-table parity (the dogfood blind spot fix): render_fixtures item 9
    # only guards the RENDERED template; a long-lived project's OWN CLAUDE.md
    # had no mechanical guard and drifted (count said N, table listed M). This
    # runs the same bijection LIVE on any CLAUDE.md edit, in any project.
    err = _hooks_parity(root, claude_path.read_text(encoding="utf-8"))
    if err:
        block(HOOK_NAME, err)
    allow()


def _hooks_parity(root: Path, claude_text: str) -> str | None:
    hooks_dir = root / ".claude" / "hooks"
    settings = root / ".claude" / "settings.json"
    if not hooks_dir.is_dir() or not settings.exists():
        return None  # not a fully-rendered project yet — skip this sub-check
    files = sorted(p.stem for p in hooks_dir.glob("*.py") if p.stem != "_lib")
    if not files:
        return None
    m = re.search(r"(\d+)\s+hooks in `?\.claude/hooks", claude_text)
    if not m:
        return "CLAUDE.md has no `N hooks in .claude/hooks/` count line."
    claimed = int(m.group(1))
    # SEV-3a fix: scope rows to the `## Hooks reference` section so we KNOW
    # those rows are meant to name hooks → enables SYMMETRIC orphan detection
    # (a row naming a non-existent hook), like Module Map has. The old
    # `set(rows) & set(files)` intersected orphans away → asymmetric blind.
    sec = re.search(
        r"^##\s+Hooks reference\s*$(.*?)(?=^##\s+|\Z)",
        claude_text,
        re.MULTILINE | re.DOTALL,
    )
    sec_body = sec.group(1) if sec else ""
    table = sorted(set(re.findall(r"^\|\s*([a-z][a-z_]+)\b", sec_body, re.MULTILINE)))
    try:
        sj = json.loads(settings.read_text(encoding="utf-8"))
        registered = sorted(
            {
                re.search(r"/([a-z_]+)\.py", h["command"]).group(1)
                for grp in sj.get("hooks", {}).values()
                for entry in grp
                for h in entry.get("hooks", [])
                if re.search(r"/([a-z_]+)\.py", h.get("command", ""))
            }
        )
    except (json.JSONDecodeError, OSError):
        return "CLAUDE.md hooks-parity: settings.json unreadable."
    if claimed != len(files) or set(table) != set(files) or set(registered) != set(files):
        fileset = set(files)
        return (
            "CLAUDE.md Hooks table drifted from reality (the very drift this "
            "batch claims to kill — self-consistency required):\n"
            f"  .claude/hooks/*.py = {len(files)} {files}\n"
            f"  CLAUDE.md count    = {claimed}"
            f"{'  (MISMATCH)' if claimed != len(files) else ''}\n"
            f"  CLAUDE.md table    = {len(table)} {table}\n"
            f"    table missing (add row): {sorted(fileset - set(table))}\n"
            f"    table orphan (del row):  {sorted(set(table) - fileset)}\n"
            f"  settings.json reg  = {len(registered)} {registered}\n"
            f"    reg missing: {sorted(fileset - set(registered))}\n"
            f"    reg orphan:  {sorted(set(registered) - fileset)}\n"
            "  Fix count + table rows + settings to match the hook files."
        )
    return None


if __name__ == "__main__":
    main()
