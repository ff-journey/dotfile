# Hook fixtures

Step 4 hard-acceptance fixtures. Each `<hook_name>__<case>.json` is one test case
fed to a hook script via stdin, with a declared expected outcome.

## Fixture schema

```json
{
  "stdin": { /* JSON to write to hook's stdin (Claude Code hook event payload) */ },
  "env":   { "VAR": "value" },
  "config": { "format_cmd": "..." },
  "files":  { "relative/path.py": "file content" },
  "expected": {
    "exit_code": 0,
    "stderr_contains": "optional substring"
  }
}
```

- `stdin` — the JSON document piped to the hook process.
- `env` — extra env vars to set for this invocation (merged on top of inherited env).
- `config` — optional dict; runner writes this to a temp `hooks_config.json` and
  sets `CLAUDE_HOOKS_CONFIG_PATH` to point at it.
- `files` — optional map of relative paths to content; runner creates these in
  the temp project root before invoking the hook (used by TDD hooks that need
  paired test files / tasks.md on disk).
- `expected.exit_code` — required. 0 / 1 / 2.
- `expected.stderr_contains` — optional substring match in stderr.

## Required cases per hook

Every hook must ship at least three fixtures covering:

- `__allow_<scenario>.json` — happy-path input, expect exit 0
- `__block_<scenario>.json` — input that must be blocked, expect exit 2 + stderr msg
- `<hook>__skip_via_env.json` — same as block case but with `CLAUDE_SKIP_HOOK` set,
  expect exit 0 + stderr "skipped"

Skill Step 4 runs every fixture and reports PASS / FAIL; any FAIL means bootstrap
did not complete successfully.

## Naming

`<hook_name>__<case_kind>_<short_description>.json`

Examples:

- `block_dangerous_bash__allow_ls.json`
- `block_dangerous_bash__block_rm_rf.json`
- `block_dangerous_bash__skip_via_env.json`
