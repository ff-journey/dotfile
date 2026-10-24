# TDD workflow

Imperative reference. Read when working on this project. Hook `tdd_red_first` enforces parts of this; the rest is on you.

## The cycle

1. **Red.** Write or extend `tests/test_<module>.py` to fail for the behavior you're about to build. Run only that test. Verify it fails with a meaningful message.
2. **Green.** Touch `src/<module>.py` (per src↔test mapping) to pass the test. Smallest change that works.
3. **Refactor.** With tests green, improve structure. No behavior change.

## Phase file: `.tdd_phase`

Single-line file at project root. Values: `red` (default if missing) or `refactor`.

State transitions:

- New feature / new test case → ensure `red` (or delete the file)
- All tests green, ready to clean up → `echo refactor > .tdd_phase`
- Done refactoring → `echo red > .tdd_phase` (or delete)

## What `tdd_red_first` does

Reads `.tdd_phase` on every Edit/Write touching `src/**`:

| Phase | Tests state | Hook |
|---|---|---|
| red | all pass | BLOCK — write a failing test first |
| red | at least one fail | ALLOW — you're working toward green |
| refactor | all pass | ALLOW — cleaning up green code |
| refactor | any fail | BLOCK — refactor must not break green |

Test files themselves are always allowed (writing tests is never blocked by 5b).

## What `tdd_tasks_shape` does

Reads any `specs/**/tasks.md` after edits. Requires:

- If `## Implementation Tasks` exists and is non-empty, `## Test Cases` must also exist and be non-empty.
- During `.tdd_phase=refactor`, edits to tasks.md emit a warn (refactor shouldn't reshape the plan).

## src ↔ test mapping

From `.claude/hooks_config.json`:

- `src_pattern: src/{module}.py`
- `test_pattern: tests/test_{module}.py`

Examples:

- `src/<module>.py` ↔ `tests/test_<module>.py`
- `src/<pkg>/<module>.py` ↔ `tests/test_<pkg>/<module>.py`

## TDD exemption (`tdd_exempt_patterns`)

Some modules have no behavior to test-first: exception classes (`errors`),
string constants (`prompts`). Listing them in `tdd_exempt_patterns` skips the
red-green ritual for `tdd_red_first`.

Rules:

- **Exemption = skip the red-green *ritual*, NOT skip *testing*.** Exempt
  modules still get covered indirectly via other modules' tests.
- Use **exact** patterns (`errors`), not broad globs (`*_types`,
  `constants*`) — broad globs erode the discipline.
- An exempt module that later gains real behavior does NOT auto-un-exempt.
  Removing it from the list is a manual, deliberate act.

## Escape vs phase

- `CLAUDE_SKIP_HOOK=tdd_red_first` is an **emergency escape** — only when the hook misfires.
- `.tdd_phase=refactor` is the **normal channel** for refactor mode.

Reaching for the escape during normal refactor is a smell. Set the phase file instead.

## Don'ts

- Don't write production code without a paired failing test.
- Don't add new test cases during refactor — that's a red-phase activity.
- Don't bypass `tdd_red_first` to "save time" — TDD's value is in the discipline, not the test count.
