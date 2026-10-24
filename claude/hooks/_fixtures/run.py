"""跑 ~/.claude/hooks/ 下两个 user-level hook 的全部 fixture，报 PASS/FAIL。

为什么存在（2026-10-16 第 2 轮双边评审的承重发现 C4）
=====================================================
`reviewer_bash_readonly.py` 与 `subagent_review_dump.py` 这两个 hook 做过
"38/38 自测"，但那些用例只存在于一次性的 Bash 调用里，**仓库里没有任何留痕**：
不可复验、不可回归、改了闸没人能重跑。而同仓对 hook 的既有纪律是
`bootstrap/templates/.claude/hooks/_fixtures/README.md` 的 "Every hook must
ship at least three fixtures"，以及 `bootstrap/SKILL.md:48`"任何 MUST 行为
必须落到 hook"。两个新 hook 一个 fixture 都没有。

评审方据此指出："提案方声称的自测在仓里无留痕、不可复验、不可回归；而我在
一次会话里读码就找到三处它显然没覆盖的洞。"——C1 还实测绕过成功。本目录是
该发现的闭合：**把每一条已知洞与已知误伤都变成一条可回归的用例。**

用法
====
  python _fixtures/run.py            # 全跑
  python _fixtures/run.py <pattern>  # 名字含 pattern 的

fixture schema（与 bootstrap 的刻意保持同形，便于迁移心智）
===========================================================
  {
    "stdin":    { ... },          # 喂给 hook 的 JSON
    "env":      { "VAR": "v" },   # 叠加在继承环境上
    "files":    { "rel/p": "内容" },   # 可选，在沙箱项目根下创建
    "expected": {
      "exit_code": 0|1|2,              # 必填
      "stderr_contains": "子串",        # 可选
      "dumped": true|false             # 可选，仅 subagent_review_dump 用：
                                       # 断言沙箱 workspace 下有/无落盘件
      "dumped_contains": "子串"        # 可选，断言落盘件内容
    }
  }

沙箱：每条 fixture 一个临时目录作项目根，内含 `.claude/`，并把
`CLAUDE_PROJECT_DIR` 钉到它（与 bootstrap runner 同范式，防环境里的
ambient 值漏进来）。stdin 里的 `tool_input.file_path` 若是相对路径会被改写成
沙箱内绝对路径。

stdlib-only。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

FIXTURES_DIR = Path(__file__).resolve().parent
HOOKS_DIR = FIXTURES_DIR.parent


def run_fixture(fix_path: Path) -> tuple[bool, str]:
    fix = json.loads(fix_path.read_text(encoding="utf-8"))
    hook_name = fix_path.stem.split("__")[0]
    hook = HOOKS_DIR / f"{hook_name}.py"
    if not hook.exists():
        return False, f"hook script missing: {hook}"

    with tempfile.TemporaryDirectory() as raw:
        td = Path(raw)
        (td / ".claude").mkdir()
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(td)}
        # 清掉继承来的逃生口，否则本机 shell 里设过就会让全部 block 用例假过
        env.pop("CLAUDE_SKIP_HOOKS", None)
        env.pop("CLAUDE_SKIP_HOOK", None)
        env.update(fix.get("env", {}))

        for rel, content in fix.get("files", {}).items():
            p = td / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")

        # `stdin` 是 dict，经 json.dumps（永远合法 JSON）；`stdin_raw` 是字符串，
        # 逐字投喂 —— 这是**唯一**能表达"畸形 stdin"的方式（同 bootstrap runner
        # 的 config / config_raw 之分）。二者互斥。
        if "stdin_raw" in fix:
            stdin_text = fix["stdin_raw"]
        else:
            payload = fix["stdin"]
            ti = payload.get("tool_input", {})
            fp = ti.get("file_path")
            if fp and not Path(fp).is_absolute():
                ti["file_path"] = str((td / fp).resolve())
            stdin_text = json.dumps(payload)

        try:
            r = subprocess.run(
                [sys.executable, str(hook)],
                input=stdin_text,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                cwd=td,
                timeout=60,
            )
        except subprocess.TimeoutExpired:
            return False, "hook timed out (60s)"

        exp = fix["expected"]
        if r.returncode != exp["exit_code"]:
            return False, (
                f"exit {r.returncode} != expected {exp['exit_code']}\n"
                f"stderr: {(r.stderr or '').strip()[:400]}"
            )
        if "stderr_contains" in exp and exp["stderr_contains"] not in (r.stderr or ""):
            return False, (
                f"stderr missing {exp['stderr_contains']!r}\n"
                f"actual: {(r.stderr or '').strip()[:400]}"
            )

        # 落盘断言（subagent_review_dump 专用）
        ws = td / ".claude" / ".bilateral-review" / "workspace"
        dumped = sorted(ws.glob("*.review_res.md")) if ws.is_dir() else []
        if "dumped" in exp:
            if exp["dumped"] and not dumped:
                return False, "expected a dumped file, found none"
            if not exp["dumped"] and dumped:
                return False, f"expected NO dumped file, found {[p.name for p in dumped]}"
        if "dumped_contains" in exp:
            if not dumped:
                return False, "dumped_contains given but nothing was dumped"
            body = dumped[0].read_text(encoding="utf-8")
            if exp["dumped_contains"] not in body:
                return False, f"dumped file missing {exp['dumped_contains']!r}"

    return True, ""


def main() -> None:
    pattern = sys.argv[1] if len(sys.argv) > 1 else ""
    fixtures = sorted(p for p in FIXTURES_DIR.glob("*.json") if pattern in p.name)
    if not fixtures:
        print(f"no fixtures match {pattern!r}")
        sys.exit(2)

    passed = failed = 0
    for fx in fixtures:
        ok, msg = run_fixture(fx)
        if ok:
            print(f"PASS  {fx.name}")
            passed += 1
        else:
            print(f"FAIL  {fx.name}")
            for line in msg.splitlines():
                print(f"      {line}")
            failed += 1

    print()
    print(f"{passed}/{passed + failed} PASS  ({failed} FAIL)")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
