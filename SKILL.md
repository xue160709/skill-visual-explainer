---
name: skill-visual-explainer
description: >-
  Generate an interactive, offline self-contained HTML visualization canvas to explain
  any Agent Skill, multi-skill system, or script-backed workflow. Use when the user asks
  to visually explain a Skill's end-to-end flow, causal logic, conditional branches,
  subagent topology, produced fields/schemas, Skill markdown instructions/prompts,
  code files, libraries, and exact source line ranges.
---

# `skill-visual-explainer`：Agent Skill 交互式可视化讲解生成器

将任意一个或多个 Agent Skill（含 `SKILL.md`、`references/*.md`、`agents/*.md`、共享配置与 Python/JS/TS/Shell 脚本）转化为**离线自包含的交互式 HTML 架构画布**，让读者一眼看透：完整因果流程与全部条件分支、**Subagents 派发与隔离拓扑**、每一步**为什么存在（删掉会出什么错）**、AI 与确定性代码的职责边界、数据实质变形链（Data Delta）、真实 Prompt/CLI、无省略字段字典，以及 **100% 脚本实测的精确行号（`Lxx-Lyy`）**。

---

## 核心红线

1. **逻辑与渲染分离**：禁止手写重复 CSS/JS 外壳挤占分析篇幅；按 [references/model-schema.md](./references/model-schema.md) 编写结构化 `skill_model.json`，再由 [scripts/build_visual_html.py](./scripts/build_visual_html.py) 确定性编译成符合 [references/design-system.md](./references/design-system.md) 与 [references/canvas-blueprint.md](./references/canvas-blueprint.md) 的三视图画布。
2. **每个节点必须答齐「逻辑五问」，零省略**：
   - **Q1 设计意图与反事实（`why_exists`）**：为什么单拆这一步？删掉或合并它会导致什么具体故障？
   - **Q2 执行职责边界（`role` + `executor_boundary`）**：哪部分交给 AI 语义判断，哪部分由确定性脚本硬锁死？
   - **Q3 数据实质变形（`io.input` / `output` / `data_delta`）**：上游传了什么具体产物，本步新增、修改或过滤了哪些关键字段？
   - **Q4 规范出处与真实指令（`skill_logic`）**：精确到 `文件:L起-L止` 的章节、加载的 `references/*.md`、核心规则条款与真实 Prompt 骨架或 CLI 命令（Subagent 节点必填完整 `subagent_contract`）。
   - **Q5 分支判据与失败闭环（`predicate` + `failure_handling`）**：失败怎么回环或阻断？每个 `<polygon>` 菱形节点必须有 `>= 2` 条带条件标签的出边。
   - **禁止省略占位词**：描述与字段说明中严禁出现 `"..."`、`"其余略"`、`"其余字段略"`、`"同上"`、`"以此类推"`、`"TODO"`。
3. **核心资产必须入图**：所有 `SKILL.md`（及其全部工作流 `##` 二级章节）、`agents/*.md` 与核心脚本必须绑定到画布具体步骤节点，不得只列在视图 3 文件列表中。
4. **行号真伪核验与高优分支 100% 对账**：所有 `Lxx-Lyy` 必须源自 [scripts/scan_skill_repo.py](./scripts/scan_skill_repo.py) 实测且不越界；扫描出的全部 `high_priority_scopes` 必须 100% 映射到画布节点或填入 `high_priority_branch_ledger` 对账。
5. **零外部 CDN、零 JS 语法错误、零节点重叠、全连线可模拟**：画布每一条有向边都必须绑定至少 1 个具体的路径模拟场景，且最终必须通过 `verify_html.py --inventory` 拿到 `"ok": true`（`errors == []`）才准交付。

---

## 标准五步工作流

> 以下命令中的 `<skill-dir>` 均指**本 `SKILL.md` 所在的 Skill 根目录**（通过 `npx skills add` 安装后可能是 `.agents/skills/skill-visual-explainer`、`.claude/skills/skill-visual-explainer` 或 `~/.gemini/config/skills/skill-visual-explainer`）。

### 第 1 步：确定性扫描目标仓库（拿实测行号、Schema、读写流与分支作用域）

运行只读扫描脚本（纯 Python 标准库）：

```bash
python3 <skill-dir>/scripts/scan_skill_repo.py \
  <目标 Skill 目录或仓库根目录> \
  --out /tmp/skill_inventory.json
```

从 `/tmp/skill_inventory.json` 直接获取实测底座：
- `markdown_files[]`：所有 MD 的总行数、`#/##/###` 章节精确 `Lstart-Lend`、`SKILL.md` 必覆盖的 `workflow_h2_sections[]`、以及文档表格中的 `documented_fields[]`；
- `python_scripts[]` & `other_scripts[]`：Python / JS / TS / Shell 脚本的总行数、函数与类方法精确 `Lstart-Lend`、`third_party_libs` / `std_libs` / `internal_modules` 分离结果、以及 `io_signals`（读写操作、CLI 参数、产物文件名模式）；
- `schema_definitions[]`：自动抽取的 `TypedDict`、`@dataclass`、`BaseModel`、常量字段集与 JSON Schema 字段真源；
- `branch_signals`：全量 `code_branches[]`、`doc_branches[]`，以及按 `file::symbol` 聚合的必对账高优分支作用域 `high_priority_scopes[]`；
- `subagents`：`definitions[]`、`invocations[]` 与 `detected_names[]`。

### 第 2 步：精读核心源码，梳理因果链路与分支/Subagent 台账

按顺序精读源文件（严禁只凭文件名脑补）：
1. 读完每个 `SKILL.md` 与 `agents/*.md` 全文，理清端到端阶段划分、跨步数据直传/隔离设计、以及多智能体协作边界；
2. 读完关键 `references/*.md` 与 `schema_definitions[]` 对应代码，整理无省略的完整字段树（字段路径 → 类型/枚举 → 填写者 `AI | 脚本 | 派生` → 业务语义）；
3. 精读核心脚本，逐条核销 `high_priority_scopes[]`（确认每处路由分流、异常拦截、门禁打回、CLI 模式分支落到哪个画布节点）与 `subagents`（查清派发方式、权限 `read-only/write/MCP`、工作区模式 `inherit/share/branch`、传入上下文与回传契约）。

### 第 3 步：编写结构化逻辑模型 `skill_model.json`

严格按照 [references/model-schema.md](./references/model-schema.md) 生成 `/tmp/skill_model.json`：
- **泳道与网格布局**：划分 `swimlanes`（主工作流 + Subagent 子泳道 + 上下游 Skill 泳道）与 `isolation_boxes`（上下文隔离虚线框），用 `(lane, col, row)` 网格声明节点位置（由编译器自动生成零重叠像素坐标）；
- **路径模拟场景（`scenarios`）**：包含 `all`（全景）+ 至少 3 个具象业务场景（如标准通过路径、典型路由分流/Subagent 并发路径、门禁报错打回重修路径），确保每条 `edge` 都绑定具体场景；
- **逐节点写透「逻辑五问」**、逐字段填齐 `fields[]`、全文件收录 `repo_files[]`、100% 核销 `high_priority_branch_ledger[]`。

### 第 4 步：确定性编译离线自包含交互式 HTML（与可选极简 Mermaid MD）

运行内置编译器生成目标 HTML（默认输出到 `<目标仓库>/docs/<skill-name>-visual.html`，可同时传 `--out-md` 伴生输出极简 Mermaid + 步骤表 Markdown，方便直接喂给其他 AI 排障）：

```bash
python3 <skill-dir>/scripts/build_visual_html.py \
  /tmp/skill_model.json \
  --out <输出路径.html> \
  --out-md <可选极简流程摘要.md> \
  --inventory /tmp/skill_inventory.json
```

编译器会自动从 `--inventory` 补齐精确行数、标准库/第三方库/内部模块标签与文件→步骤双向跳转胶囊，自动打包所有引用行段的真实源码原文（点击 `文件:Lxx-Lyy` 或函数 `[Lxx-Lyy]` 在检查器左侧并排预览），并生成支持鼠标拖拽平移/滚轮缩放的交互画布与顶部 `📋 AI 流程摘要` 一键复制入口。

### 第 5 步：运行硬门禁校验（`errors == []` 方可交付）

```bash
python3 <skill-dir>/scripts/verify_html.py \
  <输出路径.html> \
  --inventory /tmp/skill_inventory.json
```

- 若 `ok` 为 `false`，根据 `errors` 精准定位漏掉的「逻辑五问」字段、越界行号、未入图文件/章节、未加标签的菱形分支或未对账的 `high_priority_scopes`，修正 `/tmp/skill_model.json` 后重跑第 4–5 步，直至 `"ok": true` 且 `errors == []`。
- 若目标为多 Skill 大型复杂系统，可在硬门禁通过后派发一个只读 `research` 子代理对照原 `SKILL.md` 做独立语义复核，确保没有任何隐性业务规则遗漏。

交付回复中附上可点击的 `file://` 链接，简明汇报：画布节点/菱形分支/Subagent 数、模拟场景数、收录的字段与文件总数、第三方依赖结论，以及 `verify_html.py` 的 `coverage` 实测指标。
