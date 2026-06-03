# Tasks: <feature name>

> Reference: spec.md, plan.md

## STATUS / RESUME ANCHOR

<!-- M4: cold-start resume anchor. Hook tdd_tasks_shape requires this section
     non-empty once Implementation Tasks exist. Existence is mechanically
     gated; TRUTHFULNESS (is "next step" real?) is NOT — that stays a
     human/bilateral concern (C2 acknowledged). Keep current every session. -->

- 状态：<not started | in progress | DONE>
- 测试：<cmd + 最近结果>
- 下一步（续点）：<具体下一动作，无对话记忆也能接>
- 已知偏差/债：<指向 DRIFT.md 或 "none">

## Test Cases

<!-- REQUIRED by hook tdd_tasks_shape. Each test case maps to one or more acceptance criteria
     from spec.md. Write these BEFORE Implementation Tasks. Each will become a real test file
     under tests/ that starts red. -->

- [ ] T1: <test description> (covers AC?)
- [ ] T2:

## Implementation Tasks

<!-- Each task should turn at least one test from red → green. Smallest change that works. -->

- [ ] I1:
- [ ] I2:

## Refactor opportunities

<!-- Optional. Only acted on under .tdd_phase=refactor, with all tests green. -->

-

## Definition of Done

- [ ] All `T_` checkboxes ticked
- [ ] All `I_` checkboxes ticked
- [ ] `pre_commit_test_gate` passes (i.e. full test suite green)
- [ ] Each `T_` annotated with `(covers AC?)` linking back to spec.md acceptance criteria
