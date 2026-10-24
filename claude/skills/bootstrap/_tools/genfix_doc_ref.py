import json
import pathlib

# 路径由 __file__ 推导（第 2 轮评审 B6：原先硬编码 C:\Users\Admin\... 只能在
# 本机跑，而同目录的 m4_real_corpus_check.py 明文自夸"无机器相关硬编码"，
# 两件同轮产出的制品纪律不一致，且本脚本进了要跨机部署的 dotfile 仓）。
D = pathlib.Path(__file__).resolve().parent.parent / "templates" / ".claude" / "hooks" / "_fixtures"
assert D.is_dir(), f"fixtures dir not found: {D}"
BS = chr(92)  # backslash, built to avoid escaping ambiguity

# render_fixtures scans every rendered .md/.json/.toml/.py for an uppercase
# double-brace pattern to catch "placeholder never substituted". The FP-guard
# fixture must contain a literal template-variable token to prove brace
# exclusion works, which would trip that scanner. Emitting those braces as JSON
# unicode escapes keeps the RAW file clear of the pattern while json.loads still
# hands the hook identical content. Do NOT relax the scanner instead.
_LB = chr(92) + "u007b"
_RB = chr(92) + "u007d"
_ESCAPES = {
    "{{HOOK_RUNNER}}": _LB + _LB + "HOOK_RUNNER" + _RB + _RB,
    "{{X}}": _LB + _LB + "X" + _RB + _RB,
}
_NOTE = (
    "Double braces inside files.* are intentionally written as JSON unicode "
    "escapes (u007b/u007d) rather than literal braces. Reason: this fixture must "
    "contain a literal template-variable token to prove doc_ref_integrity "
    "excludes brace placeholders, but the render acceptance suite scans every "
    "rendered .md/.json/.toml/.py for an uppercase double-brace pattern to catch "
    "'placeholder never substituted'. Escaping keeps the raw file clear of that "
    "pattern while json.loads yields the literal braces the hook sees. Do NOT "
    "relax that scanner to accommodate this file. Unknown fixture keys like this "
    "one are ignored by the fixture runner."
)


def w(name, stdin, files, expected, env=None):
    obj = {"stdin": stdin, "env": env or {}, "files": files, "expected": expected}
    text = json.dumps(obj, indent=2, ensure_ascii=False)
    if any(k in text for k in _ESCAPES):
        obj["_note"] = _NOTE
        text = json.dumps(obj, indent=2, ensure_ascii=False)
        for lit, esc in _ESCAPES.items():
            text = text.replace(lit, esc)
    (D / f"doc_ref_integrity__{name}.json").write_text(text + "\n", encoding="utf-8")
    print("wrote", name)


def PT(fp):
    return {
        "hook_event_name": "PostToolUse",
        "tool_name": "Write",
        "tool_input": {"file_path": fp},
    }


# ---- happy paths -----------------------------------------------------------

w("allow_all_refs_exist", PT("CLAUDE.md"),
  {"CLAUDE.md": "# p\n\nSee `src/app.py` and [plan](specs/_template/plan.md).\nAlso `README.md`.\n",
   "src/app.py": "x = 1\n", "specs/_template/plan.md": "# plan\n", "README.md": "# r\n"},
  {"exit_code": 0})

exclusions = "\n".join([
    "# x", "",
    "- url: <https://example.com/nope.md> and [link](https://a.b/c.md)",
    "- anchor only: [see](#section) and `#frag`",
    "- glob: `specs/**/tasks.md` and `*.py` and `src/[ab].py`",
    "- angle placeholder: `specs/001-<feature>/spec.md` and `<name>.py`",
    "- template var: `{{HOOK_RUNNER}}` and `.claude/hooks/{{X}}.py`",
    "- env: `$CLAUDE_PROJECT_DIR/.claude/hooks/x.py`",
    "- absolute: `/etc/passwd` and `C:/Windows/nope.md` and `~/.claude/nope.md`",
    "- spec placeholder: `specs/NNN-feature/spec.md`",
    "- ellipsis: `src/.../deep.py`",
    "- backslash: `.claude" + BS + "hooks" + BS + "x.py`",
    "- plain words: `allow` `find_project_root` `exit 2`",
    "- dotted attr: `obj.attr` `re.compile`", "",
    "```", "nonexistent/in/fence.md", "also-missing.md", "```", "",
    "~~~", "another/fence/miss.md", "~~~", "",
])
w("allow_excluded_patterns", PT("docs/x.md"), {"docs/x.md": exclusions}, {"exit_code": 0})

w("allow_bare_name_found_elsewhere", PT("CLAUDE.md"),
  {"CLAUDE.md": "# p\n\nShared helpers live in `_lib.py` (stdlib-only).\n",
   ".claude/hooks/_lib.py": "# lib\n"},
  {"exit_code": 0})

w("allow_lineno_citation", PT("REVIEW.md"),
  {"REVIEW.md": "# ledger\n\nverified `src/app.py:42` and `src/app.py:10-20`.\n",
   "src/app.py": "x = 1\n"},
  {"exit_code": 0})

w("allow_non_md_file", PT("src/app.py"),
  {"src/app.py": "# refs `docs/nope.md` in a comment\n"}, {"exit_code": 0})

# v2 / FP class 5: a bare extension token is not a filename. Prose routinely
# says "only `.tmpl` files are substituted" / "`.py` is copied verbatim".
# Mechanically identical to a dotfile name, so bare `.word` is never checked.
# v2 / FP class 6: prose parens truncate the capture -> `CLAUDE.md(.tmpl`.
w("allow_bare_extension_and_parens", PT("SKILL.md"),
  {"SKILL.md": ("# s\n\nOnly `.tmpl` files get substitution; `.py` and `.md` are copied\n"
                "verbatim. Config lives in `CLAUDE.md(.tmpl)` form. Also `.yaml`, `.json`.\n"),
   "templates/x.tmpl": "t\n"},
  {"exit_code": 0})

# v2 / FP class 2+4: first segment absent from this repo => doc is describing
# some OTHER artifact (e.g. a skill documenting the project it generates), or
# the slash is a prose separator. Must not fire.
w("allow_foreign_first_segment", PT("SKILL.md"),
  {"SKILL.md": ("# s\n\nGenerated project gets `src/`, `tests/`, `contracts/X.yaml`,\n"
                "`specs/003-multi-tier/` and docs under `agent_docs/tdd_workflow.md`.\n"
                "Prose separator: `spec/plan/tasks/CLAUDE.md`. Extensions: `.json/.md/.toml`.\n"),
   "templates/CLAUDE.md.tmpl": "# t\n"},
  {"exit_code": 0})

# v2 / FP class 1 regression: a LEADING dot must survive normalization.
# v1 used strip(",.;:") which stripped both ends, turning `.claude/hooks/x.py`
# into `claude/hooks/x.py` -> always missing -> false positive.
w("allow_dot_dir_ref", PT("CLAUDE.md"),
  {"CLAUDE.md": "# p\n\nHooks live in `.claude/hooks/auto_format.py`; ignore via `.gitignore`.\n",
   ".claude/hooks/auto_format.py": "# f\n", ".gitignore": "x\n"},
  {"exit_code": 0})

# v2 / ignore-file escape valve (FP class 3: legitimate cross-artifact ref).
# Mechanically indistinguishable from a typo, hence an explicit auditable list.
w("allow_ignore_file", PT("SKILL.md"),
  {"SKILL.md": "# s\n\nDepends on bootstrap's `_lib.py` and the project root `REVIEW.md`.\n",
   ".doc-ref-ignore": "# legitimate cross-artifact references\n_lib.py\nREVIEW.md\n"},
  {"exit_code": 0})

# ---- must-block paths ------------------------------------------------------

# THE MOTIVATING BUG: bare name that exists nowhere in the repo.
w("block_missing_bare_name", PT("SKILL.md"),
  {"SKILL.md": "# s\n\nv2 execution model (see `runtime.md` for the What table).\n",
   "runtime/relay.py": "# relay\n"},
  {"exit_code": 2, "stderr_contains": "runtime.md"})

# slash path whose first segment DOES exist -> genuinely an intra-repo ref
w("block_missing_slash_path", PT("CLAUDE.md"),
  {"CLAUDE.md": "# p\n\nSee [guide](docs/nope.md).\n", "docs/real.md": "# r\n"},
  {"exit_code": 2, "stderr_contains": "docs/nope.md"})

# v2: dot-dir that exists, file under it that doesn't
w("block_dot_dir_missing", PT("CLAUDE.md"),
  {"CLAUDE.md": "# p\n\nSee `.claude/hooks/nope.py`.\n", ".claude/hooks/real.py": "# r\n"},
  {"exit_code": 2, "stderr_contains": "nope.py"})

# ---- escape hatch ----------------------------------------------------------

w("skip_via_env", PT("CLAUDE.md"),
  {"CLAUDE.md": "# p\n\nSee [guide](docs/nope.md).\n", "docs/real.md": "# r\n"},
  {"exit_code": 0, "stderr_contains": "skipped"},
  env={"CLAUDE_SKIP_HOOK": "doc_ref_integrity"})
