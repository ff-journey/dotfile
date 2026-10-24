"""Shared helpers for bootstrap hooks.

============================================================================
HARD CONSTRAINT: STDLIB ONLY.
============================================================================
Hook entry scripts run under `uv run --script hook.py`, which creates an
ephemeral env from the entry script's PEP 723 declared deps. This module is
imported via `sys.path.insert` — it does NOT see those deps. If `_lib.py`
ever needs a third-party package, the architecture is wrong: either move the
helper into each entry script, or declare the dep in EVERY entry script's
PEP 723 block. Do not import non-stdlib here.

Contract for hook scripts:
  - read stdin JSON via read_hook_input()
  - check escape hatch first via check_skip(HOOK_NAME)
  - terminate with allow() / warn() / block() — never raise
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, NoReturn

# cp936 教训的**另一个方向**，2026-10-14 评审实测抓出。
# 原先只守了 stdin 的 decode（read_hook_input），没守 stderr 的 encode：
# Windows 上 print(..., file=sys.stderr) 用 locale codepage（zh-CN 为 cp936）
# 编码，而 Claude Code 按 UTF-8 解 → **所有中文 BLOCK 文案到 Claude 和人眼里
# 全是乱码**。后果不是美观问题：闸拦下来时"该怎么办"的唯一可读信号不可读，
# 等于 fail-loud 退化成 fail-silent-ish。
# errors="replace" 保证即使遇到不可编码字符也不抛异常（hook 不许 raise）。
try:
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):  # 非 TextIOWrapper / 已重定向等罕见情形
    pass


class ConfigError(Exception):
    """hooks_config.json exists but is unparseable.

    Raised by load_config so each hook's main() can decide severity:
    PreToolUse gates -> block(); auto_format -> warn(). _lib raises;
    hook boundary catches. (The 'hooks never raise' rule is about hook
    script top-level, not lib internals.)
    """


def read_hook_input() -> dict[str, Any]:
    # Claude Code pipes the payload as UTF-8. Decode UTF-8 explicitly: text-mode
    # sys.stdin.read() uses the locale codepage (cp936 on zh-CN Windows), which
    # mangles non-ASCII payloads -> json.loads fails -> gates silently fail OPEN.
    raw = sys.stdin.buffer.read().decode("utf-8")
    if not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        eprint(f"[hook] malformed stdin JSON: {e}")
        sys.exit(1)


def check_skip(hook_name: str) -> bool:
    """Return True if user requested skip via env var. Caller should allow() after."""
    if os.environ.get("CLAUDE_SKIP_HOOKS") == "1":
        eprint(f"[{hook_name}] skipped via CLAUDE_SKIP_HOOKS=1")
        return True
    if os.environ.get("CLAUDE_SKIP_HOOK") == hook_name:
        eprint(f"[{hook_name}] skipped via CLAUDE_SKIP_HOOK={hook_name}")
        return True
    return False


def eprint(msg: str) -> None:
    print(msg, file=sys.stderr)


def block(hook_name: str, reason: str) -> NoReturn:
    eprint(f"[{hook_name}] BLOCK: {reason}")
    sys.exit(2)


def warn(hook_name: str, reason: str) -> NoReturn:
    eprint(f"[{hook_name}] WARN: {reason}")
    sys.exit(1)


def allow() -> NoReturn:
    sys.exit(0)


def _parse_config_file(p: Path) -> dict[str, Any]:
    """Parse one config file. Fail-SAFE: no tolerant comma-stripping.

    Missing != corrupt. Caller decides 'missing' via .exists(); this function
    is only called on an existing file, so a parse failure is genuine
    corruption -> raise ConfigError with precise diagnostics.
    """
    text = p.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise ConfigError(
            f"{p} is not valid JSON: {e.msg} at line {e.lineno} col {e.colno}.\n"
            f"  Suspected auto_format/ruff corruption (Fix A). After Fix A this "
            f"should never fire; if it does, it is a regression signal.\n"
            f"  Repair the file by hand (likely a trailing comma / 4-space "
            f"Python-style reformat) and re-run."
        ) from e


def load_config() -> dict[str, Any]:
    """Read hooks config (commands, path patterns).

    Priority: $CLAUDE_HOOKS_CONFIG_PATH > <project_root>/.claude/hooks_config.json > {}.
    project_root resolved by find_project_root() — see its docstring for the
    $CLAUDE_PROJECT_DIR-first cwd-decoupled rationale.

    Missing file => {} (legitimate: minimal project). Existing-but-unparseable
    => raise ConfigError (fail-safe; severity decided per-hook).
    """
    override = os.environ.get("CLAUDE_HOOKS_CONFIG_PATH")
    if override:
        p = Path(override)
        return _parse_config_file(p) if p.exists() else {}
    cand = find_project_root() / ".claude" / "hooks_config.json"
    return _parse_config_file(cand) if cand.exists() else {}


def find_project_root() -> Path:
    """Return project root. Priority: $CLAUDE_PROJECT_DIR > cwd walk-up > cwd.

    $CLAUDE_PROJECT_DIR is injected by Claude Code as the absolute project root
    and is the ONLY cwd-decoupled anchor. Without preferring it, Bash-tool
    persistent-cwd drift (cd into subdir, or worse, a sibling project) would
    resolve to the WRONG .claude/ — silently corrupting ledgers / reading the
    wrong hooks_config.json. This was the same risk-class as the 0.6.0 P0
    settings.json relative-path deadlock, surfacing in a different layer.

    Caveat (read carefully — past pitfall): $CLAUDE_PROJECT_DIR is fine for
    PATH RESOLUTION (this function). It was NOT fine as a SESSION-STATE
    storage key (the M3 round-2 design that failed) — that needed a stable
    session_id, which is a different concern. Don't conflate the two.

    Walk-up fallback only for out-of-Claude-Code invocation (manual hook
    debugging, CI). Final cwd fallback keeps the function total."""
    pd = os.environ.get("CLAUDE_PROJECT_DIR")
    if pd:
        p = Path(pd).resolve()
        if p.is_dir():
            return p
    cwd = Path.cwd().resolve()
    for d in [cwd, *cwd.parents]:
        if (d / ".claude").is_dir():
            return d
    return cwd


def find_tier(file_path: Path, project_root: Path, cfg: dict[str, Any]) -> dict | None:
    """Return matching tier dict from cfg['tiers'], or None if no match.

    0.10 multi-tier dispatch (plan P5 / KD9): match by longest path_prefix wins
    (longer prefix = more specific). Empty path_prefix matches anything (N=1
    fallback). file_path outside any tier (e.g. docs/foo.md at project root in
    a multi-tier project) returns None → caller hook should skip (not block).

    Runtime guard (plan P5): if two tiers share the same path_prefix, calls
    block() — this catches the user-yaml-tampered case where render-time
    schema validation was bypassed. Without this guard, max() would pick the
    first-listed tier non-deterministically.

    Raises ConfigError if cfg.tiers is missing or malformed (any tier missing
    path_prefix or the field is not a string).
    """
    tiers = cfg.get("tiers")
    if not isinstance(tiers, list):
        raise ConfigError("hooks_config.json missing 'tiers' list (0.10 schema)")
    # Duplicate path_prefix detection
    prefixes = []
    for t in tiers:
        if not isinstance(t, dict) or "path_prefix" not in t:
            raise ConfigError(f"tier missing path_prefix: {t!r}")
        prefixes.append(t["path_prefix"])
    if len(set(prefixes)) != len(prefixes):
        raise ConfigError(f"duplicate path_prefix across tiers: {prefixes} — refusing to dispatch")

    try:
        rel = file_path.resolve().relative_to(project_root).as_posix()
    except ValueError:
        return None  # file_path outside project_root
    matches = [t for t in tiers if rel.startswith(t["path_prefix"])]
    if not matches:
        return None
    return max(matches, key=lambda t: len(t["path_prefix"]))


def today_iso() -> str:
    """Local date as YYYY-MM-DD. M2/M3 use a STATELESS date-content rule:
    the ledger (DRIFT.md / REVIEW.md) must contain a line with today's date.
    No session_id, no cross-invocation shared-state, no $CLAUDE_PROJECT_DIR /
    cwd-derived state dir — that fragile class failed in dogfood THREE times
    (orig _session_dir cwd; round-2 $CLAUDE_PROJECT_DIR-as-env [unverified,
    false]; round-3 still broke). Ledger location uses find_project_root(),
    the SAME resolution every working hook (M1/spec_close_gate/tdd_*) already
    proves reliable in production."""
    from datetime import date

    return date.today().isoformat()


def read_tdd_phase() -> str:
    """Return 'red' or 'refactor'. Missing file or unrecognized content => 'red' (strict default)."""
    f = find_project_root() / ".tdd_phase"
    if not f.exists():
        return "red"
    val = f.read_text(encoding="utf-8").strip().lower()
    return val if val in ("red", "refactor") else "red"
