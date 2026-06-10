# /// script
# requires-python = ">=3.10"
# ///
"""relay.py v2 — 纯传输（主会话 Bash 调度；无交互；无三门；无 WAIVE）。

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

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SKILL_DIR = _HERE.parent  # .claude/skills/bilateral-review
_CHARTER = _SKILL_DIR / "charter.md"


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


def main() -> None:
    if len(sys.argv) != 2:
        _die("用法: relay.py <target_slug>;review prompt 经 stdin 输入")
    slug = sys.argv[1].strip()
    _validate_slug(slug)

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
    composed = f"{charter}\n\n---\n\n{raw}"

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
                timeout=600,
            )
    except FileNotFoundError:
        _die(f"spawn 失败:{claude_exe} 解析后仍不可执行（罕见;改本函数）")
    except subprocess.TimeoutExpired:
        _die("评审会话 600s 超时（不静默吞——cph936 教训）")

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
