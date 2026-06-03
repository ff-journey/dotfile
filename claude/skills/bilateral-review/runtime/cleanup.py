# /// script
# requires-python = ">=3.10"
# ///
"""cleanup.py — 删指定 target slug 的 workspace 中间产物（prompt + result）。

显式调（不自动）：本轮 fold 完、主会话确认后再调。中间产物=真审计证据，
不可见即丢；显式清更尊重(用户范式)。

安全:slug 仅 [A-Za-z0-9_-]、路径只触本 workspace、后缀仅
`_review.md` / `_review_res.md`——构造性禁路径注入/越界删。

用法: cleanup.py <target_slug>
"""

from __future__ import annotations

import sys
from pathlib import Path

_WORKSPACE = Path(__file__).resolve().parent / "_workspace"


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        sys.exit("用法: cleanup.py <target_slug>")
    slug = sys.argv[1].strip()
    if not all(c.isalnum() or c in "_-" for c in slug):
        sys.exit(f"slug 含非法字符（仅 [A-Za-z0-9_-]）: {slug!r}")

    removed: list[str] = []
    for suffix in ("_review.md", "_review_res.md"):
        p = _WORKSPACE / f"{slug}{suffix}"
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
