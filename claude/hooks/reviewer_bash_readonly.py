# /// script
# requires-python = ">=3.10"
# ///
"""PreToolUse(Bash) hook —— 把评审方的 Bash 收窄到只读。**best-effort 闸，不是机械保证。**

诚实定位（v2，2026-10-14 第 1 轮评审实测后降级）
================================================
v1 的 docstring 和 charter 都写过"这是机械保证"。**那是 over-claim，已被实测
否证。** 评审方在自己会话里跑了活体探针，两条绕过成功：

  X1  `true & whoami`              → 输出 Admin（`_STRUCTURAL` 有 `&&` 无单个 `&`）
  X2  `awk 'BEGIN{system("x")}'`   → 输出 Admin（`{` 不被拦、awk 在白名单）

另读码确证 7 条写能力漏放：`git config --file <任意路径> k v`、`git tag X`、
`git branch X`、`git remote add`、`git symbolic-ref HEAD`、`sort -o FILE`、
`uniq IN OUT`、`find -fprint0`、`sed 'w FILE'`。全部由提案方独立复现确认。

v2 据此做两件事：
  1. 堵掉全部已确证的洞（见下"本版修了什么"）
  2. **把声称降级为 best-effort**，并在下方维护一份**已知残留清单**

本闸挡的是**误操作**，不是**恶意评审方**。想要真机械保证需要容器/namespace
只读挂载或不经 shell 直调 argv —— 人已作范围决定不投入（2026-10-14）。

本版修了什么
============
- **token 级判断取代原始字符串 `in`**：用 `shlex.shlex(punctuation_chars=True)`
  分词，结构操作符只有在**未被引号包裹**时才成为独立 token。这同时：
    · 堵住 X1（`&` 成为独立 token 被拦）
    · 消掉 v1 三类实测误伤（`grep "a > b"`、`find ... 2>/dev/null`、
      `grep -n "a\|b"` —— 引号内的 `>` / `|` / `\|` 不再被误判）
- 移除 `awk`、`sed` —— 解释型语言的写/执行原语封不完（X2 证明"封写 ≠ 封执行"）
- `git`：子命令白名单 + **"裸列出型"子命令禁带位置参数**（`git tag` 放行、
  `git tag X` 拦），取代原先那张抓不全的 flag 黑名单
- `git -C <dir>` / `-c k=v` 等全局选项正确跳过（v1 把 `-C` 的值误当子命令）
- `sort` 禁 `-o/--output`；`uniq` 禁第二位置参数；`find` 补 `-fprint0`；
  `file` 禁 `-C`
- `>` / `>>` 到 `/dev/null`(NUL) 放行（纯丢弃，无写风险）
- 命令替换按 shell 真语义判：**单引号内**的 `$(` / 反引号是字面量 → 放行；
  **双引号内或裸** → 拦（bash 确实会执行）

第 2 轮评审（2026-10-16）又修了什么
===================================
评审方在自己会话里再次活体探针，**又击穿一次**，另读码确证两类：

- **C1（最严重）`git --version | <任意命令>` = 整闸失效。** 实测
  `git --version | whoami` 输出 Admin。根因是 `_check_git` 在"找不到子命令"
  时调 `allow()`，而 `allow()` 是 `sys.exit(0)` —— **在分段循环的第一段就
  退出整个进程，管道后面所有段从未被检查**。与第 1 轮 X1/X2 同一类：
  *一个 token 级 accept 短路掉整条检查*。修：改成 `return`，并立下规矩
  **任何 `_check_*` 函数里不得出现 `allow()`**。
- **C2 裸 `git stash` 被放行。** 我把它放进了 `_GIT_LIST_ONLY`（"裸列出型"），
  但 `git stash` 裸形态**本身就是写**（≡ `git stash push`）。闸在它自己声明
  要挡的"误操作"范围内失效。修：移出白名单。
- **C3 白名单命令自带执行原语这一整类。** 见 `_CMD_VALUED_FLAGS`。
- **N1 `git check-ignore` 等纯只读子命令被误伤。** 已补进读白名单。

⚠️ 已知残留（declare-as-found，非穷尽）
=======================================
0. **"一个 accept 短路掉整条检查"这一类**（第 1 轮 X1/X2、第 2 轮 C1 同根，
   三次同类）。现有纪律：`_check_*` 内只许 `return` / `block()`，`allow()`
   只许出现在 `main()`。**但这条纪律没有机械强制** —— 加一个 grep 式自检
   或一条 fixture 是可做的，未做。
1. **不解析 shell 语法**，只做 token 级启发式。bash 语法远比这复杂：
   process substitution `<(…)`、brace expansion、`$'…'` ANSI-C quoting、
   `eval` 变体等均未审。
1b. **白名单命令自带执行/写原语**（C3 那一类）。`_CMD_VALUED_FLAGS` 覆盖的
   是**已被实测或读码确证**的那几个 flag，**不是穷尽**。每个白名单命令的
   man page 都可能还藏着取值为命令的 flag。这一类与 awk/sed 被整体移除是
   同一条教训；对还留在白名单里的命令，该教训只做到了"已知即封"。
2. `cmd = basename(toks[0])` 使白名单是**名义的** —— PATH 上任何叫 `cat` 的
   可执行都放行。
3. 白名单命令的冷门写 flag 必然未穷尽（`file -C` 已修，同类还有多少未知）。
4. `jq` 的 `--rawfile` / `input_filename` 等未逐个审。
5. 白名单的 `cat` 可读 `~/.ssh/*`、`~/.claude/.credentials.json`；读到的内容
   会随评审方输出进落盘件。本轮落点 `~/.claude/.bilateral-review/` 不在任何
   git 仓内，故无"泄漏进仓库"的路径 —— 但这是环境巧合，不是机制保证。
6. **逃生口即解除路径**：`CLAUDE_SKIP_HOOKS=1` 可停本闸，而主会话有写
   `~/.claude/settings.json` 的 `env` 块的权限。

新洞被发现即在此追加 + 补用例。**不要把本文件的声称改回"机械保证"。**

stdlib-only；逃生口同 bootstrap 范式。
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys

# cp936 的另一个方向（2026-10-14 评审实测）：Windows 上 stderr 用 locale
# codepage 编码而 harness 按 UTF-8 解 → 中文 BLOCK 文案全乱码 → 闸拦下来时
# "该怎么办"不可读，fail-loud 退化成 fail-silent-ish。
try:
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

HOOK_NAME = "reviewer_bash_readonly"

# ---- 命令白名单 ------------------------------------------------------------
# 刻意不含 awk / sed / python / perl / ruby / node / xargs / env / sh / bash：
# 解释型或可转发执行的命令，其写与执行原语封不完（X2 教训）。
_ALLOWED_CMDS = {
    "git",  # 子命令另行限制
    "rg", "grep", "egrep", "fgrep",
    "cat", "head", "tail", "nl", "wc",
    "ls", "find", "stat", "file", "realpath", "basename", "dirname",
    "sort", "uniq", "cut", "tr", "column",
    "diff", "cmp",
    "echo", "printf", "true", "false", "pwd", "which", "type",
    "jq",
}

# git 只读子命令：位置参数是**读取目标**，放行
_GIT_READ_WITH_ARGS = {
    "log", "show", "diff", "grep", "cat-file", "rev-parse", "rev-list",
    "ls-files", "ls-tree", "blame", "describe", "status", "shortlog",
    "name-rev", "for-each-ref", "show-ref", "help", "version", "whatchanged",
    # 第 2 轮评审 N1：check-ignore 是纯只读却被误伤。同类一并补齐。
    "check-ignore", "check-attr", "ls-remote", "var", "count-objects",
    "merge-base", "diff-tree", "diff-files", "diff-index", "annotate",
    "verify-commit", "verify-tag", "stripspace",
}
# git "裸列出 / 带位置参数即写"子命令：**禁任何位置参数**
#   git tag        -> 列出（放行）
#   git tag EVIL   -> 建 tag（拦）
# ⚠️ `stash` 已移出（第 2 轮评审 C2）：它的**裸形态本身就是写**
# （`git stash` ≡ `git stash push`；列出是 `git stash list`），放进"裸列出型"
# 是我判错了类。现在它不在任何白名单里 → 整体被拦。代价：`git stash list`
# 这个真只读用法也被拦，接受（评审方极少需要）。
_GIT_LIST_ONLY = {"tag", "branch", "remote", "config", "symbolic-ref", "notes"}
# 即使在 _GIT_READ_WITH_ARGS 里也必须拦的 flag
_GIT_BAD_FLAGS = {
    "--file", "--global", "--system", "--local", "--add", "--unset",
    "--unset-all", "--replace-all", "--rename-section", "--remove-section",
    "--edit", "-e", "--output",
    # 第 2 轮评审 C2 附带：`--edit-description` 与 `--edit` 是不同串，
    # 原先 `in` 比对漏放；它既写 config 又调编辑器。
    "--edit-description", "--set-upstream-to", "--unset-upstream",
}
# git 全局选项中**吃一个值**的（找子命令时要连值一起跳过）
_GIT_GLOBAL_VALUED = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}

# ★ 第 2 轮评审 C3：**白名单命令自带执行原语**这一整类。
# 这正是 awk/sed 被整体移除的理由（"封写 ≠ 封执行"），但同一条教训当时没
# 应用到 git/rg/sort 上，清单里也没有这一类。实测 exit=0 的三例：
#     git -c core.fsmonitor=whoami status
#     rg --pre whoami foo
#     sort --compress-program=whoami f
# 判据：**凡取值是"一条命令"的 flag，一律拦**，不试图白名单其安全取值
# （`git -c` 的危险 key 有 core.fsmonitor / diff.external / core.pager /
#  core.editor / core.sshCommand / credential.helper / filter.*.clean /
#  alias.* / uploadpack.packObjectsHook … 封不完）。
_CMD_VALUED_FLAGS = {
    "git": {
        "-c", "--config-env", "--exec-path", "--upload-pack", "--receive-pack",
        "-O", "--open-files-in-pager", "--ext-diff", "-w", "--web",
        "--pager", "--editor",
    },
    "rg": {"--pre", "--hostname-bin", "--generate"},
    "sort": {"--compress-program"},
    "grep": {"--devices"},  # 占位；真正危险的是 git grep 的 -O，已在上面
}


def _reject_cmd_valued_flags(cmd: str, toks: list[str]) -> None:
    """拦掉"取值是一条命令"的 flag。`--f=v` 与 `--f v` 两种写法都比对前缀。"""
    bad = _CMD_VALUED_FLAGS.get(cmd)
    if not bad:
        return
    for t in toks:
        if t.split("=", 1)[0] in bad:
            block(
                f"`{cmd} {t}` 的取值是一条命令 —— 白名单命令自带执行原语，"
                f"与 awk/sed 被移除同理（封写≠封执行）"
            )

# 结构操作符（仅当未被引号包裹、成为独立 token 时才命中）
_OPERATORS = {
    "&", "&&", ";", ";;", "||", ">", ">>", "<", "<<", "<<<",
    ">|", "&>", "&>>", "|&", ">&", "<&",
}
_REDIRECTS = {">", ">>", "&>", "&>>", ">|"}
_NULL_SINKS = {"/dev/null", "nul", "NUL", "/dev/zero"}

# 这些 token 内含命令替换；单引号包裹则是字面量，否则 bash 会执行
_SUBST_MARKERS = ("$(", "`", "${")


def eprint(msg: str) -> None:
    print(msg, file=sys.stderr)


def block(reason: str) -> None:
    eprint(f"[{HOOK_NAME}] BLOCK: {reason}")
    eprint(
        f"[{HOOK_NAME}] 评审方为只读会话（best-effort 闸）。只允许白名单只读命令；"
        f"结构操作符（& && ; | 重定向 命令替换）在引号外一律拦。"
    )
    eprint(
        f"[{HOOK_NAME}] 提示：命令替换/反引号请用**单引号**包裹才算字面量"
        f"（双引号内 bash 仍会执行）；丢弃输出可用 `2>/dev/null`。"
        f"确属正当只读需求被误伤 → 让人把该命令加进 _ALLOWED_CMDS，不要绕过。"
    )
    sys.exit(2)


def allow() -> None:
    sys.exit(0)


def check_skip() -> bool:
    if os.environ.get("CLAUDE_SKIP_HOOKS") == "1":
        eprint(f"[{HOOK_NAME}] skipped via CLAUDE_SKIP_HOOKS=1")
        return True
    if os.environ.get("CLAUDE_SKIP_HOOK") == HOOK_NAME:
        eprint(f"[{HOOK_NAME}] skipped via CLAUDE_SKIP_HOOK={HOOK_NAME}")
        return True
    return False


def _tokenize(cmd: str) -> list[str]:
    """非 posix + punctuation_chars 分词。

    关键性质（v2 的地基）：`posix=False` 保留引号字符，`punctuation_chars=True`
    把 `();<>|&` 切成独立 token。于是"引号内的 `>`"与"真重定向的 `>`"可区分：
      `grep "a > b" f`  -> ['grep', '"a > b"', 'f']      （`>` 在 token 内）
      `echo a > b`      -> ['echo', 'a', '>', 'b']       （`>` 独立 token）
    """
    lx = shlex.shlex(cmd, posix=False, punctuation_chars=True)
    lx.whitespace_split = True
    return list(lx)


def _is_single_quoted(tok: str) -> bool:
    return len(tok) >= 2 and tok[0] == "'" and tok[-1] == "'"


def _unquote(tok: str) -> str:
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'":
        return tok[1:-1]
    return tok


def _check_substitution(toks: list[str]) -> None:
    for i, tok in enumerate(toks):
        if tok == "$" and i + 1 < len(toks) and toks[i + 1] == "(":
            block("检出命令替换 `$(`")
        if _is_single_quoted(tok):
            continue  # 单引号内是字面量，bash 不展开
        for m in _SUBST_MARKERS:
            if m in tok:
                block(
                    f"检出命令替换/参数展开 `{m}`（在 {tok!r} 中，未被单引号包裹）"
                )


def _split_segments(toks: list[str]) -> list[list[str]]:
    """按独立 `|` token 切段；顺便拦掉所有其他结构操作符。"""
    segs: list[list[str]] = [[]]
    i = 0
    while i < len(toks):
        tok = toks[i]
        if tok == "|":
            segs.append([])
            i += 1
            continue
        if tok in _OPERATORS:
            if tok in _REDIRECTS and i + 1 < len(toks) and _unquote(toks[i + 1]) in _NULL_SINKS:
                i += 2  # `2>/dev/null` 类：纯丢弃，放行
                continue
            block(f"检出结构操作符 `{tok}`（引号外）")
        segs[-1].append(tok)
        i += 1
    return [s for s in segs if s]


def _check_git(toks: list[str]) -> None:
    # 跳过全局选项（含吃值的），定位子命令
    i = 1
    while i < len(toks):
        t = toks[i]
        if t in _GIT_GLOBAL_VALUED:
            i += 2
            continue
        if t.startswith("--") and "=" in t:
            i += 1
            continue
        if t.startswith("-"):
            i += 1
            continue
        break
    if i >= len(toks):
        # ⚠️ 这里**必须 return，不能 allow()**。allow() 是 sys.exit(0)，会在
        # main() 的分段循环第一段就退出整个进程 → 管道后面所有段从未被检查。
        # 实测后果（第 2 轮评审 C1）：`git --version | whoami` 输出 Admin，
        # 整条白名单失效。与第 1 轮 X1/X2 同一类：**一个 token 级 accept
        # 短路掉整条检查**。任何 `_check_*` 函数里都不要再出现 allow()。
        return  # 裸 `git` / `git --version`
    sub = toks[i]
    rest = toks[i + 1 :]

    bad = [t for t in rest if t.split("=", 1)[0] in _GIT_BAD_FLAGS]
    if bad:
        block(f"`git {sub}` 带写能力 flag {bad}")

    if sub in _GIT_LIST_ONLY:
        positionals = [t for t in rest if not t.startswith("-")]
        if positionals:
            block(
                f"`git {sub}` 只允许裸列出形式；带位置参数 {positionals} 即为写操作"
            )
        return
    if sub not in _GIT_READ_WITH_ARGS:
        block(f"`git {sub}` 不在只读子命令白名单内")


def _check_segment(seg: list[str]) -> None:
    if not seg:
        block("管道中出现空段")
    raw0 = _unquote(seg[0])
    cmd = re.sub(r"\.(exe|cmd|bat)$", "", os.path.basename(raw0), flags=re.IGNORECASE)

    if cmd not in _ALLOWED_CMDS:
        block(f"命令 `{cmd}` 不在只读白名单内（段: {' '.join(seg)!r}）")

    args = seg[1:]
    _reject_cmd_valued_flags(cmd, args)

    if cmd == "git":
        _check_git([seg[0]] + args)
        return

    if cmd == "find":
        for t in args:
            if t in ("-delete", "-exec", "-execdir", "-ok", "-okdir",
                     "-fprint", "-fprint0", "-fprintf", "-fls"):
                block(f"`find {t}` 可写或可执行任意命令")
        return

    if cmd == "sort":
        for t in args:
            if t == "-o" or t.startswith("--output"):
                block("`sort -o/--output` 写文件")
        return

    if cmd == "uniq":
        positionals = [t for t in args if not t.startswith("-")]
        if len(positionals) >= 2:
            block("`uniq IN OUT` 第二位置参数即输出文件")
        return

    if cmd == "file":
        if "-C" in args:
            block("`file -C` 会写 magic 缓存文件")
        return


def main() -> None:
    if check_skip():
        allow()

    try:
        raw = sys.stdin.buffer.read().decode("utf-8")
    except UnicodeDecodeError as e:
        block(f"stdin 非 UTF-8: {e}")  # fail-SAFE：读不懂就拦
    if not raw.strip():
        allow()

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as e:
        block(f"stdin JSON 非法: {e}")

    if payload.get("tool_name") != "Bash":
        allow()

    command = (payload.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or not command.strip():
        allow()
    if "\n" in command.strip():
        block("多行命令（无法逐段保证只读）")

    try:
        toks = _tokenize(command)
    except ValueError as e:
        block(f"命令无法安全分词（引号不配对？）: {e}")
    if not toks:
        allow()

    _check_substitution(toks)
    for seg in _split_segments(toks):
        _check_segment(seg)
    allow()


if __name__ == "__main__":
    main()
