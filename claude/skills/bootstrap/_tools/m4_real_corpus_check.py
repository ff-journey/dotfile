"""M4 真实语料闸 —— 对**真实 markdown 语料**下断言，不是对合成 fixture。

为什么存在（2026-10-14 第 1 轮双边评审的承重发现 #5）
=====================================================
`doc_ref_integrity` v1 在 8/8 自造 fixture 上全绿，一打真实文档报 40 条、
其中 39 条误伤。v2.1 的 13 个 fixture 修了那些，但**仍然全是 `files: {...}`
合成文本**——同一个方法论盲区，只是"猜得更好"。

而本仓早就有这套手法的三个前例，本该照抄：
  - `SKILL.md:148-156` Step 4d —— fixture 的 config 经 json.dumps 洗过，永远
    表达不了非法 config；故对**真实落地**的 hooks_config.json 直接下断言
  - `render_fixtures/run.py` item 8 —— 渲染**真** _template/tasks.md 再断言闸 block
  - 同上 item 9 —— 对真实渲染产物做三方计数 parity

本脚本是 M4 的对应物。

它断言两件事
============
1. **发现集 == golden**（`m4_golden.txt`）。任何新增/消失的发现都要显式更新
   golden，于是"改了排除规则顺手豁免掉一个真缺陷"会在 diff 里暴露。
2. **发现集对 `$CLAUDE_PROJECT_DIR` 不敏感**。这是直接针对 v2.1 那个
   root-敏感 bug 的回归：当时 root 落到 `C:/Users/Admin` 就导致裸名档被
   _SCAN_CAP 掏空、motivating case 不触发、外加一条新误伤（0 TP / 1 FP）。
   v3 引入文档作用域后结果应当与 root 无关 —— 本断言盯住这个不变量。

用法
====
  python _tools/m4_real_corpus_check.py            # 校验
  python _tools/m4_real_corpus_check.py --update   # 重写 golden（须人核 diff）

路径全部由 `__file__` 推导，无机器相关硬编码。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# cp936 第三次：本脚本自己的 stdout 也得显式 UTF-8，否则中文报告在管道里是乱码。
# 教训泛化：**任何会打中文的 Python 入口在 Windows 上都要显式 reconfigure**，
# 不只是 hook。_lib.py 只覆盖了引它的 hook。
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

_TOOLS = Path(__file__).resolve().parent
_BOOTSTRAP = _TOOLS.parent
_SKILLS = _BOOTSTRAP.parent
HOOK = _BOOTSTRAP / "templates" / ".claude" / "hooks" / "doc_ref_integrity.py"
GOLDEN = _TOOLS / "m4_golden.txt"

# 扫哪些仓：bootstrap 自己 + 同级的 bilateral-review（存在才扫）
CORPUS_ROOTS = [p for p in (_BOOTSTRAP, _SKILLS / "bilateral-review") if p.is_dir()]
SKIP_PARTS = {"_tools", "__pycache__", ".git"}

_FINDING = re.compile(r"^\s+(\S+):(\d+) -> `(.+)`$")


def _md_files(root: Path) -> list[Path]:
    out = []
    for p in sorted(root.rglob("*.md")):
        if SKIP_PARTS & set(p.relative_to(root).parts):
            continue
        out.append(p)
    return out


def _run(md: Path, project_dir: str) -> tuple[int, list[str], str]:
    """跑一次 hook，返回 (exit, 规范化发现行, stderr 原文)。"""
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Write",
        "tool_input": {"file_path": str(md)},
    }
    env = {**os.environ, "CLAUDE_PROJECT_DIR": project_dir}
    env.pop("CLAUDE_SKIP_HOOKS", None)
    env.pop("CLAUDE_SKIP_HOOK", None)
    r = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=120,
    )
    findings = []
    for line in (r.stderr or "").splitlines():
        m = _FINDING.match(line)
        if m:
            findings.append(f"{m.group(2)} -> {m.group(3)}")
    return r.returncode, findings, (r.stderr or "")


def _sweep(project_dir: str) -> tuple[list[str], list[str]]:
    """返回 (发现行列表, 降级NOTE列表)。发现行格式: <仓名>/<相对路径>:<行> -> <ref>"""
    rows: list[str] = []
    notes: list[str] = []
    for root in CORPUS_ROOTS:
        for md in _md_files(root):
            rc, fs, err = _run(md, project_dir)
            rel = f"{root.name}/{md.relative_to(root).as_posix()}"
            if "NOTE:" in err:
                notes.append(f"{rel}: {err.split('NOTE:')[1].strip().splitlines()[0]}")
            for f in fs:
                rows.append(f"{rel}:{f}")
    return sorted(rows), sorted(notes)


CANARY = _TOOLS / "m4_canary" / "CANARY.md"
RENDER = _BOOTSTRAP / "render.py"


def _canary_check() -> bool:
    """断言 0：hook 还活着吗。

    （第 2 轮评审 over-claim D5）golden 为 0 条时，断言 1/2 无法区分
    "hook 正常"与"hook 完全失效"——把 `_is_checkable` 改成永远 return None，
    两条断言都会 ALL PASS。canary 是一份**故意含一条坏引用**的 md：它必须被
    报成缺失，报不出来就说明 hook 死了。
    """
    print("=== 断言 0：hook 还活着（canary）===")
    if not CANARY.is_file():
        print(f"  FAIL: canary 不存在 {CANARY}")
        return False
    rc, findings, err = _run(CANARY, str(CANARY.parent))
    ok = rc == 2 and len(findings) == 1
    print(f"  {'OK  ' if ok else 'FAIL'}  canary exit={rc}, 发现 {len(findings)} 条 "
          f"(期望 exit=2 且恰 1 条)")
    if not ok:
        for f in findings:
            print(f"        {f}")
        print("        → hook 可能已失效，或 canary 被人'修'了。"
              "绝不要创建那个被引用的文件，也不要把它加进 .doc-ref-ignore。")
    return ok


def _rendered_check() -> bool:
    """断言 3：**渲染出的项目**上跑 M4，必须零发现。

    （第 2 轮评审承重 B3）当时的语料只有两个 skill 仓，结构上看不到
    "A 层过、B 层不过"：`templates/agent_docs/tdd_workflow.md` 的示例路径
    `src/foo.py` 在 bootstrap 仓里因 `templates/src` 不存在而被判外部引用跳过，
    但 python skeleton 会渲染 `src/.gitkeep` / `tests/.gitkeep` ⇒ 渲染出的项目里
    首段存在 ⇒ 全路径不存在 ⇒ **每个新项目一编辑该文档就被拦**。

    这与 bootstrap 自家 P0-B（render_fixtures "validate the PRODUCT is correct,
    not the skill templates"）同范式：对产物下断言，不对模板下断言。
    """
    print("\n=== 断言 3：渲染产物上零发现（P0-B：验产物不验模板）===")
    if not RENDER.is_file():
        print(f"  FAIL: render.py 不存在 {RENDER}")
        return False
    with tempfile.TemporaryDirectory() as raw:
        proj = Path(raw) / "m4probe"
        proj.mkdir()
        r = subprocess.run(
            [sys.executable, str(RENDER), "--stack", "python",
             "--name", "m4probe", "--target", str(proj)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=300,
        )
        if r.returncode != 0:
            print(f"  FAIL: render 退出 {r.returncode}")
            print("        " + (r.stderr or "").strip()[-600:])
            return False
        mds = [p for p in sorted(proj.rglob("*.md"))
               if not (SKIP_PARTS & set(p.relative_to(proj).parts))]
        rows: list[str] = []
        notes: list[str] = []
        for md in mds:
            rc, fs, err = _run(md, str(proj))
            rel = md.relative_to(proj).as_posix()
            if "NOTE:" in err:
                notes.append(rel)
            rows.extend(f"{rel}:{f}" for f in fs)
        ok = not rows and not notes
        print(f"  {'OK  ' if ok else 'FAIL'}  渲染项目 {len(mds)} 个 md，"
              f"{len(rows)} 条发现" + (f"，{len(notes)} 个降级" if notes else ""))
        for x in sorted(rows):
            print(f"        + {x}")
        for x in notes:
            print(f"        NOTE(降级) {x}")
        if rows:
            print("        → 这类是'skill 仓过、渲染项目不过'。修法通常是把示例路径"
                  "写成占位形式（角括号已豁免），**不是**往 templates/.doc-ref-ignore 加白名单。")
        return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true", help="重写 golden（须人核 diff）")
    args = ap.parse_args()

    if not HOOK.is_file():
        print(f"FAIL: hook 不存在 {HOOK}", file=sys.stderr)
        return 2

    canary_ok = _canary_check()
    print()

    # 断言 2 的素材：三种差异很大的 root
    with tempfile.TemporaryDirectory() as tmp:
        candidates = {
            "skill-dir": str(_BOOTSTRAP),
            "skills-parent": str(_SKILLS),
            "far-away-tmp": tmp,
            "home": str(Path.home()),
        }
        results = {name: _sweep(d) for name, d in candidates.items()}

    print("=== 语料 ===")
    for root in CORPUS_ROOTS:
        print(f"  {root.name}: {len(_md_files(root))} 个 md")

    print("\n=== 断言 2：发现集对 $CLAUDE_PROJECT_DIR 不敏感 ===")
    baseline = results["skill-dir"][0]
    invariant_ok = True
    for name, (rows, notes) in results.items():
        same = rows == baseline
        print(f"  {'OK  ' if same else 'DIFF'}  {name:14s} {len(rows)} 条发现"
              + (f"  / {len(notes)} 条降级NOTE" if notes else ""))
        if not same:
            invariant_ok = False
            for d in sorted(set(rows) ^ set(baseline)):
                print(f"          ± {d}")
        for n in notes:
            print(f"          NOTE {n}")
            invariant_ok = False  # 降级即不可接受：说明作用域标记缺失

    print("\n=== 断言 1：发现集 == golden ===")
    if args.update:
        GOLDEN.write_text(
            "# M4 真实语料 golden —— 由 _tools/m4_real_corpus_check.py --update 生成。\n"
            "# 每行 = 一条真实语料上的发现。新增/消失都必须人核后才改这里。\n"
            + "".join(f"{r}\n" for r in baseline),
            encoding="utf-8",
        )
        print(f"  已重写 {GOLDEN.name}（{len(baseline)} 条）。请人核 git diff。")
        return 0 if invariant_ok else 1

    if not GOLDEN.is_file():
        print(f"  FAIL: golden 不存在。先跑 --update 并人核。", file=sys.stderr)
        return 2
    expected = [
        ln.strip()
        for ln in GOLDEN.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    golden_ok = baseline == expected
    if golden_ok:
        print(f"  OK  {len(baseline)} 条，与 golden 一致")
    else:
        print("  FAIL  与 golden 不一致：")
        for d in sorted(set(baseline) - set(expected)):
            print(f"        + {d}  (新发现)")
        for d in sorted(set(expected) - set(baseline)):
            print(f"        - {d}  (消失了 —— 是修了，还是被排除规则误豁免了？)")

    rendered_ok = _rendered_check()

    ok = canary_ok and invariant_ok and golden_ok and rendered_ok
    print()
    print(f"断言0 canary={'OK' if canary_ok else 'FAIL'}  "
          f"断言1 golden={'OK' if golden_ok else 'FAIL'}  "
          f"断言2 root不敏感={'OK' if invariant_ok else 'FAIL'}  "
          f"断言3 渲染产物={'OK' if rendered_ok else 'FAIL'}")
    print("ALL PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
