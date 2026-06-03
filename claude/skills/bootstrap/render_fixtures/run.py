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
        text=True,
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

    cfg_raw = (proj / ".claude/hooks_config.json").read_text(encoding="utf-8")
    try:
        cfg = json.loads(cfg_raw)
        ok_cfg = all(
            k in cfg
            for k in (
                "test_cmd",
                "src_pattern",
                "test_pattern",
                "tdd_exempt_patterns",
                "format_extensions",
            )
        )
    except json.JSONDecodeError:
        ok_cfg = False
    check(ok_cfg, "hooks_config.json valid JSON + required keys")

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
        text=True,
    )
    check(r2.returncode != 0, "non-empty target refused (exit != 0)")

    # 7. rendered project's own fixtures pass (end-to-end)
    rf = proj / ".claude/hooks/_fixtures/run.py"
    r3 = subprocess.run([sys.executable, str(rf)], capture_output=True, text=True, cwd=proj)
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
        text=True,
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
        text=True,
        cwd=str(tmp),  # OUTSIDE proj — cwd walk-up would fail to find proj/.claude
        env=env10,
    )
    check(
        r10.returncode == 2 and "DRIFT.md" in r10.stderr,
        f"find_project_root honors $CLAUDE_PROJECT_DIR from outside-proj cwd "
        f"(exit={r10.returncode}, stderr_tail={r10.stderr.strip().splitlines()[-1:]})",
    )

    shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILS:
        print(f"{len(FAILS)} FAIL")
        sys.exit(1)
    print("render_fixtures: ALL PASS")


if __name__ == "__main__":
    main()
