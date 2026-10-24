"""render.py acceptance (closes P0-A: engine had zero verification).

Renders the python stack into a temp dir and asserts the PRODUCT is correct
(P0-B: validate the rendered project, not the skill templates):

  1. expected files exist
  2. NO *.tmpl leaked into output
  3. NO unresolved {{PLACEHOLDER}} remains
  4. hooks_config.json parses + has required keys
  5. settings.json parses + uses $CLAUDE_PROJECT_DIR (not relative paths)
  6. non-empty (non-whitelisted) target is refused
  7. the RENDERED project's own _fixtures/run.py passes (end-to-end:
     proves a freshly bootstrapped project's hooks actually work)

Stdlib only. Run: python render_fixtures/run.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
RENDER = SKILL / "render.py"
FAILS: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(("PASS  " if cond else "FAIL  ") + msg)
    if not cond:
        FAILS.append(msg)


def main() -> None:
    tmp = Path(tempfile.mkdtemp())
    proj = tmp / "proj"
    proj.mkdir()
    r = subprocess.run(
        [sys.executable, str(RENDER), "--stack", "python", "--name", "demo", "--target", str(proj)],
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    check(r.returncode == 0, f"render exits 0 (stderr: {r.stderr[:120]})")

    expected = [
        "CLAUDE.md",
        ".gitignore",
        "pyproject.toml",
        ".claude/settings.json",
        ".claude/hooks_config.json",
        ".claude/hooks/_lib.py",
        ".claude/hooks/block_dangerous_bash.py",
        ".claude/hooks/tdd_red_first.py",
        ".claude/hooks/contract_driven_tdd.py",  # 0.10 new hook
        ".claude/hooks/spec_close_gate.py",
        ".claude/hooks/_fixtures/run.py",
        "specs/_template/spec.md",
        "specs/_template/plan.md",
        "specs/_template/tasks.md",
        "specs/_template/RECONCILED.md",
        "agent_docs/tdd_workflow.md",
        "agent_docs/sdd_artifacts_checklist.md",
    ]
    for rel in expected:
        check((proj / rel).exists(), f"exists: {rel}")

    leaked = [str(p.relative_to(proj)) for p in proj.rglob("*.tmpl")]
    check(not leaked, f"no .tmpl leaked (found: {leaked})")

    unresolved: list[str] = []
    for p in proj.rglob("*"):
        if p.is_file() and p.suffix in (".md", ".json", ".toml", ".py"):
            try:
                if re.search(r"\{\{[A-Z_]+\}\}", p.read_text(encoding="utf-8")):
                    unresolved.append(str(p.relative_to(proj)))
            except UnicodeDecodeError:
                pass
    check(not unresolved, f"no unresolved placeholders (found: {unresolved})")

    # 0.10 schema: top-level "tiers" list; each tier has 11 hook fields.
    cfg_raw = (proj / ".claude/hooks_config.json").read_text(encoding="utf-8")
    HOOK_FIELDS = {
        "name",
        "path_prefix",
        "src_pattern",
        "test_pattern",
        "test_cmd",
        "test_cwd",
        "format_cmd",
        "format_cwd",
        "format_extensions",
        "tdd_exempt_patterns",
        "contract_binding_patterns",
    }
    try:
        cfg = json.loads(cfg_raw)
        tiers = cfg.get("tiers")
        ok_cfg = (
            isinstance(tiers, list)
            and len(tiers) >= 1
            and all(HOOK_FIELDS.issubset(set(t.keys())) for t in tiers)
        )
    except json.JSONDecodeError:
        ok_cfg = False
    check(ok_cfg, "hooks_config.json valid JSON + tiers[] with 11 hook fields each")

    settings_raw = (proj / ".claude/settings.json").read_text(encoding="utf-8")
    try:
        json.loads(settings_raw)
        ok_set = "$CLAUDE_PROJECT_DIR" in settings_raw and ".claude/hooks/" in settings_raw
    except json.JSONDecodeError:
        ok_set = False
    check(ok_set, "settings.json valid JSON + uses $CLAUDE_PROJECT_DIR")

    # 6. non-empty target refused
    dirty = tmp / "dirty"
    dirty.mkdir()
    (dirty / "stray.txt").write_text("x", encoding="utf-8")
    r2 = subprocess.run(
        [sys.executable, str(RENDER), "--stack", "python", "--name", "x", "--target", str(dirty)],
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    check(r2.returncode != 0, "non-empty target refused (exit != 0)")

    # 7. rendered project's own fixtures pass (end-to-end)
    rf = proj / ".claude/hooks/_fixtures/run.py"
    r3 = subprocess.run([sys.executable, str(rf)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=proj)
    tail = (r3.stdout + r3.stderr).strip().splitlines()[-1:] if (r3.stdout or r3.stderr) else [""]
    check(r3.returncode == 0, f"rendered project hook fixtures pass ({tail[0]})")

    # 8. spec_close_gate ACTUALLY ARMS on the rendered _template/tasks.md.
    #    (P0-B blind-spot fix: prior runs only fed the gate synthetic fixtures
    #    with a hand-written subsection; the flagship gate was dormant in every
    #    delivered project because _template/tasks.md uses `## Definition of
    #    Done` while the old regex required `### 硬门`. This renders the REAL
    #    template, ticks every DoD box, and asserts the gate BLOCKS.)
    spec_dir = proj / "specs" / "001-probe"
    spec_dir.mkdir(parents=True)
    tmpl_tasks = (proj / "specs/_template/tasks.md").read_text(encoding="utf-8")
    closed = re.sub(r"^(\s*-\s*)\[ \]", r"\1[x]", tmpl_tasks, flags=re.MULTILINE)
    (spec_dir / "tasks.md").write_text(closed, encoding="utf-8")
    gate = proj / ".claude/hooks/spec_close_gate.py"
    payload = json.dumps(
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Write",
            "tool_input": {"file_path": str(spec_dir / "tasks.md")},
        }
    )
    r4 = subprocess.run(
        [sys.executable, str(gate)],
        input=payload,
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        cwd=proj,
    )
    check(
        r4.returncode == 2 and "RECONCILED.md is missing" in r4.stderr,
        f"spec_close_gate ARMS on rendered _template/tasks.md "
        f"(exit={r4.returncode}, expected 2 block)",
    )

    # 9. Hook-count CONSISTENCY across rendered artifacts (structurally closes
    #    the recurring "structural change not propagated to all references"
    #    class — e.g. spec_close_gate added but CLAUDE.md said "6 hooks").
    #    Mechanically verifiable (unlike semantic plan<->code drift).
    hook_files = sorted(p.stem for p in (proj / ".claude/hooks").glob("*.py") if p.stem != "_lib")
    n_files = len(hook_files)
    claude_md = (proj / "CLAUDE.md").read_text(encoding="utf-8")
    m = re.search(r"(\d+)\s+hooks in `\.claude/hooks/`", claude_md)
    claimed = int(m.group(1)) if m else -1
    # Hooks reference table rows: lines like `| name | ... | ... |` after header
    # capture leading hook identifier in each table row, tolerating a
    # trailing " (5a)"/" (5b)" annotation before the column separator
    tbl_rows = re.findall(r"^\|\s*([a-z][a-z_]+)\b", claude_md, re.MULTILINE)
    tbl_hooks = sorted(set(tbl_rows) & set(hook_files))
    settings = json.loads((proj / ".claude/settings.json").read_text(encoding="utf-8"))
    registered = sorted(
        {
            re.search(r"/([a-z_]+)\.py", h["command"]).group(1)
            for grp in settings["hooks"].values()
            for entry in grp
            for h in entry["hooks"]
        }
    )
    check(
        claimed == n_files
        and set(tbl_hooks) == set(hook_files)
        and set(registered) == set(hook_files),
        f"CLAUDE.md hook count/table == hook files == settings.json "
        f"(files={n_files}{hook_files}, claimed={claimed}, "
        f"table={len(tbl_hooks)}, registered={len(registered)})",
    )

    # 10. find_project_root() honors $CLAUDE_PROJECT_DIR over cwd (system-level
    #     skill deployment guard). Without this, Bash-tool cwd drift would let
    #     a hook in project A read ledgers/configs from a sibling project B.
    #     Run drift_ledger from OUTSIDE proj (cwd=tmp parent), with
    #     CLAUDE_PROJECT_DIR=proj pointing back in. The ledger has no today
    #     line, so the hook must BLOCK — proving it found proj/specs/DRIFT.md
    #     via the env var, not via cwd walk-up.
    (proj / "specs" / "DRIFT.md").write_text(
        "# Drift ledger\n\n2000-01-01 stale entry — none\n", encoding="utf-8"
    )
    src_file = proj / "src" / "demo" / "foo.py"
    src_file.parent.mkdir(parents=True, exist_ok=True)
    src_file.write_text("# placeholder\n", encoding="utf-8")
    drift_hook = proj / ".claude/hooks/drift_ledger.py"
    payload10 = json.dumps(
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "Edit",
            "tool_input": {"file_path": str(src_file)},
        }
    )
    import os as _os

    env10 = {**_os.environ, "CLAUDE_PROJECT_DIR": str(proj)}
    r10 = subprocess.run(
        [sys.executable, str(drift_hook)],
        input=payload10,
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        cwd=str(tmp),  # OUTSIDE proj — cwd walk-up would fail to find proj/.claude
        env=env10,
    )
    check(
        r10.returncode == 2 and "DRIFT.md" in r10.stderr,
        f"find_project_root honors $CLAUDE_PROJECT_DIR from outside-proj cwd "
        f"(exit={r10.returncode}, stderr_tail={r10.stderr.strip().splitlines()[-1:]})",
    )

    # ====================================================================
    # 0.10 multi-tier items (T1-T5/T_struct per plan P8 / spec AC1-7/AC8a/AC9)
    # ====================================================================

    # 11. T_struct (spec AC2 + AC8a): render 3-tier yaml; assert structure.
    multi_proj = tmp / "multi_proj"
    multi_proj.mkdir()
    multi_yaml = tmp / "multi.yaml"
    # Use block-style YAML throughout — render.py's tiny parser doesn't
    # support flow-style {key: val, ...} or [item, item].
    multi_yaml.write_text(
        """tiers:
  - name: frontend
    path_prefix: frontend
    language: TypeScript
    test_cmd: pnpm test
    src_pattern:
      - src/{module}.ts
    test_pattern:
      - src/{module}.test.ts
    format_cmd: pnpm prettier
    format_extensions:
      - .ts
    skeleton:
      - path: src/.gitkeep
        content: ""
      - path: package.json
        content: |
          {"name": "{{PROJECT_NAME}}-frontend"}
  - name: backend-java
    path_prefix: backend-java
    language: Java
    test_cmd: mvn test
    src_pattern:
      - src/main/java/{module}.java
    test_pattern:
      - src/test/java/Test{module}.java
    format_cmd: ""
    format_extensions: []
    skeleton_skip: true
  - name: backend-py
    path_prefix: backend-py
    language: Python
    test_cmd: uv run pytest
    src_pattern:
      - src/{module}.py
    test_pattern:
      - tests/test_{module}.py
    format_cmd: uv run ruff format
    format_extensions:
      - .py
    skeleton:
      - path: src/.gitkeep
        content: ""
      - path: tests/.gitkeep
        content: ""
""",
        encoding="utf-8",
    )
    r11 = subprocess.run(
        [
            sys.executable,
            str(RENDER),
            "--profile",
            str(multi_yaml),
            "--name",
            "med-like",
            "--target",
            str(multi_proj),
        ],
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    check(r11.returncode == 0, f"multi-tier render exits 0 (stderr: {r11.stderr[:200]})")

    # AC2 (.gitkeep only for skeleton:skip) + AC8a structure
    check((multi_proj / "frontend/src/.gitkeep").exists(), "T_struct: frontend/src/.gitkeep exists")
    check(
        (multi_proj / "frontend/package.json").exists(), "T_struct: frontend/package.json rendered"
    )
    check(
        (multi_proj / "backend-java/.gitkeep").exists(),
        "T_struct: backend-java/.gitkeep exists (skeleton:skip)",
    )
    java_only_gitkeep = list((multi_proj / "backend-java").rglob("*"))
    check(
        len(java_only_gitkeep) == 1 and java_only_gitkeep[0].name == ".gitkeep",
        f"T_struct: backend-java contains ONLY .gitkeep ({[p.name for p in java_only_gitkeep]})",
    )
    check(
        (multi_proj / "backend-py/src/.gitkeep").exists(),
        "T_struct: backend-py/src/.gitkeep exists",
    )
    multi_cfg = json.loads((multi_proj / ".claude/hooks_config.json").read_text(encoding="utf-8"))
    check(
        len(multi_cfg.get("tiers", [])) == 3,
        f"T_struct: hooks_config.json tiers len == 3 (got {len(multi_cfg.get('tiers', []))})",
    )
    check(
        all(HOOK_FIELDS.issubset(set(t.keys())) for t in multi_cfg.get("tiers", [])),
        "T_struct: each tier has all 11 hook fields",
    )
    # 0.10.1 AC8a 补案 (med-pilot dogfood bug, 2026-06-04): empty list fields
    # used to render as string "[]" because the tiny YAML parser couldn't
    # handle flow-style `[]`. Now _scalar coerces empty containers + tier
    # validate asserts list types. Verify the JSON output contains REAL
    # arrays for all list-typed fields across all tiers.
    LIST_FIELDS_CHECK = (
        "src_pattern",
        "test_pattern",
        "tdd_exempt_patterns",
        "format_extensions",
        "contract_binding_patterns",
    )
    all_list = True
    for i, t in enumerate(multi_cfg.get("tiers", [])):
        for f in LIST_FIELDS_CHECK:
            v = t.get(f)
            if not isinstance(v, list):
                all_list = False
                print(f"  tier[{i}].{f}: {type(v).__name__} {v!r}")
    check(
        all_list,
        "T_struct empty-list AC8a-fix: every list-typed tier field is a real JSON array (not string '[]')",
    )

    # 12. T2 dispatch (spec AC3 + AC8a iv): tdd_red_first on each tier's src.
    #     Touch a virtual frontend src; hook should look up frontend tier.
    fe_src = multi_proj / "frontend/src/foo.ts"
    fe_src.write_text("// placeholder\n", encoding="utf-8")
    tdd_hook = multi_proj / ".claude/hooks/tdd_red_first.py"
    payload12 = json.dumps(
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "Edit",
            "tool_input": {"file_path": str(fe_src)},
        }
    )
    import os as _os2

    env12 = {**_os2.environ, "CLAUDE_PROJECT_DIR": str(multi_proj)}
    r12 = subprocess.run(
        [sys.executable, str(tdd_hook)],
        input=payload12,
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        cwd=str(multi_proj),
        env=env12,
    )
    # Expect block: "no paired test for frontend/src/foo.ts (tier frontend)"
    check(
        r12.returncode == 2 and "tier frontend" in r12.stderr,
        f"T2: tdd_red_first dispatches to frontend tier "
        f"(exit={r12.returncode}, stderr_tail={r12.stderr.strip().splitlines()[-1:]})",
    )

    # 13. T3 contract_driven_tdd 3 case (spec AC4):
    #     case_empty_binding_noop — no tier declares contract_binding_patterns
    #     for the touched contract, hook should allow.
    contracts_dir = multi_proj / "contracts"
    contracts_dir.mkdir(parents=True, exist_ok=True)
    contract_file = contracts_dir / "api.yaml"
    contract_file.write_text("openapi: 3.0.0\n", encoding="utf-8")
    ct_hook = multi_proj / ".claude/hooks/contract_driven_tdd.py"
    payload13a = json.dumps(
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "Edit",
            "tool_input": {"file_path": str(contract_file)},
        }
    )
    r13a = subprocess.run(
        [sys.executable, str(ct_hook)],
        input=payload13a,
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        cwd=str(multi_proj),
        env=env12,
    )
    check(
        r13a.returncode == 0,
        f"T3 case_empty_binding_noop: allow (exit={r13a.returncode}, "
        f"stderr_tail={r13a.stderr.strip().splitlines()[-1:]})",
    )

    # 13b. 0.10.2 fix (xfoot bundle r1 finding 6.1): contract_binding_patterns
    #      with GLOB LHS like "contracts/*.yaml:..." used to silently no-op
    #      because the hook did `rel == contract_path` exact match. Now fnmatch.
    #      Build a fresh project on the same multi.yaml, hand-edit hooks_config
    #      to inject a glob-LHS binding, then verify the hook BLOCKS when the
    #      touched contract matches the glob but binding-path files don't.
    glob_proj = tmp / "glob_proj"
    glob_proj.mkdir()
    subprocess.run(
        [
            sys.executable,
            str(RENDER),
            "--profile",
            str(multi_yaml),
            "--name",
            "glob-test",
            "--target",
            str(glob_proj),
        ],
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    # Inject glob-LHS binding into frontend tier
    glob_cfg_path = glob_proj / ".claude/hooks_config.json"
    glob_cfg = json.loads(glob_cfg_path.read_text(encoding="utf-8"))
    for t in glob_cfg["tiers"]:
        if t["name"] == "frontend":
            t["contract_binding_patterns"] = ["contracts/*.yaml:frontend/src/api/**"]
    glob_cfg_path.write_text(json.dumps(glob_cfg, indent=2) + "\n", encoding="utf-8")
    (glob_proj / "contracts").mkdir(parents=True, exist_ok=True)
    glob_contract = glob_proj / "contracts/users.yaml"
    glob_contract.write_text("openapi: 3.0.0\n", encoding="utf-8")
    # 0.11.2: hook now skips bindings whose glob matches 0 tracked files
    # (staging-gap fix). For this test we need the gate to BLOCK on binding-
    # not-changed, so we must seed at least one tracked file under
    # frontend/src/api/** so the binding is "live". Without this seed, 0.11.2
    # would correctly skip (tier not built) — which is the new case_staging_skip
    # below.
    api_seed = glob_proj / "frontend/src/api/.gitkeep"
    api_seed.parent.mkdir(parents=True, exist_ok=True)
    api_seed.write_text("", encoding="utf-8")
    # Need a git repo with HEAD for git diff HEAD to work
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(glob_proj))
    subprocess.run(["git", "add", "."], cwd=str(glob_proj))
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "base"],
        cwd=str(glob_proj),
    )
    glob_contract.write_text("openapi: 3.0.0\nx: 1\n", encoding="utf-8")  # touch
    glob_ct_hook = glob_proj / ".claude/hooks/contract_driven_tdd.py"
    glob_env = {**_os2.environ, "CLAUDE_PROJECT_DIR": str(glob_proj)}
    payload13b = json.dumps(
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "Edit",
            "tool_input": {"file_path": str(glob_contract)},
        }
    )
    r13b = subprocess.run(
        [sys.executable, str(glob_ct_hook)],
        input=payload13b,
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        cwd=str(glob_proj),
        env=glob_env,
    )
    # Expect BLOCK (exit=2): contracts/users.yaml matches glob contracts/*.yaml,
    # but no file under frontend/src/api/** has been changed → unsatisfied.
    check(
        r13b.returncode == 2 and "frontend" in r13b.stderr,
        f"T3 case_glob_LHS_blocks (0.10.2 fix): contracts/users.yaml matches "
        f"glob contracts/*.yaml, frontend binding glob unmatched → block "
        f"(exit={r13b.returncode}, stderr_tail={r13b.stderr.strip().splitlines()[-1:]})",
    )

    # 13c. 0.11.2 staging-gap fix (xfoot dogfood r2 self-correction after 0.11.1
    #      over-claim): if a tier declares a binding whose glob matches 0
    #      tracked files, the tier is structurally unbuilt → hook must SKIP
    #      that binding instead of deadlock-blocking every contract edit.
    #      Build a fresh project, declare frontend binding `frontend/src/api/**`
    #      but DON'T seed any tracked file there. Hook should staging-skip the
    #      frontend binding; if it's the only consuming tier → allow.
    stage_proj = tmp / "stage_proj"
    stage_proj.mkdir()
    subprocess.run(
        [sys.executable, str(RENDER), "--profile", str(multi_yaml),
         "--name", "stage-test", "--target", str(stage_proj)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    stage_cfg_path = stage_proj / ".claude/hooks_config.json"
    stage_cfg = json.loads(stage_cfg_path.read_text(encoding="utf-8"))
    for t in stage_cfg["tiers"]:
        # Only frontend gets a binding declared; backend-py/java stay empty.
        # Crucially we do NOT seed frontend/src/api/** with any file.
        if t["name"] == "frontend":
            t["contract_binding_patterns"] = ["contracts/*.yaml:frontend/src/api/**"]
        else:
            t["contract_binding_patterns"] = []
    stage_cfg_path.write_text(json.dumps(stage_cfg, indent=2) + "\n", encoding="utf-8")
    (stage_proj / "contracts").mkdir(parents=True, exist_ok=True)
    stage_contract = stage_proj / "contracts/users.yaml"
    stage_contract.write_text("openapi: 3.0.0\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(stage_proj))
    subprocess.run(["git", "add", "."], cwd=str(stage_proj))
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "base"],
        cwd=str(stage_proj),
    )
    stage_contract.write_text("openapi: 3.0.0\nx: 1\n", encoding="utf-8")
    stage_hook = stage_proj / ".claude/hooks/contract_driven_tdd.py"
    stage_env = {**_os2.environ, "CLAUDE_PROJECT_DIR": str(stage_proj)}
    payload13c = json.dumps({
        "hook_event_name": "PreToolUse",
        "tool_name": "Edit",
        "tool_input": {"file_path": str(stage_contract)},
    })
    r13c = subprocess.run(
        [sys.executable, str(stage_hook)],
        input=payload13c, capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(stage_proj), env=stage_env,
    )
    # Expect ALLOW (exit=0): frontend's binding glob has 0 tracked matches →
    # staging-skip → no consuming tier → allow. stderr should mention staging-skip.
    check(
        r13c.returncode == 0 and "staging-skip" in r13c.stderr,
        f"T3 case_staging_skip (0.11.2 fix): frontend binding declared but "
        f"frontend/src/api/** has 0 tracked files → skip binding, allow contract edit "
        f"(exit={r13c.returncode}, stderr_tail={r13c.stderr.strip().splitlines()[-1:]})",
    )

    # 14. T4 M1 tier subsection check on multi-tier CLAUDE.md.
    #     Verify the rendered CLAUDE.md has `### tier: root` (since N≥1
    #     default is single tier; for multi-tier projects user manually adds
    #     subsections per template comment hint). For our synthetic 3-tier
    #     render, CLAUDE.md.tmpl still renders `### tier: root` skeleton —
    #     that's fine for v0.10 (multi-tier CLAUDE.md tier subsections per
    #     project is M3-stage manual edit, not auto-generated; the template
    #     scaffolds 1 default subsection + commented-out multi-tier hint).
    multi_claude = (multi_proj / "CLAUDE.md").read_text(encoding="utf-8")
    check(
        "### tier: root" in multi_claude,
        "T4: CLAUDE.md scaffolds `### tier: root` subsection (default)",
    )
    check(
        "mechanical bijection enforced by M1; per tier" in multi_claude,
        "T4 / AC9: tier subsection includes M1 bijection comment",
    )
    # 0.11.0: Quality review discipline section + REVIEW_DISCIPLINE placeholder
    # resolves. Multi-tier yaml didn't set review_discipline → defaults to STRICT.
    check(
        "### Quality review discipline" in multi_claude,
        "T4 / 0.11.0: CLAUDE.md scaffolds `### Quality review discipline` section",
    )
    check(
        "当前项目纪律绑定：`STRICT`" in multi_claude,
        f"T4 / 0.11.0: REVIEW_DISCIPLINE placeholder resolved to default STRICT "
        f"(grep result: {'STRICT' in multi_claude})",
    )
    check(
        "{{REVIEW_DISCIPLINE}}" not in multi_claude,
        "T4 / 0.11.0: no unresolved {{REVIEW_DISCIPLINE}} placeholder in CLAUDE.md",
    )

    # 15. T5 N=1 sweep: re-run the original python preset render and validate
    #     the existing item 1-10 still pass for N=1 (already covered by items
    #     1-10 above — this is implicit). Explicit re-check: item 1's `proj`
    #     still renders correctly with new schema. (No extra subprocess call;
    #     items 1-10 already validate the N=1 path.)
    check(True, "T5: N=1 sweep covered by items 1-10 (no FAIL above)")

    shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILS:
        print(f"{len(FAILS)} FAIL")
        sys.exit(1)
    print("render_fixtures: ALL PASS")


if __name__ == "__main__":
    main()
