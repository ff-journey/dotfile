---
name: bootstrap
description: 初始化新项目骨架，将跨项目通用的工程约束（CLAUDE.md、一套强制 hooks、轻 SDD 模板、TDD 工作流、跨对话维护范式）一次性落地到当前空目录。Use when user says "init pro", "/init pro", "初始化项目骨架", or "bootstrap". 询问 3 个问题（项目名、语言、测试框架），然后从本 skill 模板渲染到目标目录。仅处理通用层，不涉及需求/业务/模块设计。
---

# bootstrap

新项目通用工程层脚手架生成器。在空（或近空）目录中一次性落地一套**与项目需求完全解耦**的工程化约束。

## 非目标 / Non-Goals

本 skill **只负责落地跨项目通用的工程约束层**。它明确**不做**以下事情：

- ❌ 不收集项目需求、不讨论 MVP 范围
- ❌ 不设计模块划分、不决定 `src/` 下的业务结构
- ❌ 不生成任何项目特定的内容（领域说明、业务逻辑、具体 feature）
- ❌ 不创建任何真实的 `specs/NNN-<feature>/` 目录（仅铺 `_template/`）
- ❌ 不执行 `git init` 也不创建任何 commit（git 初始化是用户决定）
- ❌ 不修改 `~/.claude/` 全局配置；只写当前目标目录
- ❌ 不生成 CI workflow（`.github/`）或 IDE 配置（`.vscode/`、`.idea/`、`.editorconfig`）
- ❌ 不支持 monorepo / 多 package 项目（src↔test 单组映射撑不住，需用户自己改 hook）
- ❌ 不在非空目录运行；空目录判定见下方「空目录判定」

以上全部属于本 skill 执行**之后**的独立环节——届时通过 Plan Mode 做需求讨论，产出第一个 `specs/001-<feature>/`。本 skill 跑完时，项目骨架是"通用但空"的状态：工程约束就位，业务结构待定。

### 空目录判定

目标目录必须为空，或仅含以下白名单条目（任意子集）：

- `.git/` / `.gitignore`
- `README.md` / `LICENSE`
- `.vscode/` / `.idea/` / `.DS_Store`

否则 skill 直接拒绝并提示用户清理。**不**做逐文件 diff（diff 流会让 Step 4「5/5 PASS」语义崩塌）。用户若坚持在非空目录运行，需自行清理或显式表示要覆盖。

## 产物清单

skill 跑完时，目标目录获得：

- 根 `CLAUDE.md`（行为契约，< 200 行，含若干**空 section** 留待后续需求讨论填充）
- `.claude/settings.json` + 一套 Python hooks（强制层；**权威清单与计数见 `CLAUDE.md.tmpl` Hooks 表，render_fixtures item 9 机械强制 计数==文件==settings 注册三者一致，故此处不再硬编码数字以防漂移**；含 `spec_close_gate`/`drift_ledger`/`review_checkpoint`/`claude_md_arch_parity` 等 feature 期维护闸——bootstrap 期只渲染进项目，强制点是各 hook 非本 SKILL.md prose）
- `specs/_template/{spec,plan,tasks,RECONCILED}.md`（轻 SDD 模板，**不含示例 feature**）
- `agent_docs/tdd_workflow.md` 等通用工作流文档（被 CLAUDE.md `@` 引用）
- 按 stack 的最小项目骨架（如 Python：`src/`、`tests/`、`pyproject.toml`）

## 设计原则

1. **CLAUDE.md 教"如何做好"（建议），hook 强制"必须做对"（约束）**。任何 MUST 行为必须落到 hook，不能只写 prose。
2. **三层分离**：L1 通用规则（项目无关）/ L2 技术栈命令与路径模板（stack_profile）/ L3 hook 实现。换技术栈只换 L2/L3。
3. **轻 SDD**：`specs/NNN-feature-name/{spec,plan,tasks}.md`，不引入额外工具链。
4. **TDD 双锚点强制**（不是 weak test-gating）：
   - Plan 阶段：`tasks.md` 结构强制要求先声明测试用例
   - Implement 阶段：改 src 前对应 test 必须存在且当前失败（red-first）
5. **复合工程**：每次发现规则不够用 → 改 skill 模板 → 下个项目自动继承。

## 触发条件

仅当用户说以下任一即触发（保持窄触发，避免在元讨论中误召唤）：

- `init pro` / `/init pro`
- `初始化项目骨架`
- `/bootstrap`（要求 slash 前缀，避免被"我想 bootstrap 一下这个想法"等元讨论误触）

## 工作流

### Step 1 — 收集输入（AskUserQuestion）

**0.10.0 多 tier**：从 0.9.3 单栈 3 问改为 tier 数 + 每 tier 答题；N=1 退化等价旧 3 问体验。

1. **项目名** — 用于 CLAUDE.md 标题、pyproject.toml 等（自由文本）
2. **tier 数 N**（整数 ≥ 1）—— 单栈项目 N=1（走 preset 路径，与 0.9.3 等价）；多栈联通仓 N≥2（如 med-pilot：frontend + backend-java + backend-py = N=3）
3. **若 N=1** —— 走 `--stack` preset 路径：只 `python` 已实现（`stack_profiles/python.yaml`）；其他栈（vue/java/...）尚未出 preset，须照 schema 写 `--profile <yaml>` 路径
4. **若 N≥2** —— 走 `--profile <tmp.yaml>` 路径，按下面 N×7 字段循环问：
   - `tier.name`（自由文本，如 `frontend` / `backend-py`）
   - `tier.path_prefix`（相对项目根，**必填非空**——N=1 才能空）
   - `tier.language`（显示用，不参与机械逻辑）
   - `tier.src_pattern`（list，至少 1 项，**tier 相对路径**）
   - `tier.test_pattern`（list，至少 1 项，tier 相对）
   - `tier.test_cmd`（单字符串；**不含 `cd`**，hook 用 test_cwd 派发）
   - `tier.skeleton_skip`（yes/no；yes 则后续 skeleton 问题跳过——java 由 IDEA 手工初始化即选 yes）
5. **是否启用 contracts/**（yes/no）—— yes 则继续问每 tier 的 `contract_binding_patterns: ["X:glob", ...]` 字符串列表。**Staging 提醒（0.11.2，xfoot r2）**：只为 **src/ 已存在的 tier** 声明 binding；尚未 build 的 tier 留 `[]`，到要 build 那个 tier 时再补一条 binding。hook 0.11.2 已在 binding glob 命中 0 个 git-tracked 文件时 staging-skip 兜底（不会 deadlock），但提前留 `[]` 让 init 期答题与产物自洽、stderr 不刷 staging-skip 噪音。
6. **评审纪律绑定**（0.11.0 新增；STRICT / LIGHT / NONE，默认 STRICT）—— 决定 CLAUDE.md `### Quality review discipline` 节绑定级别，控制冷启动会话不退化到"REVIEW.md append 一行水账"：
   - **STRICT**（推荐，默认）：重大产物改动第一动作必须调专门评审 skill（如 `bilateral-review`，若安装）
   - **LIGHT**：按通用原则手工跑评审（trust-but-verify 引行核 / 0/0/0 收敛 / 禁水账），可不调 skill 但 REVIEW.md 行必须落完整 finding
   - **NONE**：仅 M3 hook 最低要求；显式承担质量靠自觉 + 无任何兜底
   - 答完写入 yaml 顶层 `review_discipline: STRICT|LIGHT|NONE`，render 自动注入 `{{REVIEW_DISCIPLINE}}` 占位符；后续维护改动 = CLAUDE.md 编辑 → M3 触发 → REVIEW.md 行须含 `discipline change: <old>→<new>, rationale:...`
7. **不预制默认推荐值**（Non-goals 钉死，spec 003）—— 不内置"Vue 一般用 npm test"类提示，所有字段用户当场答
8. **test_cwd / format_cwd / lang_version 等**不问，render 端按 path_prefix / preset 模板自动补

**不确定时默认**：Python + uv + pytest（N=1 + `--stack python`）+ STRICT 评审纪律。
**Hook 实现目标不再作为问题**：固定输出跨平台 Python hooks。

### Step 2 — 展示计划并确认

输出将创建的文件树（按 tier 子目录组织）+ 将启用的 hook 列表（权威见 CLAUDE.md.tmpl Hooks 表，0.10.0 = 11 hooks）+ 每 tier 解析出的命令清单 + （如 contracts 启用）binding pattern 列表，要求用户一次性确认后再写盘。

### Step 3 — 渲染模板（调用 `render.py`）

**0.10.0 双入口**：
- **`--stack <preset>` 路径**（N=1 单栈，preset 已存在）：`python "$SKILL_DIR/render.py" --stack python --name <PROJECT_NAME> --target "$CLAUDE_PROJECT_DIR"`
- **`--profile <yaml>` 路径**（N≥2 或单栈无 preset）：先把 Step 1 答题结果写到临时 yaml（**block-style 语法**，render.py 自带的 tiny YAML parser 不支持 flow-style `{a: b, c: d}` 或 `[x, y]`），再 `python "$SKILL_DIR/render.py" --profile /tmp/<name>.yaml --name <PROJECT_NAME> --target "$CLAUDE_PROJECT_DIR"`

**`--target` 必须显式用 `$CLAUDE_PROJECT_DIR`（钉死）**：禁止 `$(pwd)` / 裸 `.` / 任何 cwd 相关写法。Bash 工具持久 cwd 会漂移（cd 进子目录后未切回），cwd-based target 会把骨架写错地方。`$CLAUDE_PROJECT_DIR` 是 Claude Code 注入的项目根绝对路径，与 cwd 完全解耦——这是 0.6.0 settings.json P0 同一类风险在 render 入口的对偶。

不要让 LLM"自己实现"渲染逻辑。所有占位符替换、文件复制、skeleton 落地都由 `render.py` 完成，确保跨 Claude 实例行为可复现。

**渲染规则（render.py 强制执行）**：

- **只有 `.tmpl` 后缀的文件做占位符替换**，并在写出时去掉 `.tmpl` 后缀
- **非 `.tmpl` 文件原样复制**（hook 的 `.py` 文件、`tdd_workflow.md` 等不被替换，避免误改 `re.compile(r"{{...}}")` 之类的字面值）
- skeleton（stack_profile 中声明）作为追加文件渲染，content 内的 `{{...}}` 走字面替换，**不做 shell escape**

**占位符 vs 空 section 的区分（重要）**：

- **占位符**：`{{TEST_CMD}}` 等，由 render.py 在渲染 `.tmpl` 时从 stack_profile 替换
- **空 section**：如 `CLAUDE.md` 的 `## Project Context` 等业务相关章节，保留为空带注释 `<!-- 此处由用户在 skill 执行后、需求讨论时填写 -->`
- 不引入任何领域/需求类占位符（如 `{{PROJECT_DOMAIN_CONTEXT}}`）

允许的占位符仅限**命令型与路径型**：

- `{{PROJECT_NAME}}`、`{{LANGUAGE}}`、`{{LANG_VERSION}}`、`{{PKG_MANAGER}}`、`{{TEST_FRAMEWORK}}`
- `{{TEST_CMD}}`、`{{LINT_CMD}}`、`{{FORMAT_CMD}}`、`{{TYPECHECK_CMD}}`
- `{{PKG_INIT_CMD}}`、`{{PKG_INSTALL_CMD}}`
- `{{HOOK_RUNNER}}`（如 `uv run --script`）

`src_pattern` / `test_pattern` 不再用 `{{...}}` 替换，而是直接以 JSON 数组形式写入 `hooks_config.json`（支持多候选）。

### Step 4 — 验收（拆为 4a/4b/4c）

#### Step 4a — Hook fixture 硬验收（必做）

调用 `python templates/.claude/hooks/_fixtures/run.py`。所有 fixture 必须 PASS（当前 18+ 个，含 TDD 红/绿/refactor 切换覆盖），任何一个 FAIL 就红字报告且不视为渲染成功。fixture schema 详见 `_fixtures/README.md`。

#### Step 4b — 包初始化（可选，默认 NO）

显式问用户："是否现在执行 `{{PKG_INIT_CMD}}` 初始化包管理？（会下载依赖，有副作用）" **默认不执行**——这一步是有副作用的网络动作，留给用户决定。

#### Step 4c — Claude Code 集成 smoke

在 Windows / 当前 shell 下，对一个无害 hook 跑一次真实命令验证：

```
cmd /c "uv run --script .claude/hooks/block_dangerous_bash.py" < echo '{"tool_name":"Bash","tool_input":{"command":"ls"}}'
```

退出码 0 即认为 settings.json 里的 `command` 字段在当前 shell 下可解析。失败则警告用户检查 `uv` 在 PATH 中。

#### Step 4d — 真实 config 可解析验收（必做，方法论级）

fixture 框架的 `config` 字段经 `json.dumps` 洗过，**永远表达不了非法 config**；`config_raw` 能注入对抗态但仍是临时文件。两者都不验证**真实落地**的 `.claude/hooks_config.json`。Step 4d 补这一刀：

```
python -c "import json,pathlib; json.loads(pathlib.Path('.claude/hooks_config.json').read_text(encoding='utf-8')); print('hooks_config.json VALID')"
```

非 VALID 即 bootstrap 未成功。**必须 `encoding='utf-8'`**——中文 Windows GBK 会对非 ASCII 内容假阳性。这条堵的是"fixture 全绿但真实 config 已坏、hook 静默失效"的方法论盲区。

#### Step 4 终态提示

"现在用 Plan Mode 起草 `specs/001-<first-feature>/spec.md`"——这句标记 skill 边界终点。

### Failure mode

任一 step 失败立即停止并 stderr 报告，**不做部分回滚**（让用户决定保留还是删除）：

- stack_profile 文件不存在 → 报错 + 列出可用 stack
- 模板文件缺失 → 报错并指明缺哪个
- 渲染中目标文件已存在 → 报错并拒绝（与空目录判定一致）
- fixture 验收失败 → 列出 FAIL 项；用户可手动调试后重跑 `run.py`

## 通用 hook 清单（不可选；权威计数见下）

> **去脆弱计数（前几版反复漂移的教训）**：不再在 prose 硬编码"N 件套"——**唯一权威 = `CLAUDE.md.tmpl` Hooks 表，且 `render_fixtures` item 9 机械强制「CLAUDE.md 计数 == `.claude/hooks/*.py` 文件数 == settings.json 注册数」三者一致**。改 hook 集合时改 `CLAUDE.md.tmpl` 表即可，item 9 会自动拦不一致；下表为分类挂载说明，非计数源。

**判定通用的标准**：hook 逻辑不依赖任何项目知识，只依赖 stack_profile 提供的**命令占位符和路径模式**。依赖项目结构以外信息的 hook（架构边界守护、plan-mode 守门、conventional commits 校验等）不属于本 skill，是 skill 之后按需添加的。

### Hook 挂载与失败动作（钉死）

| #   | Hook               | event         | matcher                          | 失败动作                      |
| --- | ------------------ | ------------- | -------------------------------- | ------------------------- |
| 1   | 危险命令拦截             | `PreToolUse`  | `Bash`                           | `exit 2`（stderr 回 Claude） |
| 2   | 自动格式化              | `PostToolUse` | `Edit\|Write\|MultiEdit`         | `exit 1`（warn only）       |
| 3   | 提交前测试守门            | `PreToolUse`  | `Bash`（regex `^\s*git\s+commit`） | `exit 2`                  |
| 4   | secret 泄漏拦截        | `PreToolUse`  | `Edit\|Write\|MultiEdit`         | `exit 2`                  |
| 5   | TDD 守门（5a + 5b 合并） | 见下            | 见下                               | `exit 2`                  |
| 6   | spec-close 对账闸        | `PostToolUse` | `Edit\|Write\|MultiEdit`（仅 `specs/**/tasks.md`，DoD 全勾） | `exit 2`（无/不全 RECONCILED.md） |
| 7   | M1 Module Map parity     | `PostToolUse` | `Edit\|Write\|MultiEdit`（src/** 或 CLAUDE.md） | `exit 2`（Module Map↔src 不双射） |
| 8   | M2 drift 债本            | `PreToolUse`  | `Edit\|Write\|MultiEdit`（src/**） | `exit 2`（specs/DRIFT.md 无今日日期行；**无状态日期规则**） |
| 9   | M3 评审 checkpoint       | `PreToolUse`  | `Edit\|Write\|MultiEdit`（CLAUDE.md 或 `specs/**/plan.md`） | `exit 2`（改动前停下；REVIEW.md 无今日记录/waive；**无状态日期规则**） |

**5a — tasks 结构守门**：`PostToolUse` on Write/Edit matching `specs/**/tasks.md`。解析文件：若有 `## Implementation Tasks` 但缺 `## Test Cases` section 或该 section 为空，则 `exit 2`。

> **语义澄清（勿与 5b 等同）**：5a 是 **PostToolUse**——文件已写盘，`exit 2` 无法"撤销"写入，只能向 Claude 反馈错误让其下一步自纠。5b 是 **PreToolUse**——真正前置拦截。上方表格把两者并列在"失败动作 `exit 2`"是指"反馈强度"，不代表 5a 有 5b 那样的写前阻断能力。

**5b — TDD red 守门**：`PreToolUse` on Edit/Write matching `src/**`。**纯路径驱动，不做 spec 反解**（避免 bootstrap 早期无 spec 时静默跳过）。流程：

1. 按 stack_profile 的 `src_pattern` / `test_pattern` 定位对应 test 文件
2. test 文件不存在 → 阻断
3. 读取 `.tdd_phase` 文件（详见下方「TDD 阶段状态」）；缺失视为 `red`
4. `phase=red`：运行该测试；全部 pass → 阻断（违反 red-first）；至少一个 fail → 放行
5. `phase=refactor`：运行该测试；全部 pass → 放行；任何 fail → 阻断（refactor 不允许破坏绿）

### TDD 阶段状态（`.tdd_phase`）

5a 和 5b 通过项目根目录的 `.tdd_phase` 文件协同。该文件**不属于通用逃生口**，是 TDD 正常工作流的显式状态机。

- **文件存在性与内容**：单行 `red` 或 `refactor`；文件不存在视为 `red`（默认严格态）
- **状态转换时机**：
  - `red → refactor`：当前 feature 的测试已全绿、准备改进结构时，用户主动改为 `refactor`
  - `refactor → red`：开始下一个 feature / 添加新测试用例前，改回 `red`
- **可见性**：**本地工作流状态，纳入 `.gitignore`，不进 commit**（每个开发者可能处于不同阶段，团队同步无意义）
- **5a 联动**：若 `phase=refactor` 期间 `tasks.md` 被改动，5a 输出 warning（refactor 阶段不该扩 tasks）；非阻断，便于灵活处理

### 通用逃生口（所有 hook 必须支持）

通用逃生口**仅用于 hook 误伤等真异常场景**。TDD 正常阶段切换（red ↔ refactor）走 `.tdd_phase` 文件，**不走 env var**——两者语义分离，避免后门和正常工作流混淆。

- 环境变量 `CLAUDE_SKIP_HOOKS=1`：跳过全部
- 环境变量 `CLAUDE_SKIP_HOOK=<name>`：跳过指定 hook
- 跳过时**必须**打印一行 stderr 提示已跳过及原因来源——逃生口是 hook 设计前置条件，不是 nice-to-have

### 测试守门 vs git pre-commit 的选择（钉死）

本 skill 用 **PreToolUse + `git commit` regex**，**不**使用 `.git/hooks/pre-commit`。理由：后者需独立安装步骤、对 Claude 不可见、跨平台坑多。这个选择写在此处，是为了防止后续 PR 把它改回 git hook。

### settings.json hook 命令必须用 `$CLAUDE_PROJECT_DIR` 绝对路径（钉死，P0）

`settings.json.tmpl` 里所有 hook `command` **必须**写成 `{{HOOK_RUNNER}} "$CLAUDE_PROJECT_DIR/.claude/hooks/<x>.py"`，**绝不能用相对路径** `.claude/hooks/<x>.py`。

**Why**：Claude Code 执行 hook 子进程的 cwd 不保证是项目根——会被 Bash 工具的持久 cwd 漂移影响（如 `cd` 进子目录跑命令后没切回）。相对路径会解析成 `<drifted_cwd>/.claude/hooks/...` → 文件找不到 → hook 脚本根本没执行 → **连 `CLAUDE_SKIP_HOOK` 逃生口都触发不了**（逃生逻辑在脚本内）→ Bash/Edit/Write 全部死锁，只能重启 Claude Code。

这是 clue_cli 实战中真实撞到的 P0。Claude Code 为 hook 注入 `CLAUDE_PROJECT_DIR`（绝对项目根），用它即 cwd 无关，永不复现。`tdd_exempt_patterns` 同批次加入（行为为零的 module 免 TDD 仪式）。

## stack_profile YAML schema（契约）

**0.10.0 schema**: top-level `tiers:` 列表（N=1 退化为旧单栈；N≥2 多栈联通仓）。
跨仓 spec 在 clue_cli 仓 `specs/003-multi-tier-profile/`，实际改动落点在
dotfile 仓 `https://github.com/ff-journey/dotfile.git`（spec 003 Cross-repo
scope 节）。

```yaml
# stack_profiles/<lang>.yaml — 0.10.0 schema
tiers:
  - name: root                          # tier 显示名（N=1 默认 "root"）
    path_prefix: ""                     # N=1 = "" (项目根)；N≥2 必填非空

    # render-only 字段（产 CLAUDE.md / pyproject.toml 等，hook 不读）
    language: "Python"                  # 显示名，写进 CLAUDE.md
    lang_version: "3.12"
    pkg_manager: "uv"
    test_framework: "pytest"
    lint_cmd: "uv run ruff check"
    typecheck_cmd: "uv run mypy ."
    pkg_init_cmd: "uv init --no-readme --no-package"
    pkg_install_cmd: "uv sync"
    hook_runner: "uv run --script"
    skeleton_skip: false                # true → 仅 .gitkeep（spec AC2）
    skeleton:                           # tier 内文件，相对 path_prefix
      - path: pyproject.toml
        content: "..."                  # content 内 {{...}} 字面替换
      - path: .gitignore
        content: "..."

    # hook 子集（11 字段，进 hooks_config.json，运行时 hook 读）
    test_cmd: "uv run pytest"
    test_cwd: ""                        # 默认 = path_prefix（render 端补，KD13）
    format_cmd: "uv run ruff format"
    format_cwd: ""                      # 同上
    src_pattern:
      - "src/{module}.py"               # tier 相对路径模式
    test_pattern:
      - "tests/test_{module}.py"
    tdd_exempt_patterns:
      - "errors"
      - "prompts"
    format_extensions:
      - ".py"
    contract_binding_patterns: []       # "<contract_path>:<binding_glob>"
                                        # 字符串列表；空表示 tier 不消费契约
```

**契约驱动 TDD**（新机制，0.10.0）：项目根 `contracts/` 目录是项目级一等概念
（固定路径，不可配置）。改 `contracts/X.yaml` 时，所有 tier 的
`contract_binding_patterns` 命中该契约的，binding glob 下文件必须在
`git diff HEAD` 范围内已变更，否则 hook block。**机械边界**：只验路径被
触动，不验语义对应（C2 honest）。git 不可用 / no HEAD → warn+allow fail-safe。

**0.9.3 → 0.10.0 breaking**：旧顶层 `src_pattern`/`test_pattern`/`test_cmd`
等字段不再支持（KD1 硬切）。既有 0.9.3 项目走自留 hook 本地副本不撞新 schema
（项目级 `.claude/hooks/` 是 render 时复制，与系统级 skill 解耦）。

### 单 formatter 假设（钉死）

`auto_format` 模型支持**每个 stack 一个 formatter**。ruff 只处理 `.py`；`.json/.md/.toml` 等**不格式化**（不格式化好过被损坏——见 0.7.0 P0）。想要 ruff(.py)+prettier(.json/.md) 的多 formatter 映射是未来版本，**必须保持显式声明**，不可静默继承。`format_extensions` 缺失时 auto_format 安全默认 `[".py"]`。

新增 stack 时必须填齐 commands、TDD patterns、skeleton。`{module}` 是反演变量，hook 用 glob 反解。

## 安装路径与三层解耦（系统级复用前必读）

本 skill 可装在**用户级** `~/.claude/skills/bootstrap/`（跨项目复用，推荐）或**项目级** `<proj>/.claude/skills/bootstrap/`（dogfood 宿主，少见）。skill 自身位置**不影响**功能，三类路径机械解耦：

| 层 | 锚点 | 由谁解析 | 风险 |
| --- | --- | --- | --- |
| A. skill 资源（templates/、stack_profiles/、render_fixtures/） | `Path(__file__).parent` | render.py / fixtures harness 自身 | 0（与 cwd 无关） |
| B. 渲染落点（CLAUDE.md、specs/_template/、.claude/hooks/ 等） | `--target` 命令行参数 | render.py 入口 | 调用契约风险：用 `$(pwd)` 会 cwd 漂移。**必须 `$CLAUDE_PROJECT_DIR`**（见 Step 3） |
| C. 渲染产物的 hook 运行时锚点（DRIFT.md / REVIEW.md / .tdd_phase / .hook_cache/ / hooks_config.json） | `find_project_root()`：`$CLAUDE_PROJECT_DIR` > cwd 向上找 `.claude/` > cwd | `_lib.py:find_project_root()` | A 类 cwd 漂移会读到隔壁项目的 `.claude/` —— 已用 `$CLAUDE_PROJECT_DIR` 优先解决（0.9.3） |

**SDD 中间产物（specs/NNN-<name>/{spec,plan,tasks,RECONCILED}.md、DRIFT.md、REVIEW.md）属于 B 类**——bootstrap 一次性铺 `_template/`，feature 期由 Claude Code 用 Edit/Write 创建真实 spec。CLAUDE.md.tmpl 含规则要求改这类文件时用 `$CLAUDE_PROJECT_DIR/...` 绝对路径，避免 Bash 工具 cwd 漂移把文件写到错的项目。

## 目录结构（本 skill 自身）

```
.claude/skills/bootstrap/
├── SKILL.md                              # 控制流（仅本文件常驻 context）
├── render.py                             # 渲染引擎（Step 3 唯一执行路径）
├── render_fixtures/                      # render.py 自身的验收（P0-A/P0-B）
│   └── run.py                            # 渲染到 temp + 验产物 + 跑渲染产物的 hook fixtures
├── templates/                            # L1 通用模板
│   ├── CLAUDE.md.tmpl                    # .tmpl 走占位符替换
│   ├── specs/_template/{spec,plan,tasks}.md  # 原样复制
│   ├── agent_docs/tdd_workflow.md        # 原样复制
│   └── .claude/
│       ├── settings.json.tmpl
│       ├── hooks_config.json.tmpl        # 命令/路径配置
│       └── hooks/
│           ├── _lib.py                   # 共享工具（stdlib-only，强制）
│           ├── block_dangerous_bash.py
│           ├── auto_format.py
│           ├── pre_commit_test_gate.py
│           ├── block_secrets.py
│           ├── tdd_tasks_shape.py        # 5a
│           ├── tdd_red_first.py          # 5b（tier-aware：按 path_prefix 分派）
│           ├── contract_driven_tdd.py    # 0.10 契约驱动 TDD（contracts/** + git diff HEAD）
│           ├── spec_close_gate.py        # 6 spec-close 对账闸
│           ├── claude_md_arch_parity.py  # M1 Module Map↔src 双射（per-tier 子节）
│           ├── drift_ledger.py           # M2 漂移债本（无状态 + tier-aware src 检测）
│           ├── review_checkpoint.py      # M3 双边评审 checkpoint
│           └── _fixtures/
│               ├── README.md
│               ├── run.py
│               └── <hook>__<case>.json
└── stack_profiles/
    ├── python.yaml                       # 0.10 形态：1-tier N=1 (path_prefix="")
    ├── node-ts.yaml                      # TODO
    └── go.yaml                           # TODO
```

**Cross-repo scope（spec 003 新形态）**：spec/plan/tasks 在 clue_cli 仓，
实际 code 改动在 dotfile 仓（`https://github.com/ff-journey/dotfile.git`）；
RECONCILED.md `plan↔code` 段引 `<dotfile sha ≥ 7 位>:claude/skills/bootstrap/<path>:<行>`
+ 须明文标"已人核 dotfile sha:commit"行（spec 003 spec.md:78-102）。

`_lib.py` 强制 stdlib-only：被 `uv run --script` 启动的 hook 入口脚本通过 `sys.path` 引入它时，`_lib.py` 看不到入口脚本声明的 PEP 723 依赖。文件头要醒目声明这条约束。

模板文件**不在 SKILL.md 内联**，仅在 Step 3 渲染时按需读取，避免污染 context。

## 维护说明（复合工程）

在脚手架化的项目里实际开发时，如果某个摩擦反复出现：

- 是"建议"层的 → 改 `templates/CLAUDE.md.tmpl`
- 是"必须"层的 → 改或加 `templates/.claude/hooks/<name>.py` + `settings.json.tmpl`
- 是某 stack 命令变化的 → 改 `stack_profiles/<lang>.yaml`

### Hook 模板的验收纪律（硬性）

本 skill 中的 hook 模板，任何新增或修改，**必须先在一个真实项目里走完手动验收**：命令行喂 JSON 测试每个分支、确认逃生口生效、确认不误伤。验收通过后才能合并进 skill 并补齐 `_fixtures/`。

不允许未经真实验证的 hook 模板进入 skill——否则 skill 会退化为"一键 render 一堆没人验证过的 hook"，并通过复合工程把退化扩散到所有新项目。

## Changelog

完整版本历史见 `CHANGELOG.md`（P1-D：历史不常驻 SKILL.md 的 context 预算）。当前 **0.11.0**（评审纪律绑定升级为 CLAUDE.md 一等节 + Step 1 答题，闭"bootstrap 采用缺口"债——xfoot dogfood 第 3 次 AC8b 反馈）。
