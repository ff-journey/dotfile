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

## 一轮的结构（v3 执行模型，2026-10-14 起 —— native subagent）

> **v3 切边界**：评审方不再是 `claude -p` 子进程，而是 Claude Code 的
> **native subagent**，定义在 `~/.claude/agents/adversarial-reviewer.md`
> （真仓 `dotfile/claude/agents/`）。charter 与收敛信号格式已**合并进该定义
> 正文**，不再由脚本运行时注入。
>
> **`runtime/relay.py` 与 `runtime/cleanup.py` 已退役**（见各文件头部退役横幅）。
> v2 用它们换来的那条保证只恢复了一半，差异见下方"保证的边界"。

1. **执行方出产物 → 列"可评审角度"清单**（由产物派生，非死单）。
2. **生成裁过的 review prompt**：照 `recipe.md`（两轴 + 三类来源 + Open-q
   立场规则 + 裁剪声明 + 配方-失效 triage + AC9 边界免责）。charter **不需要
   再手工拼进 prompt** —— 它是 agent 定义的系统提示。
3. **用 Agent 工具 spawn `adversarial-reviewer`**，prompt 作为任务传入。
   - **每轮必须是全新 `Agent` 调用。绝不用 `SendMessage` 续轮，绝不给该 agent
     配 `memory:`。** 冷启是刻意设计：跨轮记忆会偏移 next-token 分布，让评审方
     带着上轮结论的包袱读同一份产物，降低独立重判质量（人决，2026-10-14）。
   - 隔离由定义里的 `omitClaudeMd: true` + `tools` 白名单承担，取代 v2 的
     "中立 cwd + `--add-dir`"。
4. **`SubagentStop` hook 自动落盘**：`~/.claude/hooks/subagent_review_dump.py`
   把评审方的 `last_assistant_message` **原文**写到
   `<项目根>/.claude/.bilateral-review/workspace/<ts>_<agent_type>_<agent_id>.review_res.md`。
   该 hook 由 harness 触发，**不经主会话** —— 这是 v2 那条保证里被保住的一半。
5. **执行方逐条 trust-but-verify**：承重机械断言先读源码引行再决定接/驳/补，
   **绝不盲收**；"不把理解外包"。
6. **评审方自报收敛信号**（格式与判读规则在 agent 定义里；流程不算，计数语义
   不可机械得；执行方不得自报 —— 运动员≠裁判）。
7. **执行方 inline 把"原始评审 + 我的逐条判"呈在主会话**，并**必须引用步骤 4
   那个落盘文件名**（见下"保证的边界"为何这条是必须）+ **`AskUserQuestion`
   结构化三门**：继续 / 终止(收敛) / 跳过(WAIVE)。
8. **主会话留痕**（hook 不沾账本，它只落原文）：
   - 收敛 → 据根 `REVIEW.md` 前言 `Format:` 行 append reviewed 行。
   - 跳过 → 据 `templates/skip-waive.md` 固定格式 append 根 `REVIEW.md` WAIVE
     行 + 复述 tripwire 警示。
   - 评审方"我需要但没拿到" → triage{配方缺陷 | 合法排除 | 真 blocker}；
     配方缺陷反推迭代 `recipe.md` 再生成下一版 prompt。
9. **轮结束** → workspace 里的落盘件是**本轮真审计证据**，默认保留。要清就人
   显式删（不自动 —— 不可见即丢）。

### 保证的边界（v2→v3 丢了什么，必读）

v2 的 relay 路径给的是两半：
- **(a) 完整性** —— 落盘那份是评审方原文，主会话无法中间截流改写
- **(b) 排他性** —— 主会话**只能**读到落盘件；不调脚本就根本没有评审

**v3 只保住 (a)，没保住 (b)。** native subagent 的结果直接返回主会话，主会话
可以照常 spawn 评审方（可见）而预先禁掉落盘（不可见）。已确证的解除路径三条：
往 `~/.claude/settings.json` 的 `env` 加 `CLAUDE_SKIP_HOOKS=1`、改/删
`subagent_review_dump.py`、删 agent 定义里的 `hooks:` 块。

所以落盘 hook 的准确定位是 **tamper-evidence，不是 tamper-proof**。

**步骤 7"必须引用落盘文件名"就是 (b) 丢失后唯一的可见性兜底** —— 文件缺席
即硬停、不许"我转述一下"。⚠️ **这条目前只是本文档的纪律，没有 hook 强制**，
按 bootstrap `SKILL.md:48`"MUST 行为必须落 hook"的标准它是**未落实的 MUST**，
已作范围决定暂不建闸，如实标为残留（见下）。

**决策路由（执行方主动）**：评审方判"真分叉须人决"的范围/产品/价值决定，
执行方**主动拎出交人**，不自决、不埋进产物（What#8 规则类纪律）。

## 依赖检测与降级

调用时执行方先查两层（v3 起从一层变两层）：

**第一层 —— 评审方载体（v3 新增）**

- `~/.claude/agents/adversarial-reviewer.md` 在**且该 agent 类型已注册**
  → 可起轮。注意 **新建 `~/.claude/agents/` 目录需重启会话才被扫到**。
- `~/.claude/hooks/subagent_review_dump.py` 与 `reviewer_bash_readonly.py` 在
  → 落盘与只读闸可用。
- 任一不在 → **降级**：仍可起轮（prompt 配方与 charter 独立于载体），但输出
  **显式声明**缺哪一件、后果是什么（无落盘 = 无原文证据；无只读闸 = 评审方
  能改它正在评审的仓）。**不静默假装有闸。**

**第二层 —— bootstrap 账本机械层**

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
- **charter ossification**：`charterVersion:` bump-on-change 真可机械化（同
  M1/M2 族），本 skill 作范围决定不建该 hook、接受 ossification 债（如实标，
  **非**"机械化即 over-claim"）。注：v3 起该字段在 agent 定义的 frontmatter
  里，且 **Claude Code 不认识它**（未知 key 被静默忽略）—— 它是纯人读标记，
  迁移前后同为 soft discipline，既没变硬也没被悄悄删掉。
- **AC4 降级声明**本身是 cp936 类静默失效面（见上）。
- **v3 新增：落盘只有 tamper-evidence，没有 tamper-proof。** 见上"保证的边界"。
  三条解除路径已确证。
- **v3 新增：步骤 7"必须引用落盘文件名"是未落实的 MUST。** 按 bootstrap
  `SKILL.md` 的"MUST 行为必须落到 hook"标准它该是 hook，现在只是本文档的纪律。
  作范围决定暂不建闸，如实标。
  **已知的半机械选项（第 2 轮评审点名，此前未提）**：`subagent_review_dump.py`
  自己的注释里写着"SubagentStop 的 stdout / `hookSpecificOutput.additionalContext`
  会回灌对话"，然后选择保持安静。把落盘路径从那里吐回去，就能让"文件名在主
  会话上下文里"从纪律变成 harness 注入的事实。它**不是完整的闸**（保证"文件名
  在场"，不保证"主会话引用它"），代价是可能干扰评审方收尾。**本版未采用**，
  原因是该回灌的语义未实测；如实记为"已知选项 + 未采用 + 原因"，而不是写成
  "没有闸可建"。
- **v3 新增：第一层依赖检测同样是存在性探针 ≠ 契约探针。** 文件在不代表
  `tools` 白名单没被改宽、`omitClaudeMd` 没被删、`hooks:` 块没被摘掉。与上面
  那条 M3 残留**同构**，只是换了载体。
- **v3 新增：只读闸是 best-effort，不是机械保证。** 第 1 轮评审活体探针两次
  绕过成功（`true & whoami`、`awk 'BEGIN{system(...)}'`），已修；但该闸不解析
  shell 语法、只做 token 级启发式，**残留必然存在**，已知清单见
  `reviewer_bash_readonly.py` docstring。它挡误操作，不挡恶意评审方。
- **v3 新增：本 skill 对自己的 dogfood 永处降级态。** 其宿主仓
  （`G:/tool/DotFile/dotfile`）根下**无 `REVIEW.md`、无 `.claude/`**（实测），
  按上面第二层依赖检测 ⇒ 自评时收敛/跳过**没有账本可写、M3 永不触发**。
  于是自评的可见性链条只剩"一个落在被评审仓之外的 workspace 文件 + 执行方的
  自觉"。第 2 轮评审补出此条；它使"本 skill 保证评审被留痕"这个主张**对本
  skill 自身不成立**。
- **v3 新增：历轮落盘件对评审方是"可达但不该读"。** 步骤 4 的 workspace 路径
  若作为核验指针给出，评审方就被领到了历轮评审原文的门口，而冷启独立性要求它
  不读。第 2 轮评审方**自愿未读**并点名："设计性排除在当前配方里是**请求而非
  边界**"。已在 `recipe.md` 加硬措辞；但**这仍是请求不是边界**（无机械禁读），
  如实标。
- **v3 新增：评审方载体依赖 G: 盘。** `~/.claude/{agents,hooks}` 是联接到
  `dotfile` 仓（G:）的；**G: 未挂载时评审方与它的闸一起消失**，且消失是静默的
  （agent 类型不存在 = spawn 失败，但只读闸的缺席无人提示）。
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

> 以上残留**或为不可约边界、或为已显式作范围决定的债** —— 两者性质不同，
> 每条已在本条目内标明是哪一种。把它们藏起来才是缺陷。
>
> ⚠️ 这句话原先写的是"以上残留**不是缺陷、是如实声明的不可约边界**"。
> 第 2 轮评审把它判为**反向 over-claim**：清单里至少三条自承"真可机械化、
> 作范围决定不建"（charter ossification、步骤 7 的 MUST、第一层存在性探针），
> 把"选择不做"相扣成"不可约"，正是 charter 定义的"为不机械化一个真可机械
> 之物提供一个不成立的理由"。**真正不可约的只有两条**：只读闸（需容器/
> namespace 级隔离）与对话轴 washing。
