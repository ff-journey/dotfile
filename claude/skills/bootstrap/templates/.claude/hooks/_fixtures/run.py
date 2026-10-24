"""Run all hook fixtures and report PASS/FAIL.

Usage:
  python _fixtures/run.py            # run all
  python _fixtures/run.py <pattern>  # run fixtures whose name contains <pattern>

Used by skill Step 4 hard-acceptance. Stdlib-only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

FIXTURES_DIR = Path(__file__).parent
HOOKS_DIR = FIXTURES_DIR.parent


def run_fixture(fix_path: Path) -> tuple[bool, str]:
    fix = json.loads(fix_path.read_text(encoding="utf-8"))
    hook_name = fix_path.stem.split("__")[0]
    hook_script = HOOKS_DIR / f"{hook_name}.py"
    if not hook_script.exists():
        return False, f"hook script missing: {hook_script}"

    with tempfile.TemporaryDirectory() as raw:
        td = Path(raw)
        (td / ".claude").mkdir()

        # Pin CLAUDE_PROJECT_DIR to the sandbox: defensive determinism so an
        # ambient value (it bit a reviewer's first run) can't leak in. M2/M3
        # are now STATELESS (date-rule) and don't use it, but pinning keeps
        # any future $CLAUDE_PROJECT_DIR-reading code sandbox-correct. A
        # fixture may still override via fix["env"].
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(td), **fix.get("env", {})}

        # `config`: dict, written via json.dumps (always valid JSON).
        # `config_raw`: str, written verbatim — the ONLY way to express an
        # invalid/adversarial config (json.dumps can never emit a trailing
        # comma). Required to test load_config's fail-safe path. Mutually
        # exclusive with `config`.
        cfg_path = td / ".claude" / "hooks_config.json"
        if "config_raw" in fix:
            cfg_path.write_text(fix["config_raw"], encoding="utf-8")
            env["CLAUDE_HOOKS_CONFIG_PATH"] = str(cfg_path)
        elif "config" in fix:
            cfg_path.write_text(json.dumps(fix["config"]), encoding="utf-8")
            env["CLAUDE_HOOKS_CONFIG_PATH"] = str(cfg_path)

        # `__TODAY__` → today's ISO date, so date-rule fixtures (M2/M3
        # stateless ledger check) stay date-stable instead of hard-coding a
        # date that only passes on one calendar day.
        from datetime import date as _date

        _today = _date.today().isoformat()
        for rel, content in fix.get("files", {}).items():
            p = td / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content.replace("__TODAY__", _today), encoding="utf-8")

        # Rewrite file_path in stdin to absolute if it points to a fixture-provided file.
        stdin_payload = fix["stdin"]
        ti = stdin_payload.get("tool_input", {})
        fp = ti.get("file_path")
        if fp:
            ti["file_path"] = str((td / fp).resolve())

        try:
            result = subprocess.run(
                [sys.executable, str(hook_script)],
                input=json.dumps(stdin_payload),
                capture_output=True,
                text=True, encoding="utf-8", errors="replace",
                env=env,
                cwd=td,
                timeout=60,
            )
        except subprocess.TimeoutExpired:
            return False, "hook timed out (60s)"

    exp = fix["expected"]
    if result.returncode != exp["exit_code"]:
        return False, (
            f"exit {result.returncode} != expected {exp['exit_code']}\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )
    if "stderr_contains" in exp and exp["stderr_contains"] not in result.stderr:
        return False, f"stderr missing {exp['stderr_contains']!r}\nactual stderr: {result.stderr}"
    return True, ""


def main() -> None:
    pattern = sys.argv[1] if len(sys.argv) > 1 else ""
    fixtures = sorted(p for p in FIXTURES_DIR.glob("*.json") if pattern in p.name)
    if not fixtures:
        print(f"no fixtures match {pattern!r}")
        sys.exit(2)

    passed = 0
    failed = 0
    for fix in fixtures:
        ok, msg = run_fixture(fix)
        if ok:
            print(f"PASS  {fix.name}")
            passed += 1
        else:
            print(f"FAIL  {fix.name}")
            for line in msg.splitlines():
                print(f"      {line}")
            failed += 1

    total = passed + failed
    print()
    print(f"{passed}/{total} PASS  ({failed} FAIL)")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
