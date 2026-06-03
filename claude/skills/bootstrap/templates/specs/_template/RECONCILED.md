# Reconciliation — <spec name>

> spec-close 对账证物。`spec_close_gate` hook 要求本文件存在、且下列每个
> `##` section 非空（可写 `N/A + 理由`）。
>
> **诚实范围（C2 / blind#2 封口）**：本闸只强制"对账被执行并记录"，
> **不验证语义正确**。grep/diff 是辅助不是证明。语义正确性仍须双边评审。
> 不要把本文件当作"已正确"的徽章——它只证明"没跳过对账"。

## plan↔code

<!-- 逐条核对 plan.md 关键决策 vs 实际代码，列出结论（一致 / 已回写）。
     验证辅助（非证明）示例：
       grep -n "<被推翻的旧决策关键词>" specs/<dir>/plan.md
     —— 确认无残留虚构（如曾犯的 pydantic-settings / HTTP-401）。

     **禁用总括句**：不准写"其余决策抽查与代码一致"这类一揽子结论——它是
     over-claim 温床（实战中 grep 抓不到的语义矛盾正藏在"其余"里，靠双边
     评审兜底且会漏）。要求：**逐条列出已核对的 plan 决策 + 结论**；未核对
     的显式写"未核对"。宁可列表长，不可一句"其余一致"。 -->

## CLAUDE.md promotion

<!-- 本 spec 产出的耐久架构 / 领域术语 / 关键决策，是否已提升进根
     CLAUDE.md 的 Project Context / Architecture / Domain Glossary。
     bootstrap 永不自动填（与空 section 设计一致）——此处记录
     "人已填，见 CLAUDE.md 第 X 节" 或 "无需提升，理由：..."。 -->

## code-comment knowledge

<!-- 探索期发现（R0 类：探针/签名/平台坑）是否固化在对应代码文件头。
     列出 文件:行 锚点；无则写 N/A + 理由。 -->

## live↔template

<!-- 仅 skill-dogfooding 项目需要：项目内 .claude/hooks/* 与 bootstrap
     skill 模板是否 parity（防 Fix-5 类漂移）。
     验证辅助（非证明，与 ## plan↔code 对称）示例：
       diff -r .claude/hooks .claude/skills/bootstrap/templates/.claude/hooks \
         --exclude=__pycache__   → 期望 0 输出
     普通项目写：N/A（非 dogfooding 项目）。 -->

## scope-limit ack

<!-- 一句话确认：本对账是"执行并记录"，语义正确性已/将经双边评审。
     （强制写出来，防止把闸误当正确性证明。） -->
