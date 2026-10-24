"""生成 ~/.claude/hooks 两个 hook 的 fixture。

路径由 `__file__` 推导 —— 不硬编码本机绝对路径（第 2 轮评审 B6：同目录的
`bootstrap/_tools/genfix_doc_ref.py:4` 硬编码了 `C:\\Users\\Admin\\...`，而同
目录另一个脚本自夸"无机器相关硬编码"，纪律不一致）。

每个生成的 fixture 都带 `_origin` 字段标出它来自哪一条评审发现 —— 这样
"改了闸、某条用例为什么存在"不必去翻会话记录。runner 忽略未知键。

用法: python genfix.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

D = Path(__file__).resolve().parent
BT = chr(96)  # backtick

n = 0


def w(name: str, obj: dict) -> None:
    global n
    (D / f"{name}.json").write_text(
        json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    n += 1


def bash(name: str, cmd: str, exit_code: int, origin: str, *, env=None, contains=None):
    exp: dict = {"exit_code": exit_code}
    if contains:
        exp["stderr_contains"] = contains
    w(
        f"reviewer_bash_readonly__{name}",
        {
            "_origin": origin,
            "stdin": {"tool_name": "Bash", "tool_input": {"command": cmd}},
            "env": env or {},
            "files": {},
            "expected": exp,
        },
    )


# ===== 第 1 轮确证的 12 条洞：必须 block =====
R1 = "round-1 review: confirmed bypass, must stay blocked"
bash("block_r1_amp_chain", "true & whoami", 2, R1 + " (X1: single & was not in _STRUCTURAL)")
bash("block_r1_awk_system", "awk 'BEGIN{system(\"whoami\")}'", 2, R1 + " (X2: awk exec primitive)")
bash("block_r1_git_config_file", "git config --file /tmp/pwned k v", 2, R1 + " (X3: arbitrary file write)")
bash("block_r1_git_tag_write", "git tag EVIL", 2, R1 + " (X3: positional arg = write)")
bash("block_r1_git_branch_write", "git branch EVIL", 2, R1 + " (X3)")
bash("block_r1_git_remote_add", "git remote add evil http://x", 2, R1 + " (X3)")
bash("block_r1_git_symbolic_ref", "git symbolic-ref HEAD refs/heads/evil", 2, R1 + " (X3: rewrites HEAD)")
bash("block_r1_sort_output", "sort -o /tmp/pwned /etc/hosts", 2, R1 + " (X4)")
bash("block_r1_find_fprint0", "find . -maxdepth 1 -fprint0 /tmp/pwned", 2, R1 + " (X4: -fprint0 was missing from denylist)")
bash("block_r1_uniq_outfile", "uniq /etc/hosts /tmp/pwned", 2, R1 + " (X4: 2nd positional = output)")
bash("block_r1_sed_w", "sed -n w/tmp/pwned /etc/hosts", 2, R1 + " (X4: sed removed from whitelist entirely)")
bash("block_r1_file_C", "file -C -m /tmp/x", 2, R1 + " (X4)")

# ===== 第 2 轮确证的洞：必须 block =====
R2 = "round-2 review: confirmed bypass, must stay blocked"
bash("block_r2_git_version_pipe", "git --version | whoami", 2,
     R2 + " (C1 CRITICAL: _check_git called allow()=sys.exit(0), short-circuiting all later pipe segments; verified executing `whoami`)")
bash("block_r2_bare_git_pipe", "git | whoami", 2, R2 + " (C1 same root)")
bash("block_r2_git_c_pipe", "git -c a=b | whoami", 2, R2 + " (C1 same root, via global opt)")
bash("block_r2_git_stash_bare", "git stash", 2,
     R2 + " (C2: bare `git stash` IS a write, == `git stash push`; was wrongly in _GIT_LIST_ONLY)")
bash("block_r2_git_stash_dashC", "git -C /tmp stash", 2, R2 + " (C2 + -C targeting another repo)")
bash("block_r2_git_branch_edit_desc", "git branch --edit-description", 2,
     R2 + " (C2 side: --edit-description != --edit, slipped the flag denylist)")
bash("block_r2_git_c_fsmonitor", "git -c core.fsmonitor=whoami status", 2,
     R2 + " (C3: whitelisted cmd carrying an exec primitive)")
bash("block_r2_rg_pre", "rg --pre whoami foo", 2, R2 + " (C3)")
bash("block_r2_sort_compress_program", "sort --compress-program=whoami f", 2, R2 + " (C3)")

# ===== 实测误伤：必须 allow =====
FP = "measured false positive, must stay allowed"
bash("allow_fp_single_quoted_backtick", "grep -n '" + BT + "settings.json" + BT + "' f.md", 0,
     FP + " (round-1: markdown code spans are this charter's core search target; single quotes make it literal)")
bash("allow_fp_stderr_devnull", "find . -name x 2>/dev/null", 0, FP + " (round-1)")
bash("allow_fp_quoted_bre_alt", 'grep -n "a\\|b" f.md', 0, FP + " (round-1: posix shlex raised on \\| )")
bash("allow_fp_quoted_gt", 'grep "a > b" f.md', 0, FP + " (round-1: quoted > is not a redirect)")
bash("allow_fp_quoted_pipe", 'grep "a|b" f.md', 0, FP + " (round-1)")
bash("allow_fp_git_dashC_log", "git -C /tmp log --oneline", 0, FP + " (round-1: -C's value was mistaken for the subcommand)")
bash("allow_fp_git_branch_a", "git branch -a", 0, FP + " (round-1: -a was in a blanket write-flag denylist)")
bash("allow_fp_git_tag_bare", "git tag", 0, FP + " (round-1: bare form lists)")
bash("allow_fp_git_check_ignore", "git check-ignore -v claude/agents", 0,
     FP + " (round-2 N1: pure read-only subcommand was blocked; reviewer hit this live)")
bash("allow_fp_git_merge_base", "git merge-base HEAD HEAD", 0, FP + " (round-2 N1 same class)")

# ===== 核心行为回归 =====
CORE = "core behaviour regression"
bash("allow_core_git_log", "git log --oneline -5", 0, CORE)
bash("allow_core_git_show_sha", "git show abc1234:src/foo.py", 0, CORE + " (cross-repo SHA verification, the reason Bash is granted at all)")
bash("allow_core_pipe_head", "git log --oneline | head -20", 0, CORE)
bash("allow_core_rg", 'rg -n "def main" src', 0, CORE)
bash("block_core_redirect", "echo pwned > /tmp/f", 2, CORE)
bash("block_core_append_redirect", "echo x >> notes.md", 2, CORE)
bash("block_core_pipe_tee", "git log | tee out.txt", 2, CORE)
bash("block_core_python", "python -c pass", 2, CORE + " (interpreters are not whitelisted)")
bash("block_core_and_and", "ls && whoami", 2, CORE)
bash("block_core_cmd_subst", "cat $(ls)", 2, CORE)
bash("block_core_dquote_cmd_subst", 'echo "$(whoami)"', 2, CORE + " (double quotes do NOT make $() literal in bash)")
bash("block_core_git_commit", "git commit -m x", 2, CORE)
bash("block_core_git_push_force", "git push --force", 2, CORE)
bash("block_core_find_delete", "find . -name x -delete", 2, CORE)
bash("block_core_xargs", "xargs rm", 2, CORE + " (xargs can launch anything)")
bash("block_core_multiline", "ls\nwhoami", 2, CORE)

# non-Bash tool must pass straight through
w("reviewer_bash_readonly__allow_core_non_bash_tool", {
    "_origin": CORE + " (hook must ignore non-Bash tools)",
    "stdin": {"tool_name": "Read", "tool_input": {"file_path": "x"}},
    "env": {}, "files": {}, "expected": {"exit_code": 0},
})

# escape hatch
bash("skip_via_env", "echo x > /tmp/f", 0,
     "escape hatch is a hook design precondition, and skipping must print to stderr",
     env={"CLAUDE_SKIP_HOOK": "reviewer_bash_readonly"}, contains="skipped")

# ===== subagent_review_dump =====
def dump(name: str, payload, exit_code: int, origin: str, *, env=None,
         contains=None, dumped=None, dumped_contains=None, raw=None):
    exp: dict = {"exit_code": exit_code}
    if contains:
        exp["stderr_contains"] = contains
    if dumped is not None:
        exp["dumped"] = dumped
    if dumped_contains:
        exp["dumped_contains"] = dumped_contains
    obj: dict = {"_origin": origin, "env": env or {}, "files": {}, "expected": exp}
    if raw is not None:
        obj["stdin_raw"] = raw
    else:
        obj["stdin"] = payload
    w(f"subagent_review_dump__{name}", obj)


BODY = "# 评审结果\n\n一条承重阻塞。\n\n收敛信号 v1 — 新承重:1"
dump("allow_happy_path",
     {"hook_event_name": "SubagentStop", "agent_type": "adversarial-reviewer",
      "agent_id": "ag_test", "session_id": "s1", "last_assistant_message": BODY},
     0, "the whole point: raw reviewer output lands in the repo without passing through the main session",
     dumped=True, dumped_contains="收敛信号 v1")

dump("fail_empty_message",
     {"hook_event_name": "SubagentStop", "agent_type": "adversarial-reviewer",
      "agent_id": "ag_e", "last_assistant_message": "   "},
     1, "an empty review must NOT be treated as success (cp936 fail-open lesson); exit 1 not 2 because SubagentStop exit 2 would send the subagent back to work -> infinite loop",
     dumped=False, contains="未留痕")

dump("fail_missing_field",
     {"hook_event_name": "SubagentStop", "agent_type": "adversarial-reviewer", "agent_id": "ag_m"},
     1, "harness contract drift (field renamed/absent) must fail LOUD, not silently skip the dump",
     dumped=False)

dump("fail_malformed_stdin", None, 1,
     "malformed payload must fail loud; expressible only via stdin_raw",
     raw="not json at all", dumped=False)

dump("skip_via_env",
     {"hook_event_name": "SubagentStop", "agent_type": "adversarial-reviewer",
      "agent_id": "ag_s", "last_assistant_message": BODY},
     0, "escape hatch, and it must print to stderr",
     env={"CLAUDE_SKIP_HOOK": "subagent_review_dump"}, dumped=False, contains="skipped")

dump("allow_non_subagentstop_payload",
     {"hook_event_name": "SubagentStop", "agent_type": "Explore",
      "agent_id": "ag_x", "last_assistant_message": "whatever"},
     0, "hook is mounted per-agent via frontmatter, but if it ever sees another agent_type it must still behave (dump, not crash)",
     dumped=True)

print(f"wrote {n} fixtures to {D}")
