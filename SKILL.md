---
name: skill-visual-explainer
description: >-
  Generate an interactive, offline self-contained HTML visualization canvas to explain
  any Agent Skill, multi-skill system, or script-backed workflow. Use when the user asks
  to visually explain a Skill's end-to-end flow, causal logic, conditional branches,
  subagent topology, produced fields/contracts, Skill markdown instructions/prompts,
  code files, libraries, and exact source line ranges.
---

# `skill-visual-explainer`：Agent Skill 交互式架构可视化编译器

将任意单/多 Agent Skill（含 `SKILL.md`、`references/*.md`、`agents/*.md`、配置文件与 Python/JS/TS/Shell 脚本）编译为**离线自包含的交互式 HTML 架构画布** + **极简 AI 排障摘要 Markdown**。

> **人机职责彻底分离**：确定性脚本包揽「全仓行号/AST 扫描、文件与依赖卡片生成、函数行段回填、SVG 零重叠布局渲染、拓扑与行段真伪校验」；**你只需阅读 [references/model-schema.md](./references/model-schema.md)，将 100% 精力投入编写结构化语义模型 `skill_model.json`，严禁手写 HTML/CSS/JS。**

---

## 架构建模四大引导原则（写 `skill_model.json` 前必读）

1. **节点切分粒度（防过碎成函数调用图 / 防过粗成黑盒）**
   - 仅在发生以下三类边界之一时单拆画布节点：① **执行主体切换**（人 ↔ 主 Agent ↔ Subagent ↔ 确定性脚本）；② **关键状态/产物落盘边界**；③ **改变后续走向的业务路由或硬门禁分叉**。
   - 脚本内部的辅助函数一律聚合进所属步骤节点的 `code_refs[].symbols`，不要一个函数画一个框。单条主泳道建议控制在 **4–12 个核心认知节点**。
2. **四类 Skill 原型自适应（按目标本质建模，不生搬硬套）**
   - **知识/规则型**（仅 `SKILL.md` + `references/*.md`）：重点拆解触发判据、按需加载哪份 `references` 与核心防呆红线；设 `meta.view2_label: "规范与检查契约"`，在 `step_fields` 收录关键检查项。
   - **CLI / 工具编排型**：重点拆解子命令路由决策、鉴权/沙箱边界与错误恢复闭环；设 `meta.view2_label: "命令与状态契约"`，收录核心命令参数或状态契约。
   - **数据 / Schema 流水线型**：重点拆解确定性预处理 vs AI 语义判断的边界与门禁打回回环；设 `meta.view2_label: "完整字段字典"`，无遗漏收录全部产出字段。
   - **多智能体 / Subagent 协作型**：用独立子泳道 + `shape: "subagent"` 卡片画齐 **父→子派发边、并发轨道、子→父虚线回传边、超时/失败异常边**，并用 `isolation_boxes` 框出上下文隔离边界。
3. **网格视觉叙事口诀（`(lane, col, row)` 自动排布）**
   - 主干路径保持 `row: 0`，按 `col: 0, 1, 2...` 从左向右平直推进；
   - 并行分叉或次级路由分支向 `row: 1, 2...` 纵向展开，下游再汇聚回 `row: 0`；
   - Subagent 节点置于相邻子泳道的对应 `col` 列，使派发边与回传边自然垂直对齐。
4. **零手抄客观元数据（交给 `--inventory` 自动注入）**
   - 编译时传入 `--inventory`，编译器会自动生成视图 3 全量文件卡片（精确 `L1-LN` 行数、标准库/第三方库/内部模块标签与默认章节/函数高亮），无需手抄 `repo_files[]` 行号，只需在 `file_annotations` 中补充每个文件的业务职责；
   - `code_refs[].symbols` 可直接写裸函数名（如 `"scan_root()"`），编译器会自动从 AST 索引回填精确 `[Lxx-Lyy]`；
   - 字段/契约统一在各节点的 `step_fields[]` 单点声明（自动汇总至视图 2，无需在顶层 `fields[]` 重复抄写第二遍）。

---

## 标准五步工作流

> 下方 `<skill-dir>` 指**本 `SKILL.md` 所在的目录**（如 `.agents/skills/skill-visual-explainer`、`~/.gemini/config/skills/skill-visual-explainer` 等）。

### 第 1 步：确定性扫描目标仓库（提取行号、AST 符号、Schema 与路由真源）

```bash
python3 <skill-dir>/scripts/scan_skill_repo.py \
  <目标 Skill 目录或仓库根目录> \
  --out /tmp/skill_inventory.json
```

直接从 `/tmp/skill_inventory.json` 获取实测真源：
- `markdown_files[]`：总行数、`#/##/###` 章节精确 `Lstart-Lend`、`SKILL.md` 的工作流章节 `workflow_h2_sections[]`、以及文档表格字段 `documented_fields[]`；
- `python_scripts[]` & `other_scripts[]`：精确总行数、函数/类方法 `symbols`（`Lstart-Lend`）、标准库/第三方库/内部模块分类、读写与 CLI 信号 `io_signals`；
- `schema_definitions[]`：自动抽取的 `TypedDict`、`@dataclass`、`BaseModel`、常量键集与 JSON Schema 字段；
- `branch_signals.high_priority_scopes[]`：已剔除底层 `except`/`argparse` 噪音的高优业务路由作用域（`file::symbol`）；
- `subagents`：子代理定义文件 `definitions[]`、调用点 `invocations[]` 与识别出的角色名 `detected_names[]`。

### 第 2 步：精读核心源码，厘清因果链路与职责边界

按顺序精读目标仓库源文件（严禁仅凭文件名猜测）：
1. 精读 `SKILL.md` 与 `agents/*.md` 全文，识别该 Skill 属于上述四类原型的哪一类，梳理阶段切分、上下文隔离设计与多智能体协作契约；
2. 精读被引用的 `references/*.md` 与 `schema_definitions[]` 对应代码，整理完整字段/契约树；
3. 精读核心脚本，确认每处 `high_priority_scopes[]` 业务路由、门禁校验与异常回退落在哪个画布节点。

### 第 3 步：按契约编写结构化模型 `skill_model.json`

阅读并严格遵循 [references/model-schema.md](./references/model-schema.md) 生成 `/tmp/skill_model.json`：
- 定义 `swimlanes`、可选 `isolation_boxes` 与 `scenarios`（`all` 全景 + 覆盖所有连线的具象连通业务场景）；
- 按节点类型分级写透核心问题与反事实（杜绝同义反复水话与任何省略占位词），用 `step_fields` 声明本步产出字段/契约，用 `file_annotations` 说明各文件职责，核销全部 `high_priority_scopes[]`。

### 第 4 步：确定性编译交互式 HTML（及可选极简 AI 摘要 MD）

```bash
python3 <skill-dir>/scripts/build_visual_html.py \
  /tmp/skill_model.json \
  --out <输出路径.html> \
  --out-md <可选极简流程摘要.md> \
  --inventory /tmp/skill_inventory.json \
  --source-root <目标 Skill 目录或仓库根目录>
```

编译器会先对 `skill_model.json` 执行未知键名与枚举预检（拼写错误秒级定位），再自动注入文件行数/依赖标签/函数行号、打包目标仓真实源码切片（点击抽屉或代码库任意行号在左侧并排预览原文），并渲染交互式画布与顶栏 `📋 AI 流程摘要` 一键复制弹窗。

### 第 5 步：运行硬门禁校验（`ok == true` 且 `errors == []` 方可交付）

```bash
python3 <skill-dir>/scripts/verify_html.py \
  <输出路径.html> \
  --inventory /tmp/skill_inventory.json
```

- 校验器执行六大确定性门禁：零外部 CDN、`node --check` 内联 JS 语法、节点分级逻辑完整性与反省略词、场景子图连通性与 SVG 零重叠、文件行段与 AST 函数行号真伪核验、核心文件/工作流章节/路由作用域 100% 覆盖对账。
- 若 `ok` 为 `false`，根据 `errors` 修正 `/tmp/skill_model.json` 后重跑第 4–5 步直至清零。若目标为超大型多 Skill 系统，可在通过门禁后可选派发只读 `research` 子代理对照原 `SKILL.md` 做语义复核。

交付回复中附上可点击的 `file://` 链接，简明汇报画布节点/分支/Subagent 数、模拟场景数、收录的字段/契约与文件数、第三方依赖结论及 `verify_html.py` 实测覆盖指标。
