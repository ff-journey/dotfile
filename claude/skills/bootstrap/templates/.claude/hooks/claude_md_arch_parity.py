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


def _module_map_body(claude_md: str) -> str | None:
    """Return the body of `## Module Map` section. None if section absent."""
    m = re.search(r"^##\s+Module Map\s*$(.*?)(?=^##\s+|\Z)", claude_md, re.MULTILINE | re.DOTALL)
    return m.group(1) if m else None


def _parse_module_lines(body: str) -> set[str]:
    """Extract module names from a Module Map body region (used per tier subsection)."""
    listed: set[str] = set()
    for line in body.splitlines():
        s = line.strip()
        if not s or s.startswith("<!--") or s.startswith("-->"):
            continue
        mm = re.match(r"-\s+`?([A-Za-z0-9_./]+?)`?\s+[—-]", s)
        if mm:
            listed.add(mm.group(1).rsplit("/", 1)[-1])
    return listed


def _listed_per_tier(module_map_body: str) -> dict[str, set[str]] | None:
    """0.10: parse `### tier: <name>` subsections into {tier_name: set[module]}.

    Returns None if Module Map body has zero `### tier:` subsections (= legacy
    flat layout — see plan P6 "旧平铺隔离": new M1 vacuously true allows;
    real legacy projects use copied 0.9.3 hook so this branch is not hit by
    them anyway)."""
    # Find all "### tier: <name>" subsections
    subs = list(
        re.finditer(
            r"^###\s+tier:\s+(\S+)\s*$",
            module_map_body,
            re.MULTILINE,
        )
    )
    if not subs:
        return None  # flat layout
    out: dict[str, set[str]] = {}
    for i, m in enumerate(subs):
        name = m.group(1)
        start = m.end()
        end = subs[i + 1].start() if i + 1 < len(subs) else len(module_map_body)
        out[name] = _parse_module_lines(module_map_body[start:end])
    return out


def _actual_per_tier(root: Path, tiers: list[dict]) -> dict[str, set[str]]:
    """Glob each tier's src files; key by tier name."""
    out: dict[str, set[str]] = {}
    for tier in tiers:
        name = tier.get("name", "?")
        prefix = tier.get("path_prefix", "")
        tier_root = root / prefix if prefix else root
        patterns = _as_list(tier.get("src_pattern"))
        if not patterns:
            out[name] = set()
            continue
        out[name] = _src_modules(tier_root, patterns)
    return out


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
    tiers = cfg.get("tiers")
    if not isinstance(tiers, list) or not tiers:
        warn(HOOK_NAME, "tiers not set in hooks_config.json — skipping Module Map parity")

    # Trigger check: CLAUDE.md edit OR a src file in any tier.
    try:
        rel = Path(fp).resolve().relative_to(root).as_posix()
    except ValueError:
        allow()
    is_claude_md = rel == "CLAUDE.md"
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
    if not (is_claude_md or is_src):
        allow()

    claude_path = root / "CLAUDE.md"
    if not claude_path.exists():
        allow()
    claude_text = claude_path.read_text(encoding="utf-8")
    body = _module_map_body(claude_text)
    if body is None:
        block(HOOK_NAME, "CLAUDE.md has no `## Module Map` section (M1 requires it).")

    # 0.10 tier-aware: parse `### tier: <name>` subsections.
    listed_per_tier = _listed_per_tier(body)
    if listed_per_tier is None:
        # Legacy flat layout (no `### tier:` subsections). Per plan P6: silent
        # vacuous-true allow — clue_cli等 legacy 项目用 0.9.3 hook 副本不撞此
        # path；走到这里说明项目级 hook 已升 0.10 但 CLAUDE.md 还旧形态。
        # 不 block（避免假阳性）；hooks-parity 仍跑。
        actual_per_tier = {}
    else:
        actual_per_tier = _actual_per_tier(root, tiers)

    drift_msgs = []
    for tier_name, actual in actual_per_tier.items():
        listed = listed_per_tier.get(tier_name) if listed_per_tier else None
        if listed is None:
            if actual:
                drift_msgs.append(
                    f"  tier '{tier_name}': missing `### tier: {tier_name}` subsection\n"
                    f"    actual src modules: {sorted(actual)}"
                )
            continue
        if not actual:
            continue  # tier has no src yet — placeholder line is fine
        missing = sorted(actual - listed)
        orphan = sorted(listed - actual - {"_none"})
        if missing or orphan:
            drift_msgs.append(
                f"  tier '{tier_name}':\n"
                f"    missing (add a line): {missing}\n"
                f"    orphan (remove the line): {orphan}"
            )
    if drift_msgs:
        block(
            HOOK_NAME,
            "CLAUDE.md `## Module Map` out of sync with src/ (per-tier bijection):\n"
            + "\n".join(drift_msgs)
            + "\n  Module Map is a mechanical bijection per tier — one line per src module.",
        )

    # Hooks-table parity unchanged (栈无关).
    err = _hooks_parity(root, claude_text)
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
