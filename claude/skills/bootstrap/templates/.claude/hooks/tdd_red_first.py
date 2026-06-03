# /// script
# requires-python = ">=3.10"
# ///
"""PreToolUse Edit|Write|MultiEdit on src/** (Hook 5b).

Pure path-driven TDD gate. Decoupled from specs/ (avoids silent skip in
bootstrap-early phase when no spec exists yet).

Flow:
  1. Locate paired test file via src_pattern / test_pattern from hooks_config.json
     (both fields are LISTS of candidates; first match / first existing wins).
  2. Test file must exist (else BLOCK).
  3. Read .tdd_phase (default 'red').
  4. Run pytest on just the paired test, with mtime cache to avoid reruns when
     neither src nor test changed since last result.
  5. phase=red:      all pass => BLOCK; any fail => ALLOW.
     phase=refactor: all pass => ALLOW; any fail => BLOCK.
  6. pytest exit 5 (no tests collected) is treated as BLOCK ("test file empty").

Test files themselves are exempt (writing tests is always allowed).
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import fnmatch
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _lib import (  # noqa: E402
    ConfigError,
    allow,
    block,
    check_skip,
    find_project_root,
    find_tier,
    load_config,
    read_hook_input,
    read_tdd_phase,
    warn,
)

HOOK_NAME = "tdd_red_first"
TIMEOUT_SEC = 30
CACHE_REL = Path(".claude") / ".hook_cache" / "tdd_red_first.json"
PYTEST_EXTRA = ["-x", "--no-header", "-q", "-p", "no:cacheprovider"]


def normalize(p: str) -> str:
    return p.replace("\\", "/")


def as_list(v) -> list[str]:
    if v is None:
        return []
    return list(v) if isinstance(v, list) else [v]


def pattern_to_regex(pattern: str) -> re.Pattern[str]:
    parts = pattern.split("{module}")
    if len(parts) != 2:
        raise ValueError(f"pattern must contain exactly one {{module}}: {pattern!r}")
    return re.compile("^" + re.escape(parts[0]) + r"(?P<module>.+)" + re.escape(parts[1]) + "$")


def fill_pattern(pattern: str, module: str) -> str:
    return pattern.replace("{module}", module)


def match_any(rel_str: str, patterns: list[str]) -> tuple[str | None, str | None]:
    """Try patterns in order. Return (module, matched_pattern) on first hit."""
    for pat in patterns:
        m = pattern_to_regex(pat).match(rel_str)
        if m:
            return m.group("module"), pat
    return None, None


def first_existing_test(project_root: Path, test_patterns: list[str], module: str) -> Path | None:
    for tp in test_patterns:
        cand = project_root / fill_pattern(tp, module)
        if cand.exists():
            return cand
    return None


def load_cache(project_root: Path) -> dict:
    f = project_root / CACHE_REL
    if not f.exists():
        return {}
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_cache(project_root: Path, cache: dict) -> None:
    f = project_root / CACHE_REL
    f.parent.mkdir(parents=True, exist_ok=True)
    try:
        f.write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        pass


def cache_key(test_path: Path, src_path: Path) -> str:
    return f"{test_path}::{src_path}"


def cached_result(cache: dict, key: str, test_mtime: float, src_mtime: float | None) -> int | None:
    entry = cache.get(key)
    if not entry:
        return None
    if entry.get("test_mtime") != test_mtime:
        return None
    if entry.get("src_mtime") != src_mtime:
        return None
    if time.time() - entry.get("written_at", 0) > 3600:
        return None
    return entry.get("returncode")


def main() -> None:
    if check_skip(HOOK_NAME):
        allow()
    data = read_hook_input()
    if data.get("tool_name") not in ("Edit", "Write", "MultiEdit"):
        allow()
    raw_path = data.get("tool_input", {}).get("file_path", "")
    if not raw_path:
        allow()

    project_root = find_project_root()
    abs_path = Path(raw_path).resolve()
    try:
        rel = abs_path.relative_to(project_root)
    except ValueError:
        allow()
    rel_str = normalize(str(rel))

    try:
        cfg = load_config()
    except ConfigError as e:
        # PreToolUse gate: fail-SAFE. Corrupt config must BLOCK, never
        # silently fail-open (that is exactly the failure this whole batch fixes).
        block(HOOK_NAME, f"cannot enforce TDD with invalid config:\n{e}")

    # 0.10 tier dispatch (plan P5/KD13). hook 端不 fallback: missing field
    # in tier → ConfigError → block. find_tier itself raises ConfigError on
    # malformed cfg.tiers.
    try:
        tier = find_tier(abs_path, project_root, cfg)
    except ConfigError as e:
        block(HOOK_NAME, f"tier dispatch failed:\n{e}")
    if tier is None:
        allow()  # file outside any tier — not our concern

    src_patterns = as_list(tier.get("src_pattern"))
    test_patterns = as_list(tier.get("test_pattern"))
    if not src_patterns or not test_patterns:
        warn(HOOK_NAME, f"tier {tier.get('name', '?')}: src/test_pattern empty — skipping")

    # Patterns are tier-relative. Compute rel to tier root.
    prefix = tier.get("path_prefix", "")
    tier_root = project_root / prefix if prefix else project_root
    try:
        tier_rel = abs_path.relative_to(tier_root)
    except ValueError:
        allow()  # somehow outside this tier's tree (shouldn't happen post-find_tier)
    tier_rel_str = normalize(str(tier_rel))

    # Exempt test files themselves (test_pattern is tier-relative).
    for tp in test_patterns:
        if pattern_to_regex(tp).match(tier_rel_str):
            allow()

    module, _ = match_any(tier_rel_str, src_patterns)
    if module is None:
        allow()  # not under src — not our concern

    # Behavior-free modules exempt by fnmatch glob on module.
    for pat in tier.get("tdd_exempt_patterns", []):
        if fnmatch.fnmatch(module, pat):
            allow()

    test_path = first_existing_test(tier_root, test_patterns, module)
    if test_path is None:
        expected = [fill_pattern(tp, module) for tp in test_patterns]
        block(
            HOOK_NAME,
            f"no paired test for {rel_str} (tier {tier.get('name', '?')})\n"
            f"  expected one of (relative to tier {prefix!r}): {expected}\n"
            f"  TDD red-first: write the failing test before touching src/.",
        )

    test_cmd = tier.get("test_cmd")
    if not test_cmd:
        warn(
            HOOK_NAME,
            f"tier {tier.get('name', '?')}: test_cmd not set — cannot verify red-first state",
        )
    test_cwd_rel = tier.get("test_cwd", prefix)
    test_cwd = project_root / test_cwd_rel if test_cwd_rel else project_root

    src_mtime = abs_path.stat().st_mtime if abs_path.exists() else None
    test_mtime = test_path.stat().st_mtime
    cache = load_cache(project_root)
    key = cache_key(test_path, abs_path)

    rc = cached_result(cache, key, test_mtime, src_mtime)
    if rc is None:
        try:
            result = subprocess.run(
                shlex.split(test_cmd) + PYTEST_EXTRA + [str(test_path)],
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SEC,
                cwd=test_cwd,  # 0.10: tier.test_cwd (default = path_prefix)
            )
        except subprocess.TimeoutExpired:
            warn(HOOK_NAME, f"test command timed out after {TIMEOUT_SEC}s on {test_path}")
        except FileNotFoundError:
            warn(HOOK_NAME, f"test command not found: {test_cmd.split()[0]}")
        rc = result.returncode
        cache[key] = {
            "test_mtime": test_mtime,
            "src_mtime": src_mtime,
            "returncode": rc,
            "written_at": time.time(),
        }
        save_cache(project_root, cache)
        out_tail = (result.stdout + result.stderr).strip().splitlines()[-15:]
    else:
        out_tail = [
            "(cached result; rerun by touching the test file or clearing .claude/.hook_cache/)"
        ]

    if rc == 5:
        block(
            HOOK_NAME,
            f"{test_path.name}: pytest collected no tests (exit 5).\n"
            f"  TDD red-first: add at least one test case before touching src/.",
        )

    all_passing = rc == 0
    phase = read_tdd_phase()

    if phase == "red":
        if all_passing:
            block(
                HOOK_NAME,
                f"phase=red but {test_path.name} is fully green.\n"
                f"  Add a failing test case first, or switch to refactor phase:\n"
                f"    echo refactor > .tdd_phase",
            )
        allow()
    else:  # refactor
        if not all_passing:
            block(
                HOOK_NAME,
                f"phase=refactor but {test_path.name} has failures.\n"
                f"  refactor must keep green. tail:\n    " + "\n    ".join(out_tail),
            )
        allow()


if __name__ == "__main__":
    main()
