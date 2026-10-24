# /// script
# requires-python = ">=3.10"
# ///
"""PostToolUse Edit|Write|MultiEdit (M4): markdown 文档引用完整性。

MOTIVATING case（真实撞到，2026-10-14）
=======================================
系统级 skill `bilateral-review/SKILL.md` 两处写"详 `runtime.md`"，而该文件
**从不存在**。这条在多轮双边评审里存活了下来——语义评审看的是论证，没人
逐个 stat 文档里提到的文件。同期还抓到 `runtime/relay.py` 顶部 docstring
声称 "composed 当前仍经 argv 传给 claude -p"，而 v2.2 早已改成 stdin（代码
`input=composed`）——同一类："文档说有/说是，实际没有/不是"。

SCOPE（C2 诚实；v3 按第 1 轮评审补全了被漏掉的边界）
=====================================================
只验**引用的路径存在**，不验：
  - 引用的内容是否真如描述（语义，归双边评审）
  - 代码与 docstring 是否一致（上面 relay.py 那半条抓不到）
  - 引用"该不该存在"（人的判断）

**覆盖形态的边界（v2 漏声明，评审方点名）**：
  - 只抓 **markdown 行内链接 `[t](p)`** 与 **单行反引号跨度 `` `p` ``**。
    **裸散文里的引用抓不到。** motivating case 自己就有反例：
    `bilateral-review/SKILL.md:46` 的 `` `runtime.md` `` 被抓，而同文件 `:49`
    的"（详 runtime.md What 表）"是裸散文 → **抓不到**。所以"文档引用完整性"
    这个名字比实际能力大，实际是"链接与反引号引用的完整性"。
  - **只读 `.md` / `.markdown`**（`main()` 的后缀过滤）。所以 `.py` docstring、
    `.tmpl`、`.json`、`.toml` 里的全部引用都不在覆盖内。
    ⚠️ 此条前一版写成了"含 `$` 的候选不检查 → `settings.json.tmpl` 的 12 条
    hook 注册永不被检查 → 这条可机械化（剥前缀再查）但没做"。**那段归因是
    错的**，第 2 轮评审 D1 指出：`settings.json.tmpl` 压根不会被本 hook 读到
    （后缀过滤），与 `$` 规则无关；而且**全仓 `.md` 里零命中**
    `$CLAUDE_PROJECT_DIR/.claude/hooks` 形态，所以"剥前缀再查"做了也覆盖不到
    任何东西。一段专门用来兜底诚实的 SCOPE 里放了一条错因果 + 一个无效修法，
    本身就是 over-claim（"声称等价而实不等价"）。
  - **含 `$` 的候选不检查**（`_is_checkable`）—— 这条规则本身仍在，只是它的
    后果不是上面那个。真实后果是 md 里凡写成 `$VAR/...` 形态的引用不被检查。
  - **行号漂移结构上不可见。** `_LINENO` 把 `file.py:123` 的行号剥掉再查存在性，
    所以"文件还在、行号早就指错了"一律通过。第 2 轮评审因此抓到 8 处失准引用，
    **成因正是本轮给四个文件顶部挂退役横幅 —— 顶部插入会平移全文行号**。
    由此固化一条纪律：**在文件顶部插入内容后，必须同步检查指向该文件的
    `file:line` 引用**；更稳的做法是引用**符号名或小节标题**而非行号
    （本轮已把那 8 处改成锚点形式）。这条可机械化（解析引用 + 比对该行内容
    是否仍含预期 token）但未做。
  - **HTML 注释 `<!-- -->` 里的引用照常检查**（`_strip_fences` 只剔除
    ``` / ~~~ 代码块）。这未必是缺陷——注释里的过期引用同样误导读者——但它
    原先没被声明。实例：`_tools/m4_canary/CANARY.md` 第一版在维护注释里复述了
    那个故意不存在的文件名，于是 canary 断言收到 2 条而非 1 条。
  - **含反斜杠的候选全部不检查**，理由"md 里多为示例"是断言而非实测。
  - **类2「首段须在作用域内存在」的代价不止"排除别的产物"**：它同时放过
    "首段恰好不在作用域内、但其实是打错的内部引用"。v2 把这条**代价**写成了
    **定义**（"否则这条引用不是本仓内部引用"），是选择性诚实，已改。
  - 类5「无斜杠 + 单前导点」牺牲裸 dotfile 名检查（`.gitignore`）——这条 v2
    已如实声明，保留。
  - 类6「含括号即跳过」的代价（紧贴括号的引用不检查）v2 未声明，现声明。

低假阳性是硬要求（v2 的由来，务必读完再改）
===========================================
v1 在 8/8 自造 fixture 上全绿，但一打真实文档就炸：bootstrap/SKILL.md 报
27 条、bilateral-review/SKILL.md 报 13 条，其中仅 1 条（`runtime.md`）是真
缺陷。fixture 只覆盖了作者想到的排除项，**没覆盖真实文档形态**——与 bootstrap
Step 4d 要堵的方法论盲区同类。v2 据实测 FP 分四类定规则：

  类1（真 bug）  前导点被剥掉：`.claude/x` 曾被 strip(",.;:") 剥成 `claude/x`。
                 修：只 rstrip，永不 lstrip。
  类2  文档在描述"别的产物"：skill 文档讲它**生成的项目**（`src/`、`contracts/`、
       `specs/003-…/`），这些在 skill 自己这个仓里本就不存在。
       修：**首段必须在本仓存在**，否则这条引用不是本仓内部引用 → 不检查。
  类3  跨仓/跨产物合法引用：bilateral-review 引 bootstrap 的 `_lib.py`。
       修：`.doc-ref-ignore` 显式白名单（加白名单是可见动作，同 WAIVE 哲学）。
  类4  斜杠不是路径分隔符：`spec/plan/tasks/CLAUDE.md`（"或"的意思）、
       `.json/.md/.toml`（扩展名列举）。类2 的首段规则顺带盖住。

判定三档
========
  A. 含 `/` → **首段须在 base 或 root 存在**；再按 base→root 解析全路径。
  B. 裸文件名 → 同目录兄弟 → 全项目按名搜；哪里都没有才算缺失。
     注意：A/B 都无法区分"打错的内部引用"与"合法的外部引用"
     （`runtime.md` 与 `REVIEW.md` 机械上无差别）→ 这是 `.doc-ref-ignore`
     存在的理由，也是本 hook **不可约**的边界。
  C. `.doc-ref-ignore` 命中 → 跳过。

新 FP 被发现即在 `_is_checkable()` 或 `.doc-ref-ignore` 加一条并补 fixture。
**不要改成 warn-only**——warn 会被噪音淹没，等于没有。
"""

from __future__ import annotations

import fnmatch
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _lib import (  # noqa: E402
    allow,
    block,
    check_skip,
    find_project_root,
    read_hook_input,
    warn,
)

HOOK_NAME = "doc_ref_integrity"
IGNORE_FILE = ".doc-ref-ignore"

# 全项目按名搜索的条目上限：超过则放弃 B 档，避免巨仓里拖慢每次编辑
_SCAN_CAP = 20000

_SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", "dist", "build", ".tox", ".idea", ".vscode",
    "target", ".next", ".turbo",
}

_PATHY_EXT = re.compile(
    r"\.(md|markdown|py|pyi|ya?ml|json|toml|txt|rst|sh|bash|ps1|bat|cmd|cfg|ini|"
    r"lock|tmpl|j2|sql|csv|tsv|html?|css|js|mjs|cjs|ts|tsx|jsx|java|kt|go|rs|c|h|"
    r"cpp|hpp|rb|php|xml|svg|png|jpe?g|gif|pdf|env|gitignore|dockerfile)$",
    re.IGNORECASE,
)

_LINK = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)\)")
_TICK = re.compile(r"`([^`\n]+)`")
_LINENO = re.compile(r":\d+(?:-\d+)?$")

# 只从右侧剥句读。**绝不 lstrip**——`.claude/` / `.gitignore` 的前导点是
# 路径的一部分，v1 用 strip() 两端剥，把 `.claude/hooks/x.py` 变成
# `claude/hooks/x.py` 后必然找不到，是 FP 类1 的根因。
_TRAIL_PUNCT = ",;:!?.。，、）)】]"


def _strip_fences(text: str) -> list[tuple[int, str]]:
    """返回 [(行号, 行内容)]，已剔除 fenced code block 内的行。

    代码块里全是示例命令与伪路径，是 FP 主要来源，整段跳过。
    """
    out: list[tuple[int, str]] = []
    in_fence = False
    fence_tok = ""
    for i, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if not in_fence and (stripped.startswith("```") or stripped.startswith("~~~")):
            in_fence = True
            fence_tok = stripped[:3]
            continue
        if in_fence:
            if stripped.startswith(fence_tok):
                in_fence = False
            continue
        out.append((i, line))
    return out


def _is_checkable(raw: str) -> str | None:
    """规范化成可检查路径，或 None（不检查）。每条排除都是一次 FP 防御。"""
    s = raw.strip().rstrip(_TRAIL_PUNCT)
    if not s:
        return None

    if s.startswith("#"):
        return None
    s = s.split("#", 1)[0].strip().rstrip(_TRAIL_PUNCT)
    if not s:
        return None

    # 剥 file:line / file:line-line（trust-but-verify 引行约定）
    s = _LINENO.sub("", s)

    if " " in s or "\t" in s:
        return None  # 命令行或散文
    if re.match(r"^[a-z][a-z0-9+.-]*://", s, re.IGNORECASE) or s.startswith("//"):
        return None
    if s.startswith("mailto:"):
        return None
    if "$" in s or "{" in s or "}" in s:
        return None  # 环境变量 / 模板占位
    if "<" in s or ">" in s:
        return None  # 角括号占位
    if any(c in s for c in "*?[]"):
        return None  # glob
    if any(c in s for c in "()（）"):
        return None  # FP类6：散文括号导致捕获残缺，如 `CLAUDE.md(.tmpl`
    if "..." in s or "…" in s:
        return None
    # FP类5：纯扩展名 token。散文常写"只有 `.tmpl` 后缀的文件"、"`.py` 不被替换"，
    # 这些是扩展名不是文件名。机械上 `.tmpl`（扩展名）与 `.gitignore`（dotfile
    # 文件名）完全同形，无法区分 → 一律不检查「无斜杠且只有一个前导点」的 token。
    # 代价：裸写的 dotfile 名（`.gitignore`）不再被检查；带路径的
    # （`.claude/hooks/x.py`）仍检查。这是为消掉整类 FP 付的已知代价。
    if "/" not in s and s.startswith(".") and s.count(".") == 1:
        return None
    if "NNN" in s:
        return None  # spec 编号占位约定
    if s.startswith("/") or s.startswith("~"):
        return None  # 仓外，无法判定
    if re.match(r"^[A-Za-z]:[\\/]", s):
        return None  # Windows 盘符
    if "\\" in s:
        return None  # 反斜杠路径在 md 里多为示例
    if s.startswith("./"):
        s = s[2:]
    if not s:
        return None

    if not ("/" in s or _PATHY_EXT.search(s)):
        return None  # 既无斜杠又无扩展名 = 普通词
    return s


def _iter_candidates(lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
    seen: set[tuple[int, str]] = set()
    out: list[tuple[int, str]] = []
    for lineno, line in lines:
        for pat in (_LINK, _TICK):
            for m in pat.finditer(line):
                c = _is_checkable(m.group(1))
                if c and (lineno, c) not in seen:
                    seen.add((lineno, c))
                    out.append((lineno, c))
    return out


# 标记"一个文档单元的边界"的文件/目录名。见 _find_doc_scope。
_SCOPE_MARKERS = (".doc-ref-ignore", ".git", ".claude", "SKILL.md", "pyproject.toml")
_SCOPE_MAX_UP = 12


def _find_doc_scope(md: Path, project_root: Path) -> Path:
    """返回这份 md 所属的**文档作用域**（解析基点 + 索引边界 + ignore 落点）。

    v3（2026-10-14 第 1 轮评审后）。v2 用 `find_project_root()` 同时当解析基点、
    `_build_name_index` 的根和 `.doc-ref-ignore` 的落点，实测**三者皆错**：

      - 本机 skill 目录是软链到 dotfile 仓，且 skill 目录与 dotfile 仓根**都没有
        `.claude/`** → `find_project_root()` 的 cwd-walk-up 停不下来 → root 恒为
        `C:/Users/Admin`（即 $CLAUDE_PROJECT_DIR）。
      - 于是 `.doc-ref-ignore` 只在 `C:/Users/Admin/` 查一处（不存在）→ 两个
        skill 里的白名单文件**永不被加载**。
      - 于是 `_build_name_index(C:/Users/Admin)` 条目数远超 _SCAN_CAP（实测仅
        AppData/Local 四层深就有 19270）→ 裸文件名档整体放弃 → **motivating
        case `runtime.md`（裸名）在生产环境根本不触发**；同时 `.claude/hooks/
        review_checkpoint.py` 变成一条新假阳性。净效果 0 TP / 1 FP。

    修法：作用域 = 从 md 所在目录向上找到的**第一个带 _SCOPE_MARKERS 标记的
    目录**（最多 _SCOPE_MAX_UP 层）。skill 目录有 SKILL.md/.doc-ref-ignore →
    作用域就是该 skill；渲染出的项目根有 .claude/ → 作用域就是项目根。两者都
    得到一棵小树 + 正确的 ignore 落点。

    兜底：找不到标记时，若 project_root 是 md 的祖先则用它（保持与旧行为兼容），
    否则用 md 所在目录（**有界**，绝不退回巨树）。

    ⚠️ 残留（第 2 轮评审 B1，前一版只声明了兜底分支）：**marker 分支本身也能
    返回巨树**。`.claude` 在标记集里，而 `$HOME/.claude` 在本机存在 ⇒ 任何
    "最近标记恰好是 $HOME"的 md，作用域就是 `C:/Users/Admin` ⇒ 超 _SCAN_CAP ⇒
    B 档放弃（有 NOTE，不静默）+ **A 档静默跳过**（首段不在作用域即 continue）。
    判为 nit 而非承重的理由：本 hook 只在渲染出的项目里注册
    （`settings.json.tmpl`），而渲染项目根必有 `.claude/` ⇒ 注册部署下不可达。
    """
    d = md.parent.resolve()
    for _ in range(_SCOPE_MAX_UP):
        for marker in _SCOPE_MARKERS:
            if (d / marker).exists():
                return d
        if d.parent == d:
            break
        d = d.parent
    pr = project_root.resolve()
    try:
        md.resolve().relative_to(pr)
        return pr
    except ValueError:
        return md.parent.resolve()


def _load_ignore(start: Path) -> list[str]:
    """沿祖先链收集所有 `.doc-ref-ignore` 的并集（近似 .gitignore 组合语义）。

    用途：声明"文档合法引用的外部/跨产物路径"。机械上 `runtime.md`（打错）
    与 `REVIEW.md`（合法外部引用）无法区分，故必须有显式出口。加白名单是
    **可见且可审计**的动作——同 REVIEW.md WAIVE 行哲学。

    为什么要沿祖先链而非只查作用域一处（v3.1，2026-10-14）：作用域由
    _SCOPE_MARKERS 决定，可能停在比 ignore 文件更深的目录。实测实例：
    `bootstrap/templates/.claude/hooks/_fixtures/README.md` 的作用域停在
    `templates/`（因 `templates/.claude` 命中 `.claude` 标记），而白名单在
    `bootstrap/.doc-ref-ignore` → 只查一处会漏加载，`hooks_config.json`
    变成假阳性。并集语义同时让"仓级通用白名单 + 子目录追加"成为可能。
    """
    pats: list[str] = []
    d = start.resolve()
    for _ in range(_SCOPE_MAX_UP):
        f = d / IGNORE_FILE
        if f.is_file():
            try:
                for ln in f.read_text(encoding="utf-8").splitlines():
                    s = ln.strip()
                    if s and not s.startswith("#"):
                        pats.append(s)
            except (OSError, UnicodeDecodeError):
                pass
        if d.parent == d:
            break
        d = d.parent
    return pats


def _build_name_index(root: Path) -> dict[str, int] | None:
    """basename -> 出现次数。超过 _SCAN_CAP 返回 None（放弃 B 档）。"""
    idx: dict[str, int] = {}
    n = 0
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        for e in entries:
            n += 1
            if n > _SCAN_CAP:
                return None
            if e.is_dir():
                if e.name not in _SKIP_DIRS:
                    stack.append(e)
            else:
                idx[e.name] = idx.get(e.name, 0) + 1
    return idx


def main() -> None:
    if check_skip(HOOK_NAME):
        allow()

    data = read_hook_input()
    if data.get("tool_name", "") not in ("Edit", "Write", "MultiEdit"):
        allow()

    fp_raw = (data.get("tool_input") or {}).get("file_path")
    if not fp_raw:
        allow()
    md = Path(fp_raw)
    if md.suffix.lower() not in (".md", ".markdown"):
        allow()

    root = find_project_root()
    if not md.is_absolute():
        md = (root / md).resolve()
    if not md.is_file():
        allow()  # PostToolUse 下该已落盘；不在说明被移走/删了，非本 hook 的事

    try:
        text = md.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        warn(HOOK_NAME, f"读不了 {md}（{e}）—— 跳过引用检查")

    cands = _iter_candidates(_strip_fences(text))
    if not cands:
        allow()

    base = md.parent
    # v3：解析基点 / 索引边界 / ignore 落点三者统一用**文档作用域**，不再用
    # project_root —— 后者对 skill 文档粒度太粗，实测导致 0 TP / 1 FP。
    scope = _find_doc_scope(md, root)
    # ignore 沿 md 所在目录向上取并集（不只查 scope 一处）——见 _load_ignore
    ignore = _load_ignore(base)
    name_idx: dict[str, int] | None = None
    scanned = False
    capped = False
    missing: list[tuple[int, str]] = []

    for lineno, ref in cands:
        if any(fnmatch.fnmatch(ref, pat) for pat in ignore):
            continue

        if "/" in ref:
            # 类2/类4 防御：首段不在作用域内 → 这条不是内部引用，不检查
            first = ref.split("/", 1)[0]
            if not (base / first).exists() and not (scope / first).exists():
                continue
            if (base / ref).exists() or (scope / ref).exists():
                continue
            missing.append((lineno, ref))
            continue

        # B 档：裸文件名
        if (base / ref).exists():
            continue
        if not scanned:
            name_idx = _build_name_index(scope)
            scanned = True
        if name_idx is None:
            capped = True
            continue  # 仓太大，放弃 B 档（下面显式说明，不假装检查过）
        if name_idx.get(ref, 0) > 0:
            continue
        missing.append((lineno, ref))

    if capped:
        # 不静默降级：B 档被跳过这件事必须可见。v3 后作用域已收窄到文档单元，
        # 正常情况下不该再触发；若触发说明作用域标记缺失（该目录树里没有
        # .doc-ref-ignore / .git / .claude / SKILL.md / pyproject.toml）。
        print(
            f"[{HOOK_NAME}] NOTE: 作用域 {scope} 条目数超过 {_SCAN_CAP}，"
            f"裸文件名档未检查（请在该文档单元根放一个 .doc-ref-ignore 以收窄作用域）",
            file=sys.stderr,
        )

    if missing:
        detail = "\n".join(f"    {md.name}:{ln} -> `{r}`" for ln, r in missing)
        block(
            HOOK_NAME,
            f"{md} 引用了 {len(missing)} 个不存在的路径：\n{detail}\n"
            f"  修法三选一：\n"
            f"    1) 建该文件 / 改成正确路径（多数情况）\n"
            f"    2) 若是示例，写成占位形式（角括号、双花括号模板变量、glob，"
            f"或放进代码块——都被豁免）\n"
            f"    3) 若是**合法的外部/跨产物引用**，把模式加进 {IGNORE_FILE}"
            f"（一行一个 fnmatch 模式）——这是显式可审计动作，别用来掩盖打错的引用\n"
            f"  单次误伤放行：CLAUDE_SKIP_HOOK={HOOK_NAME}"
            f"（并请把该模式补进 _is_checkable 的排除清单）",
        )
    allow()


if __name__ == "__main__":
    main()
