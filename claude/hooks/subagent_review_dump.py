# /// script
# requires-python = ">=3.10"
# ///
"""SubagentStop hook —— 把评审方原始最终输出落盘成仓库产物。

WHY，以及它**恢复了什么、没恢复什么**（v2 措辞，2026-10-14 评审后降级）
========================================================================
relay.py 的保证可拆成两半：
  (a) **完整性** —— 落盘的那份是评审方原文，主会话无法在中间截流改写
  (b) **排他性** —— 主会话**只能**读到落盘件；不调脚本就根本没有评审

native subagent 下结果**直接返回主会话**。本 hook **只恢复 (a)，不恢复 (b)**。
v1 的 docstring 写"恢复该保证"、"主会话无法阻止它写"、"比 relay.py 更强"
——**三句都是 over-claim，已撤**。实测可解除路径有三条：
  1. 往 `~/.claude/settings.json` 的 `env` 块加 `CLAUDE_SKIP_HOOKS=1`
     （该文件无任何 PreToolUse 守护，主会话有写权）
  2. 直接改/删本文件
  3. 删掉 `adversarial-reviewer.md` frontmatter 里的 `hooks:` 块
tamper 成本因此**低于** relay 路径（relay 下主会话必须显式 Bash 调脚本、
调用与打印路径都可见；native 下可以照常 spawn 评审方而预先禁掉落盘）。

所以本 hook 的准确定位是 **tamper-evidence，不是 tamper-proof**：
它让"评审原文未经改写的一份拷贝"默认存在且落在仓库侧，**前提是没人去动闸**。

⚠️ 残留（declare-as-found）
  - **存在性 ≠ 契约**：本 hook 依赖 frontmatter hook 支持与
    `last_assistant_message` 字段名。harness 任一变更 → 落盘静默消失，而
    agent 定义里告知评审方"你的输出会被落盘"的那句若写成无条件式就变成假话。
    已在 `adversarial-reviewer.md` 把该句改为条件句。此残留与
    `bilateral-review/SKILL.md` 「边界与残留」节声明的"存在性探针≠契约探针"同构。
  - **落盘点在被评审仓之外**：路径由 `find_project_root()` 定，本机解析到
    `C:/Users/Admin`，而被评审的 skill 真仓在 `G:/tool/DotFile/dotfile`。
    证据件不随被评审产物一起进版本库。
  - 流程侧补偿（不在本文件）：主会话呈现评审结果时**必须引用落盘文件名**，
    文件缺席即硬停 —— 这是 (b) 丢失后唯一的可见性兜底。

实现上确实优于 relay 的一点（仅此一点）：relay 捕 `claude -p` 的 stdout；
本 hook 直接拿 harness 的 `last_assistant_message`（官方文档推荐用它而非
transcript_path，因为 transcript 异步写入会滞后于当前轮）。

挂载（在 ~/.claude/agents/adversarial-reviewer.md 的 frontmatter hooks 里，
`Stop` 会被 Claude Code 转成 `SubagentStop`）。作用域仅该 agent 活跃期间。

退出码契约（重要，勿改成 2）
============================
SubagentStop 的 exit 2 = **阻止 subagent 停止、让它继续干活**。本 hook 是
旁路留痕，绝不能阻断评审方收尾。故：
  - 成功 → exit 0
  - 内部失败 → exit 1 + stderr（non-blocking error，大声但不阻断）
  - 永不 exit 2

stdlib-only：与 bootstrap hooks 同约束（`uv run --script` 的 PEP 723 环境）。
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

# cp936 的另一个方向（2026-10-14 评审实测）：A 失败时唯一的可读信号
# （"评审原文未留痕，本轮不可视为已留证"）原本是乱码，等于没有。
try:
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

HOOK_NAME = "subagent_review_dump"


def eprint(msg: str) -> None:
    print(msg, file=sys.stderr)


def die_loud(msg: str) -> None:
    """exit 1：non-blocking error。大声但不阻断 subagent 收尾。

    绝不静默 return —— 静默失败会让"评审原文已留痕"变成一句空话，而其缺席
    无人可见（结构同 bilateral-review 点名的 cp936 fail-open 类）。
    """
    eprint(f"[{HOOK_NAME}] ERROR: {msg}")
    sys.exit(1)


def check_skip() -> bool:
    """与 bootstrap hooks 同范式的逃生口；跳过必须打 stderr。"""
    if os.environ.get("CLAUDE_SKIP_HOOKS") == "1":
        eprint(f"[{HOOK_NAME}] skipped via CLAUDE_SKIP_HOOKS=1")
        return True
    if os.environ.get("CLAUDE_SKIP_HOOK") == HOOK_NAME:
        eprint(f"[{HOOK_NAME}] skipped via CLAUDE_SKIP_HOOK={HOOK_NAME}")
        return True
    return False


def find_project_root() -> Path:
    """Priority: $CLAUDE_PROJECT_DIR > cwd walk-up for `.claude/` > cwd.

    与 bootstrap `_lib.py:find_project_root()` **完全同构**（含
    $CLAUDE_PROJECT_DIR 优先分支）。这是故意的：bilateral-review
    `runtime/relay.py` 的 `_find_project_root` 自称"同 hooks 范式"却
    漏了这个分支，导致 cwd 漂移时 `--add-dir` 授错仓库、workspace 落错项目
    （该类 bug 2026-06-04 dogfood 撞过一次，只修了软链那一半）。本 hook
    不复制那个缺陷。
    """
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


def main() -> None:
    if check_skip():
        sys.exit(0)

    # 显式 UTF-8 解码：text-mode read 会用 locale codepage（zh-CN Windows 的
    # cp936），非 ASCII 载荷被损坏 → json.loads 失败 → 静默 fail-open。
    try:
        raw = sys.stdin.buffer.read().decode("utf-8")
    except UnicodeDecodeError as e:
        die_loud(f"stdin 非 UTF-8: {e}")
    if not raw.strip():
        die_loud("stdin 为空（没拿到 SubagentStop 载荷）")

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as e:
        die_loud(f"stdin JSON 非法: {e}")

    agent_type = payload.get("agent_type") or "unknown-agent"
    agent_id = payload.get("agent_id") or "noid"
    body = payload.get("last_assistant_message")

    if not isinstance(body, str) or not body.strip():
        # 空评审不当成功 —— 同 relay.py 的 "评审会话空回复（不当成功）" 分支。
        die_loud(
            f"last_assistant_message 缺失或为空（agent_type={agent_type}, "
            f"agent_id={agent_id}）。评审原文未留痕，本轮不可视为已留证。"
        )

    root = find_project_root()
    ws = root / ".claude" / ".bilateral-review" / "workspace"
    ts = datetime.now().strftime("%Y-%m-%dT%H%M%S")
    # 文件名含 agent_id：native 下无 slug 概念，agent_id 天然唯一，顺带消掉
    # relay.py 时代 "slug 跨项目同名 → 文件覆盖" 的风险。
    out = ws / f"{ts}_{agent_type}_{agent_id}.review_res.md"

    header = (
        f"<!-- RAW subagent output, written by {HOOK_NAME} (SubagentStop hook).\n"
        f"     NOT routed through the main session — this is the reviewer's own words.\n"
        f"     agent_type={agent_type}\n"
        f"     agent_id={agent_id}\n"
        f"     session_id={payload.get('session_id', 'n/a')}\n"
        f"     written={ts}\n"
        f"-->\n\n"
    )

    try:
        ws.mkdir(parents=True, exist_ok=True)
        out.write_text(header + body, encoding="utf-8")
    except OSError as e:
        die_loud(f"写 {out} 失败: {e}")

    # stdout 保持安静：SubagentStop 的 stdout/additionalContext 会回灌对话，
    # 这里不需要也不想影响评审方收尾。路径由主会话按 workspace 最新文件取。
    eprint(f"[{HOOK_NAME}] raw review dumped -> {out}")
    sys.exit(0)


if __name__ == "__main__":
    main()
