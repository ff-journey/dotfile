# /// script
# requires-python = ">=3.10"
# ///
"""⛔ 已退役（2026-10-14）—— 不要再调用本脚本。

===========================================================================
RETIRED，随 `relay.py` 一同退役。它清理的是 relay 时代的
`<slug>_review.md` / `<slug>_review_res.md` 命名，而 native 路径下落盘件由
`subagent_review_dump.py` 以 `<ts>_<agent_type>_<agent_id>.review_res.md`
命名 —— **本脚本的后缀白名单对不上新命名，跑了什么也删不掉**（构造性安全
检查会拒绝）。
流程见 ../SKILL.md 的"一轮的结构（v3 执行模型）"第 9 步：落盘件默认保留，
要清由人显式删。
===========================================================================

---- 以下为原文 docstring ----

cleanup.py — 删指定 target slug 的 workspace 中间产物（prompt + result）。

显式调（不自动）：本轮 fold 完、主会话确认后再调。中间产物=真审计证据，
不可见即丢；显式清更尊重(用户范式)。

安全:slug 仅 [A-Za-z0-9_-]、路径只触本 workspace、后缀仅
`_review.md` / `_review_res.md`——构造性禁路径注入/越界删。

用法: cleanup.py <target_slug>
"""

from __future__ import annotations

import sys
from pathlib import Path


def _workspace_dir() -> Path:
    """C 层项目本地（同 relay.py:_workspace_dir，对称）。历史 bug：
    `Path(__file__).resolve().parent / "_workspace"` 经软链穿透落系统级
    skill 源树，跨项目无隔离。现锚到项目根 `.claude/.bilateral-review/workspace`。
    """
    cwd = Path.cwd().resolve()
    for d in (cwd, *cwd.parents):
        if (d / ".claude").is_dir():
            return d / ".claude" / ".bilateral-review" / "workspace"
    return cwd / ".claude" / ".bilateral-review" / "workspace"


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        sys.exit("用法: cleanup.py <target_slug>")
    slug = sys.argv[1].strip()
    if not all(c.isalnum() or c in "_-" for c in slug):
        sys.exit(f"slug 含非法字符（仅 [A-Za-z0-9_-]）: {slug!r}")

    workspace = _workspace_dir()
    removed: list[str] = []
    for suffix in ("_review.md", "_review_res.md"):
        p = workspace / f"{slug}{suffix}"
        if p.is_file():
            p.unlink()
            removed.append(str(p))
    if removed:
        print("removed:")
        for r in removed:
            print(f"  {r}")
    else:
        print(f"nothing to remove for slug={slug!r}")


if __name__ == "__main__":
    main()
