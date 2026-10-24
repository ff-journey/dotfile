# /// script
# requires-python = ">=3.10"
# ///
"""⛔ 已退役（2026-10-14）—— 不要再调用本脚本。

===========================================================================
RETIRED. 评审方已迁为 Claude Code native subagent：
  定义  ~/.claude/agents/adversarial-reviewer.md
  落盘  ~/.claude/hooks/subagent_review_dump.py  (SubagentStop hook)
  流程  ../SKILL.md 的"一轮的结构（v3 执行模型）"
===========================================================================

退役原因与**必须知道的差异**：

1. 本脚本给的保证是两半 —— (a) 完整性（落盘件是评审方原文，主会话无法中间
   截流改写）+ (b) **排他性**（主会话只能读到落盘件；不调本脚本就根本没有
   评审）。native 路径下 `SubagentStop` hook **只恢复 (a)，没恢复 (b)**。
   详见 `subagent_review_dump.py` 的 docstring 与 SKILL.md"保证的边界"。
2. 本脚本无条件读 `charter.md`（见下方 `_CHARTER`），而 **`charter.md` 已退役**
   且停在 v1。**今天若还走本脚本，拿到的是缺三条内容的旧 charter。** 这正是
   第 1 轮双边评审判定的"双 charter 分叉"内部不一致。
3. 本脚本的 `_find_project_root()`（下方）自称"同 hooks find_project_root
   范式"但**缺 `$CLAUDE_PROJECT_DIR` 分支**（对照 bootstrap `_lib.py`），
   cwd 漂移时会授错仓库读权限、workspace 落错项目。人已决**不修、直接迁**
   （2026-10-14），故该缺陷**随本脚本一同退役，未修**。

保留本文件仅作历史参考与 diff 基线。

---- 以下为 v2 原文 docstring ----

relay.py v2 — 纯传输（主会话 Bash 调度；无交互；无三门；无 WAIVE）。

设计迭代说明（2026-05-20，build-test-iterate v2）：原 v1 让人手动跑脚本 +
脚本 stdin 收三门——反射式过设计。v2 把执行模型校到正位：
  - 主会话(执行 agent)通过 Bash 调度本脚本；脚本=**纯传输**(读 stdin 上的
    prompt → 复合 charter+prompt → spawn `claude -p` 中立 cwd 隔离 → 把
    "已发 prompt" 与 "评审回复" 落 workspace 固定路径)。
  - **三门 / trust-but-verify / WAIVE 留主会话**——本脚本一概不沾。
  - argv 长度上限化解：prompt 从 stdin 进，不走 argv。
  - 失败大声(非零 + stderr;cph936 教训：不当成功不静默)。

用法: relay.py <target_slug>
  stdin = 裁过的 review prompt（执行会话按 recipe.md 生成，主会话 pipe 进）
  产物 = _workspace/<slug>_review.md       已发 = charter + 你的 prompt
         _workspace/<slug>_review_res.md   评审会话回复
  stdout = 两个产物路径（主会话据此读结果文件；不重打内容）

R0 实测留痕（不要盲再试）：
  ✅ `claude -p "<prompt>"` 纯调用、中立 cwd → 通（2026-05-19 smoke）
  ✗ `--bare` 与 OAuth/keychain 不兼容（严格只认 ANTHROPIC_API_KEY）→ 弃
  ⚠ `composed` 当前仍经 argv 传给 `claude -p`；Windows CreateProcess
    argv ~32KB 上限——逼近时下一迭代点=改 `claude -p` 也走 stdin
    投喂（其 stdin 契约**未实测**，故现不预先 fiat，R0 纪律）。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SKILL_DIR = _HERE.parent  # .claude/skills/bilateral-review
_CHARTER = _SKILL_DIR / "charter.md"
_CONVERGENCE_SIGNAL = _SKILL_DIR / "templates" / "convergence-signal.md"

_DEFAULT_TIMEOUT = 600  # 旧硬编码；保持向后兼容默认值


def _find_project_root() -> Path:
    """Walk up cwd for dir containing `.claude/`（同 hooks find_project_root
    范式）。供 spawn 的 `--add-dir` 用——这是 v2.3 修补的"指针授权桥":
    清洁上下文 spawn 仍要让评审方能读仓库源做 trust-but-verify。"""
    cwd = Path.cwd().resolve()
    for d in (cwd, *cwd.parents):
        if (d / ".claude").is_dir():
            return d
    return cwd


def _workspace_dir() -> Path:
    """C 层（per-project mutable state）：workspace 落项目根 `.claude/`，
    NOT 系统级 skill 源树。

    历史 bug（2026-06-04 dogfood 发现）：旧实现 `_WORKSPACE = _HERE / "_workspace"`
    经 `__file__.resolve()` 穿透软链 → workspace 落 dotfile 实路径
    `/g/tool/DotFile/.../bilateral-review/runtime/_workspace/`。同一系统下所有
    项目的 review session 都堆在那里，slug 跨项目同名 → 文件覆盖；且 dotfile
    `.gitignore` 没排除 → 评审正文可能被 git add 卷进系统级 skill 仓。

    现修：用同 hooks 范式的 `_find_project_root()` 锚到项目根（C 层），与
    bootstrap 0.9.3 "三层解耦"（A skill 资源 / B 渲染落点 / C 运行时状态）
    一致——A 层永远 read-only，会话产物归 C 层项目本地。
    """
    root = _find_project_root()
    return root / ".claude" / ".bilateral-review" / "workspace"


def _die(msg: str, code: int = 1) -> None:
    print(f"[relay] FATAL: {msg}", file=sys.stderr)
    sys.exit(code)


def _validate_slug(slug: str) -> None:
    if not slug or not all(c.isalnum() or c in "_-" for c in slug):
        _die(f"slug 含非法字符（仅允许 [A-Za-z0-9_-]）: {slug!r}")


def _resolve_timeout(cli_value: int | None) -> int:
    """优先级: --timeout CLI > BILATERAL_REVIEW_TIMEOUT env > _DEFAULT_TIMEOUT.
    全部走整秒；非法值 _die（不静默退默认值——cph936 教训同根：fail 大声）。"""
    if cli_value is not None:
        if cli_value <= 0:
            _die(f"--timeout 必须 > 0（got {cli_value}）")
        return cli_value
    env_raw = os.environ.get("BILATERAL_REVIEW_TIMEOUT")
    if env_raw is None or env_raw == "":
        return _DEFAULT_TIMEOUT
    try:
        v = int(env_raw)
    except ValueError:
        _die(f"BILATERAL_REVIEW_TIMEOUT={env_raw!r} 不是整数")
    if v <= 0:
        _die(f"BILATERAL_REVIEW_TIMEOUT={v} 必须 > 0")
    return v


def main() -> None:
    # iterate v2.4（2026-06-11，xfoot-upstream-skill-debts memo E+F）：
    #   E: 600s 硬编码超时改可配置（重 prompt + 多文件核读会超）。CLI flag
    #      `--timeout <sec>` 优先，env `BILATERAL_REVIEW_TIMEOUT` 兜底，默认仍
    #      600 不破坏既有调用方。
    #   F: charter.md 引 `templates/convergence-signal.md` 但 spawn 只 --add-dir
    #      项目根，评审会话访问不到 skill 目录 → 信号格式只能凭脑补。修：relay
    #      读取 convergence-signal.md 与 charter 一并 inline 进 composed，加显式
    #      标题段。后续若 charter 再引其它 skill 内文件须按同模式 inline。
    ap = argparse.ArgumentParser(
        prog="relay.py",
        description="bilateral-review 纯传输：stdin=review prompt → spawn `claude -p` → 落 workspace",
    )
    ap.add_argument("slug", help="评审目标 slug（仅 [A-Za-z0-9_-]）")
    ap.add_argument(
        "--timeout",
        type=int,
        default=None,
        help=f"评审会话超时秒（>0）。CLI > env BILATERAL_REVIEW_TIMEOUT > 默认 {_DEFAULT_TIMEOUT}",
    )
    args = ap.parse_args()
    slug = args.slug.strip()
    _validate_slug(slug)
    timeout = _resolve_timeout(args.timeout)

    if not _CHARTER.is_file():
        _die(f"charter 缺失：{_CHARTER}（P01 skill 包不完整）")

    # stdin 显式 UTF-8（cph936 教训贯穿，主会话/脚本两端都强制 UTF-8 避静默
    # fail-open）
    try:
        raw = sys.stdin.buffer.read().decode("utf-8")
    except UnicodeDecodeError as e:
        _die(f"stdin 非 UTF-8: {e}")
    if not raw.strip():
        _die("stdin 为空（没拿到 review prompt）")

    charter = _CHARTER.read_text(encoding="utf-8")
    # F 修：内联 convergence-signal.md（skill 目录文件评审会话访问不到，
    # 缺则 _die——不静默把信号格式留空让评审方脑补）
    if not _CONVERGENCE_SIGNAL.is_file():
        _die(f"convergence-signal 缺失：{_CONVERGENCE_SIGNAL}（P01 skill 包不完整）")
    signal_tmpl = _CONVERGENCE_SIGNAL.read_text(encoding="utf-8")
    composed = (
        f"{charter}\n\n"
        f"---\n\n"
        f"# 收敛信号模板（inline；原 `templates/convergence-signal.md`，"
        f"skill 目录评审会话访问不到，由 relay 注入）\n\n"
        f"{signal_tmpl}\n\n"
        f"---\n\n"
        f"{raw}"
    )

    workspace = _workspace_dir()
    workspace.mkdir(parents=True, exist_ok=True)
    prompt_path = workspace / f"{slug}_review.md"
    res_path = workspace / f"{slug}_review_res.md"
    prompt_path.write_text(composed, encoding="utf-8")

    # ★ spawn 适配单点（R0 边界；详见模块 docstring）
    # iterate v2.1（2026-05-24，首端到端实测抓出）：Windows 上 npm 装的
    # `claude` 是 .CMD shim；bash 的 PATH 解析能找无扩展的 bash-script shim、
    # 但 Python `subprocess.run([...])` 不带 shell=True 不自动补 .CMD →
    # FileNotFoundError。修：用 `shutil.which` 让 Python 自己解析到平台正确
    # 可执行（Win 返 `claude.CMD`，*nix 返无扩展路径）——跨平台无 shell=True。
    claude_exe = shutil.which("claude")
    if not claude_exe:
        _die("`claude` 不在 PATH（shutil.which 解析失败）——spawn 不可用")
    # iterate v2.3（2026-05-24，首端到端 review 抓出：spawn 中立 cwd 让评审方
    # 拿不到仓库内核验指针 → trust-but-verify 物理不成立）。修：加 `--add-dir
    # <项目根>` 显式只读授权——cwd 仍中立（防项目 CLAUDE.md 自发现污染上下文）,
    # 但 file-system tool 访问通过 --add-dir 显式 grant 仓库根。这是清洁上下文
    # spawn 与 trust-but-verify 自核之间的"指针授权桥"。
    # iterate v2.2：composed 走 stdin (避 .CMD argv 重解析 + 无长度上限)。
    project_root = _find_project_root()
    try:
        with tempfile.TemporaryDirectory() as neutral:
            r = subprocess.run(
                [claude_exe, "-p", "--add-dir", str(project_root)],
                input=composed,  # 经 stdin 投喂,避 .CMD argv 重解析 + 无长度上限
                capture_output=True,
                text=True,
                encoding="utf-8",
                cwd=neutral,  # 中立 cwd：避项目 CLAUDE.md 自发现污染隔离
                timeout=timeout,
            )
    except FileNotFoundError:
        _die(f"spawn 失败:{claude_exe} 解析后仍不可执行（罕见;改本函数）")
    except subprocess.TimeoutExpired:
        _die(f"评审会话 {timeout}s 超时（不静默吞——cph936 教训）")

    if r.returncode != 0:
        _die(
            f"`claude -p` 退出 {r.returncode}（不静默 fail-open）；"
            f"stderr 尾:\n{(r.stderr or '').strip()[-1500:]}"
        )
    reply = (r.stdout or "").strip()
    if not reply:
        _die("评审会话空回复（不当成功——cph936 教训）")

    res_path.write_text(reply, encoding="utf-8")
    print(f"OK\nprompt: {prompt_path}\nresult: {res_path}")


if __name__ == "__main__":
    main()
