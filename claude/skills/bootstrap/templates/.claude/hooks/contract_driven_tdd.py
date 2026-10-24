# /// script
# requires-python = ">=3.10"
# ///
"""PreToolUse on Edit|Write|MultiEdit (contracts/**): contract-driven TDD.

When a file under `contracts/**` is edited, this hook checks: do all tiers
declaring `contract_binding_patterns` matching that contract have at least
one file in their binding glob already changed vs git HEAD?

Honest scope (spec.md:48-51, plan KD2):
  - We verify the binding-path files were *touched* (vs HEAD), not that the
    touch is a meaningful response to the contract change. Semantic alignment
    is human-review concern (C2 boundary).

Period:
  - `git diff --name-only HEAD` — single subprocess call returns uncommitted
    working tree + staged changes vs HEAD as POSIX-style paths.
  - Stateless: no shared session ledger (plan P1 reasoning, vs the M3 0.9.2
    failed state-machine class).

Fail-SAFE edge cases (plan P1):
  - git not available / not a repo / no HEAD → warn + allow (new repo, test).
  - contracts/ dir absent → no-op allow (OQ5 / spec.md:173-174).
  - tier's contract_binding_patterns empty → that tier opts out.
  - file being edited not in contracts/ → not our concern, allow.
"""

from __future__ import annotations

import fnmatch
import subprocess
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

HOOK_NAME = "contract_driven_tdd"
GIT_TIMEOUT = 10


def _git_changed(project_root: Path) -> list[str] | None:
    """`git diff --name-only HEAD` → list of changed POSIX paths, or None on
    any failure (warn + allow path)."""
    try:
        r = subprocess.run(
            ["git", "diff", "--name-only", "HEAD"],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None  # not a git repo, no HEAD, etc.
    return [line.strip() for line in r.stdout.splitlines() if line.strip()]


def _git_ls_files(project_root: Path) -> list[str] | None:
    """`git ls-files` → list of tracked POSIX paths, or None on git failure.
    Used to detect a 'staging gap': binding glob declared but the tier has not
    been built yet (zero tracked files match) → tier is structurally not
    consuming, skip rather than deadlock. See 0.11.2 patch."""
    try:
        r = subprocess.run(
            ["git", "ls-files"],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    return [line.strip() for line in r.stdout.splitlines() if line.strip()]


def _parse_binding(s: str) -> tuple[str, str] | None:
    """Parse `contract_binding_patterns` entry "<contract_path>:<binding_glob>".
    Returns (contract_path, binding_glob) or None on bad form."""
    if ":" not in s:
        return None
    contract, binding = s.split(":", 1)
    return contract.strip(), binding.strip()


def main() -> None:
    if check_skip(HOOK_NAME):
        allow()
    data = read_hook_input()
    if data.get("tool_name") not in ("Edit", "Write", "MultiEdit"):
        allow()
    fp = data.get("tool_input", {}).get("file_path", "")
    if not fp:
        allow()

    project_root = find_project_root()
    try:
        rel = Path(fp).resolve().relative_to(project_root).as_posix()
    except ValueError:
        allow()  # outside project

    # Only triggered by edits inside contracts/
    if not rel.startswith("contracts/"):
        allow()

    # OQ5 降级: contracts/ dir absent → no-op (但若此调用 fp 在 contracts/
    # 下，那 contracts/ 至少作为 path 在被创建/编辑，dir absent 不太可能；
    # 这里冗余防御)
    if not (project_root / "contracts").exists():
        allow()

    try:
        cfg = load_config()
    except ConfigError as e:
        block(HOOK_NAME, f"cannot enforce contract-driven TDD with invalid config:\n{e}")

    tiers = cfg.get("tiers")
    if not isinstance(tiers, list) or not tiers:
        allow()  # malformed config, but main TDD hook already blocks for it

    # Find tiers consuming this contract
    consuming: list[tuple[str, str]] = []  # (tier_name, binding_glob)
    for tier in tiers:
        for entry in tier.get("contract_binding_patterns", []) or []:
            parsed = _parse_binding(entry)
            if parsed is None:
                continue
            contract_path, binding_glob = parsed
            # Glob match on contract path (POSIX form), NOT exact equality.
            # 0.10.2 fix (xfoot bundle bilateral-review round 1 finding 6.1,
            # dogfood→AC8a feedback loop): real-world contract_binding_patterns
            # use glob LHS like "contracts/*.yaml:frontend/src/api/**" so a
            # touched file `contracts/api.yaml` would never `==` "contracts/*.yaml"
            # → consuming list silently empty → hook devolves into permanent
            # no-op (死闸: silent failure of the entire contract-driven TDD
            # mechanism, contract changes never required downstream binding
            # changes). fnmatch自匹配 includes exact strings as a special case,
            # so callers writing literal paths (the original spec example)
            # remain unaffected.
            if fnmatch.fnmatch(rel, contract_path):
                consuming.append((tier.get("name", "?"), binding_glob))

    if not consuming:
        # No tier declares this contract → empty binding 表 no-op (spec AC4
        # case 3 + plan OQ5 merger)
        allow()

    # 0.11.2 staging-gap fix (xfoot dogfood r2 after 0.11.1 self-correction):
    # 0.11.2 前的 hook 要求每一条 declared+matching binding 都被改动满足；这把
    # 增量建仓暴露为"deadlock"——用户在 init 时为还没建的 tier 声明了 binding
    # （Q5 答 yes 后的 schema 自然倾向），改契约时该 tier 永远凑不出 binding
    # 路径变更 → 永远 block。0.11.1 fixtures 只覆盖了 silent no-op 半边
    # （fixtures=0 → Step 4a 验收盲区，CHANGELOG 当时标"已闭合"是 over-claim）。
    # 修：用 `git ls-files` 过滤 consuming——binding glob 在 HEAD 命中 0 个
    # 跟踪文件即视该 tier 未建（"staging skip"），让位给 (b) SKILL.md guidance。
    # 不是削弱 gate：0 命中状态下结构上不可能存在 binding-relevant 改动，原
    # block 路径本就 vacuously 无信息量，改 skip 是 strict improvement。
    # git 不可用时直接 fall through 到 _git_changed 的 fail-SAFE warn（不双重报错）。
    tracked = _git_ls_files(project_root)
    if tracked is not None:
        staging_skip: list[str] = []
        active: list[tuple[str, str]] = []
        for tier_name, binding_glob in consuming:
            if any(fnmatch.fnmatch(f, binding_glob) for f in tracked):
                active.append((tier_name, binding_glob))
            else:
                staging_skip.append(f"  tier '{tier_name}' binding '{binding_glob}'")
        if staging_skip:
            print(
                f"[{HOOK_NAME}] staging-skip: tier(s) appear unbuilt "
                f"(binding glob matches 0 tracked files):\n" + "\n".join(staging_skip),
                file=sys.stderr,
            )
        consuming = active
        if not consuming:
            allow()

    changed = _git_changed(project_root)
    if changed is None:
        warn(HOOK_NAME, "git unavailable / no HEAD — contract-driven TDD skipped (fail-SAFE)")

    unsatisfied: list[str] = []
    for tier_name, binding_glob in consuming:
        # binding_glob is a glob pattern (e.g. "frontend/src/api/**"); check
        # if any changed file matches it.
        hits = [c for c in changed if fnmatch.fnmatch(c, binding_glob)]
        if not hits:
            unsatisfied.append(f"  tier '{tier_name}' binding '{binding_glob}': no changed files")

    if unsatisfied:
        block(
            HOOK_NAME,
            f"contract {rel} touched, but downstream tiers have no binding-path changes:\n"
            + "\n".join(unsatisfied)
            + "\n  Contract-driven TDD: change the contract AND at least one file under each\n"
            + "  declared binding glob in the same uncommitted/staged batch.\n"
            + f"  Override: set CLAUDE_SKIP_HOOK={HOOK_NAME} if you really know what you're doing.",
        )
    allow()


if __name__ == "__main__":
    main()
