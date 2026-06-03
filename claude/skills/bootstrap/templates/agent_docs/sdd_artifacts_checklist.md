# SDD 中间产物验收 checklist

每完成一个 feature（spec → plan → tasks → implement → close 全流程走完）
对一次此清单。前 3 类 hook 已经强制（A/B/C），列出来是供冷启动 / 跨会话的
人眼复核 anchor；D/E 是 hook 暂未覆盖的部分，**必须**人眼过。

> 「产物」= `specs/NNN-<name>/{spec,plan,tasks,RECONCILED}.md` +
> `DRIFT.md` + `REVIEW.md` + 因实现产生的 src/test 变更
> 以及 CLAUDE.md `## Module Map` / `## Architecture` / `## Domain Glossary` 的增量。

## A. 路径锚定（系统级 skill 部署后新增重点）

- [ ] 所有 SDD 文件落在 `$CLAUDE_PROJECT_DIR/specs/NNN-<name>/` 与
  `$CLAUDE_PROJECT_DIR/{DRIFT.md,REVIEW.md}`；无文件因 Bash cwd 漂移
  落到隔壁项目或子目录
- [ ] CLAUDE.md 里所有 `@import` 路径仍正确（基于 CLAUDE.md 自身位置解析，
  不应依赖 cwd）

## B. 结构完整（M1 / 5a / spec_close_gate 已机械强制，复核为防 escape 后遗留）

- [ ] `tasks.md` 含四节：
  - `## STATUS / RESUME ANCHOR`（M4，冷启动续点）
  - `## Test Cases`（5a）
  - `## Implementation Tasks`
  - `## Definition of Done`
- [ ] 每个 `T_` 标注 AC 覆盖（`covers ACx`）
- [ ] `RECONCILED.md` 5 节全非空（plan↔code / CLAUDE.md promotion /
  code-comment knowledge / live↔template / scope-limit ack）
- [ ] RECONCILED.md **逐条列出事实**，无「其余抽查一致」类总括句（0.8.2 教训）

## C. 跨文件双射（M1 已机械强制，复核）

- [ ] CLAUDE.md `## Module Map` ↔ `src/` 双射无漂移（M1 拦）
- [ ] CLAUDE.md Hooks 表行数 == `.claude/hooks/*.py` 数 == `settings.json`
  注册数（M1 内部 `_hooks_parity` 拦）
- [ ] tasks.md DoD 全勾后 RECONCILED.md 存在且 5 节非空（spec_close_gate 拦）

## D. 账本时效（M2 / M3 无状态日期规则；hook 仅验「记录了」不验「正确」）

- [ ] 本 feature 期间每个改 `src/` 的日子，`DRIFT.md` 都有对应当日日期行
- [ ] 本 feature 期间每个改 `CLAUDE.md` / `plan.md` 的日子，`REVIEW.md` 都有
  对应当日 review/WAIVE 行
- [ ] DRIFT.md / REVIEW.md 的「impact: none」/「waive」**真的**经过判断（人审），
  不是为绕闸而写

## E. 卫生与边界

- [ ] `.gitignore` 含 `.tdd_phase`、`.claude/.hook_cache/`、`.claude/.session_diag.log`
- [ ] `.tdd_phase` 已切回 `red`（feature 完，准备下一个）
- [ ] 没有为本 feature 临时引入但未清理的 escape hatch（`CLAUDE_SKIP_HOOK=*`
  在 shell history 里只应为短暂调试存在）
- [ ] CLAUDE.md 改动符合 200 行预算；超出已 extract 进 `agent_docs/` 并 @-import

## 诚实声明

此清单**机械可验证的部分已下沉为 hook**（A/B/C）；D/E 包含**语义判断**，
hook 无法机械化（hook 只能验「有日期行」不能验「impact: none 是真」）。
这一区分是 C2 诚实尺度原则——人审仍是最后一道闸，bilateral review 不可省。
