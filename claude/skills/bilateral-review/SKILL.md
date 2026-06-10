---
name: bilateral-review
description: >-
  把"双边评审怎么编排、留痕、用什么 charter"这套实践固化成可复用包——
  **只保证评审被好好编排且留痕，不保证评得对/语义对**（语义对抗与判断 100% 靠人）。
  Use when 一项重大产物（spec / plan / tasks / CLAUDE.md / 设计想法）刚产出、
  要对它做一轮独立评审：本 skill 生成"裁过的可粘贴 review prompt"+ 评审方
  charter + 收敛/跳过的留痕格式。触发词：双边评审、bilateral review、评审一轮、
  review round、起评审、压一轮。依赖 bootstrap 机械层（REVIEW.md / M3）；
  缺则降级为仅给模板、声明无强制留痕、不伪装有闸。
---

# bilateral-review（P01 流程产物 skill）

> **诚实定位（零上下文一眼可见，AC5）**：本 skill 打包的是 **conduct 层**——
> 怎么编排一轮、用什么对抗性 charter、怎么裁上下文、怎么记收敛/跳过。它
> **不保证语义正确**：评审方发现对不对、产物意图对不对，仍靠人的对抗与判断
> （spec Non-goal / C2）。机关越像严谨越易被照搬外形——别把"流程跑了"当
> "评对了"。

## 何时调用

- 主：人每轮显式调用本 skill（人控节奏与三门：继续 / 终止 / 跳过）。
- 辅（被动提醒，**不自动执行**）：执行方刚产出 `spec/plan/tasks/CLAUDE.md`
  时，**文本提醒一句**"该起一轮双边评审了"——**不自动 spawn 评审会话、不自动
  跑、不自动收敛**。人不调用则不评。

## 单一入口的两个可辨动作（非静默自推）

本 skill 是单一入口；其下两个动作是**两个不对称审计事件，人须明述是哪个**，
不得由上下文静默自推：

1. **发起一轮**：生成 review prompt（无账本后果）。
2. **记录收敛 / 记录跳过(waive)**：产 `REVIEW.md` append 行。
   - 收敛 = reviewed 行；跳过 = WAIVE 行，走 `templates/skip-waive.md` 固定格式。
   - **格式来源不对称（如实标，非缺陷）**：WAIVE 行格式由本包
     `templates/skip-waive.md` 自含定义；**reviewed 行格式不在本包**——它
     沿用根 `REVIEW.md` 前言的 `Format:` 行（`<YYYY-MM-DD> <…> — reviewed:
     <outcome>`，须含当日日期满足 M3）。这是单向依赖 bootstrap 产物的必然
     （指针不复制，合 recipe 原则）；降级环境无该前言时 converge 本就无强制
     留痕故 moot。此不对称如实记，不假装本包自含。
   - **误判风险点名（cp936 类）**：若把"记录 waive"误当"发起一轮"→ 那条
     本应可见可审计的 waive 行**静默不写**，其缺席无人可见（结构同
     `_lib.py` cp936 fail-open）。故二者必须人明述、waive 走固定可辨格式。

## 一轮的结构（v2 执行模型，2026-05-20 起；详 `runtime.md`）

> v2 切边界:**主会话(执行 agent)端到端驱动 + 主会话三门**;`runtime/relay.py`
> 退为纯传输无交互(详 runtime.md What 表);v1 的"用户跑脚本+脚本 stdin 三门"
> 已撤(反射式过设计)。

1. **执行方出产物 → 列"可评审角度"清单**（由产物派生，非死单）。
2. **生成裁过的可粘贴 review prompt**：照 `recipe.md`（两轴 + 三类来源 +
   Open-q 立场规则 + 裁剪声明 + 配方-失效 triage + AC9 边界免责）。
3. **Bash 调度 `runtime/relay.py <slug>`**:prompt 经 stdin 喂(避 argv 上限);
   脚本自动注入 `charter.md`、spawn `claude -p` 中立 cwd(隔离机械保证)、
   把已发 prompt 与回复落 `_workspace/<slug>_review.md` 与 `..._review_res.md`。
4. **读 `_workspace/<slug>_review_res.md` → 执行方逐条 trust-but-verify**:
   承重机械断言先读源码引行再决定接/驳/补,**绝不盲收**;"不把理解外包"。
5. **评审方按 `templates/convergence-signal.md` 自报收敛信号**(skill 不算,
   计数语义不可机械得;执行方不得自报——运动员≠裁判)。
6. **执行方 inline 把"原始评审 + 我的逐条判"呈在主会话** + **`AskUserQuestion`
   结构化三门**:继续 / 终止(收敛) / 跳过(WAIVE)。
7. **主会话留痕**(脚本不沾,因脚本是纯传输不懂账本):
   - 收敛 → 据根 `REVIEW.md` 前言 `Format:` 行 append reviewed 行。
   - 跳过 → 据 `templates/skip-waive.md` 固定格式 append 根 `REVIEW.md` WAIVE
     行 + 复述 tripwire 警示。
   - 评审方"我需要但没拿到" → triage{配方缺陷 | 合法排除 | 真 blocker};
     配方缺陷反推迭代 `recipe.md` 再生成下一版 prompt。
8. **轮结束、用户确认 done** → Bash 调 `runtime/cleanup.py <slug>` 删本 slug
   workspace 中间产物(显式,不自动;中间产物=本轮真审计证据,不可见即丢)。

**决策路由（执行方主动）**：评审方判"真分叉须人决"的范围/产品/价值决定，
执行方**主动拎出交人**，不自决、不埋进产物（What#8 规则类纪律）。

## 依赖检测与降级

调用时执行方先查 bootstrap 机械层是否在：

- `REVIEW.md`（仓库根）**且** `.claude/hooks/review_checkpoint.py` 在
  → **全功能**：收敛/跳过写 REVIEW.md，M3 当日规则强制留痕。
- 任一不在 → **降级**：仍给 charter / recipe / 模板与一轮结构，但输出**显式
  声明**："本环境无强制留痕（REVIEW.md/M3 不在），评审是否真发生靠自觉；
  本 skill 不伪装有闸"。**不静默假装有闸**（AC4；注：此降级声明本身受
  "agent 不照做则静默不出现"所限——cp936 类残留，已显式点名不淡化）。

## 收敛判据（终止门，人决）

某轮评审方自报满足 **0 新承重发现 ∧ 0 新 over-claim ∧ 0 新内部不一致**
→ 执行方**提请收敛**。是否终止由**人**按门定。无该判据则评审无自然终止点
（过度工程棘轮）——本判据 + 人终止门即终点。

## 边界与残留（declare，不 argue-away；C2 人保关切）

> **此清单显式非穷尽**——是"declare-as-found"（发现即记，同 DRIFT/REVIEW
> append-as-found 范式），**不**声称"已列全部残留"（声称穷尽本身即一处
> over-claim-by-omission）。新残留被发现即追加，不视未列为已无。

- **依赖检测=存在性探针 ≠ 契约探针**：本 skill 查 `REVIEW.md`+
  `review_checkpoint.py` **是否存在**，**不**验其契约仍是"无状态当日规则"。
  M3 有重构先例（`review_checkpoint.py` 文件头自陈 "RE-ARCHITECTED option 2,
  prior once-per-session failed 3×"）；若 bootstrap 再改 M3 契约，存在性探针
  结构上探不到 → 会**静默上报"全功能"而语义已变**。单向不变量禁本 skill
  反向 version-pin bootstrap → **不可约**。如实声明，不掩盖。
- **对话/正文轴 washing 不可约**：执行方裁哪些对话论证进正文是承重语义判断；
  探测器结构上探不到"静默漏掉一条未被 surface 的承重反论"。本 skill 抵消
  "运动员选裁判看什么"**仅对仓库耐久/指针轴成立**，对话轴不闭合、不假装闭合。
- **charter ossification**：`version:` bump-on-change 真可机械化（同 M1/M2
  族），本 skill 作范围决定不建该 hook、接受 ossification 债（如实标，
  **非**"机械化即 over-claim"）。
- **AC4 降级声明**本身是 cp936 类静默失效面（见上）。
- ~~**bootstrap 采用缺口**~~ **已闭合（2026-06-10，bootstrap 0.11.0）**：
  bootstrap CLAUDE.md.tmpl 加入 `### Quality review discipline` 节 +
  Step 1 答题问 STRICT/LIGHT/NONE 三档；STRICT 默认/推荐项明文指本 skill
  名 `bilateral-review`（skill-agnostic 散文写法 + 具名推荐，保 skill
  独立性同时让 cold-start 会话强读到绑定）；纪律降档（STRICT→LIGHT 或
  →NONE）走 CLAUDE.md 编辑路径 = M3 触发 = REVIEW.md 今日行必含
  `discipline change` rationale，把降档变成可审计行为。**bootstrap-only
  用户结构性看到本 skill 名**为推荐项；未装本 skill 时 STRICT 自动降级
  到 LIGHT 通用原则（手工执行）。xfoot dogfood 第 3 次反馈回路兑现
  （0.10.1 / 0.10.2 / 0.11.0）。

> 以上残留**不是缺陷、是如实声明的不可约边界**。把它们藏起来才是缺陷。
