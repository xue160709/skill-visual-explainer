---
name: skill-visual-explainer
description: >-
  Generate an interactive, offline self-contained HTML visualization canvas to explain
  any Agent Skill, multi-skill system, or script-backed workflow. Use when the user asks
  to visually explain a Skill's end-to-end flow, causal logic, conditional branches,
  subagent topology, produced fields/contracts, Skill markdown instructions/prompts,
  code files, libraries, and exact source line ranges.
---

# `skill-visual-explainer`：Agent Skill 深度拆解与交互架构编译器

将任意单/多 Agent Skill（含 `SKILL.md`、`references/*.md`、`agents/*.md`、配置文件与 Python/JS/TS/Shell 脚本）深度拆解并编译为**离线自包含的交互式 HTML 架构画布** + **极简 AI 排障摘要 Markdown**。

> **核心目标：首轮即把目标 Skill 的内部细节尽可能彻底挖出来！**
> 确定性脚本已包揽「全仓行号/AST/深层结构挖掘、文件与依赖卡片生成、函数行段回填、SVG 零重叠与跨泳道走廊布线、六项门禁校验」；**你只需阅读 [references/model-schema.md](./references/model-schema.md)，将 100% 精力投入深挖目标 Skill 的内部思考机制、分流支路、生成槽位、校验规则并写入 `skill_model.json`，严禁手写 HTML/CSS/JS，严禁把核心业务细节折叠成笼统黑盒。**

---

## 全量细节深挖五大准则与建模原则（写 `skill_model.json` 前必读）

1. **内部思考框架与多槽位生成链必上画布（禁压成 1 个“编写内容”黑盒）**
   - 当 `SKILL.md` 或 `references/*.md` 定义了**内部思考推导框架**（如「动手前 5 问契约」、「三步诊断法」）或**多槽位/多模块装配结构**（如「页面 6 大槽位」、「报告 5 大章节」）时，**必须拆成独立泳道与串联/并联节点画在 SVG 画布上**，并在节点副标题与抽屉中列出具体问题、字数/数量量化硬指标，严禁只画一个“编写组件”框把细节藏进抽屉。
   - **区分两类颗粒度**：业务层面的「思考问题链、分类模板、装配槽位、生命周期支路、审计维度」**宁拆勿糊，全部上画布**；仅有代码底层的字符串拼接/正则解析等纯辅助小函数才聚合进所属步骤节点的 `code_refs[].symbols`。

2. **并列品类 / 模式枚举（`N` 类）必须 `1:1` 独立展开（严禁私自合并成 2 框）**
   - 凡 `detail_excavation.parallel_groups` 或文档中定义了 `N` 种并列业务品类/架构模式/执行策略（例如 5 大术语品类、3 种部署模式、2 套批处理强弱模型策略），且各有专属规则、模板或标杆参考时，必须由 `diamond` 路由节点分叉出 **`N` 个独立并行节点（`row: 0..N-1`）**，逐一写明各自的判断标准、核心写法与典型反例，**严禁为了省事把 5 类揉成 2 个混合框**。

3. **全生命周期与条件准入/豁免支路必画全（覆盖边缘与可选闭环）**
   - 主动排查 `detail_excavation.conditional_sections` 与全仓文档，把以下支路显式画成 `diamond` 分支或子路径：
     - **入口双态分流**：如「新建注册（改枚举/路由/索引） vs 存量原地演进」、「单任务精作 vs 批量强弱模型分层派发」；
     - **条件组件准入与豁免**：如「何时必须做交互微实验 vs 哪几类明确不做（降级为反例对比卡）」；
     - **工程防护与可选复核支路**：如「修改共享样式/公共基建时的存量回归抽查与生产构建门禁」、「关联数据二次覆写闭环」、「高复杂度下的可选独立 Subagent 验收复测回环」。

4. **重型门禁/审计脚本必须按检查维度“拆箱”展示**
   - 当 `detail_excavation.script_audit_checks` 检出某个校验脚本包含多项硬规则（如 `>= 8` 项 `check(...)` 或多类校验器）时，用 `isolation_boxes` 框出「确定性硬门禁隔离区」，并按检查职责拆成 **2–4 个具体门禁节点**（例如：① 结构/字数深度门、② 样式防泄漏与色板门、③ 关联数据与条件专项门），在 `clauses[]` 与 `step_fields[]` 中悉数列出量化阈值（如 `≥4节且≥600字`、`0 裸 #hex`、枚举合法集合 `enum_sets`）。
   - 清单型细则（如 18 条反模式清单、语义色板映射表、JSON Schema 必填键）无需每条画一个框，但必须 **100% 无省略摊派**进对应槽位/门禁节点的 `redlines[]`、`clauses[]` 与 `step_fields[]`。

5. **紧凑多泳道网格排版与零手抄元数据准则**
   - **纵向分阶段泳道 + 每泳道重置 `col: 0`**：复杂 Skill 按认知阶段拆成 3–6 条纵向泳道；**进入下一条泳道时务必将起始节点重置回 `col: 0` 从左起排**（编译器内置跨泳道走廊折返布线，会自动沿泳道间隙平滑连线，严禁把 `col` 一路累加到 `15+` 导致画布拉成超宽对角线）。
   - **主干通配场景省 Token**：所有场景共经的主干边直接写 `"scenarios": ["*"]`，编译器会自动按上下游可达性展开为全部途经具象场景 ID，仅在分叉边与回环边上写具体场景 ID。
   - **零手抄客观真源**：传入 `--inventory` 自动生成视图 3 文件卡片、自动为裸函数名回填 `[Lxx-Lyy]`、自动将各节点 `step_fields[]` 去重汇总至视图 2。

---

## 建模定稿前必过：反折叠五问自检须知

落盘 `/tmp/skill_model.json` 前，对照 `/tmp/skill_inventory.json` 的 `detail_excavation` 逐条自问（任一答“是”必须当场补齐节点，不等用户追问）：
1. **查 `references/*.md` 挂载与细粒度行段**：是否每份参考文档都已按具体章节行段（而非整篇 `L1-LN`）拆解到了对应画布节点？
2. **查内部思考法与内容生成槽位**：文档教用户/Agent“怎么想、分哪几块写”的步骤，画布上是否一眼能看到完整链条，而不是缩成 1 个黑盒框？
3. **查 `parallel_groups` 并列分类**：原规范有 `N` 类场景/品类/模式时，画布是否老老实实画出了 `N` 个并行节点而非私自合并？
4. **查生命周期首尾支路**：新建 vs 修改、何时做 vs 何时豁免不做、改公共文件回归抽查、可选独立复核等支路是否无一遗漏？
5. **查 `script_audit_checks` 与枚举常量**：脚本究竟查了哪几类硬指标、用了哪些 `enum_sets` 合法值集合，画布与抽屉是否已全部摊开？

---

## 标准四步工作流

> 下方 `<skill-dir>` 指**本 `SKILL.md` 所在的目录**（如 `.agents/skills/skill-visual-explainer`、`~/.gemini/config/skills/skill-visual-explainer` 等）。若用户未指定输出位置，优先将产物输出到当前会话产物目录或 `/tmp/`，避免污染目标仓库 Git 工作区。

### 第 1 步：确定性扫描目标仓库（一次性挖出章节、分类组、槽位表与脚本检查项）

```bash
python3 <skill-dir>/scripts/scan_skill_repo.py \
  <目标 Skill 目录或仓库根目录> \
  --out /tmp/skill_inventory.json
```

直接从 `/tmp/skill_inventory.json` 读取确定性真源与深挖线索：
- **`detail_excavation`（建模深挖核心清单，必读）**：
  - `parallel_groups[]`：文档中的并列模式/品类/阶段同级标题组（直接对应画布并行分叉或串联槽位）；
  - `numbered_lists[]`：`>= 3` 项的有序思考问题链或分步指令（如 5 问契约、4 步注册流）；
  - `structured_tables[]`：槽位职责表、条件准入表、色板/契约映射表；
  - `conditional_sections[]`：含“何时/不做/新增/批量/回退/独立验收”等条件语义的章节；
  - `script_audit_checks[]`：脚本中逐条提取的 `check(...)` 门禁项与 `enum_sets` 枚举常量集合。
- **`markdown_files[]`、`python_scripts[]`、`other_scripts[]`、`config_files[]`**：精确总行数、`#/##/###` 章节 `Lstart-Lend`、函数 AST 范围、标准库/第三方库/内部模块分类与 YAML/JSON 顶层键；
- **`branch_signals.high_priority_scopes[]` & `subagents`**：高优业务路由作用域与子代理定义/派发点。

### 第 2 步：精读全量核心源码，逐项对齐深挖清单

按顺序精读目标仓库源文件（严禁只读 `SKILL.md` 漏读 `references/*.md` 或脚本）：
1. 精读 `SKILL.md`、`agents/*.md` 与**全部 `references/*.md`**，将每份参考文档中的思考框架、品类规则、槽位要求、反模式红线逐一映射到拟建的泳道与节点；
2. 精读全部脚本与配置文件，摸清每个 CLI 参数、环境变量、合法枚举集、硬门禁失败退出码与打回重修路径；
3. 识别目标属于哪类混合原型（知识规范型 / CLI 工具编排型 / 数据流水线型 / 多智能体协作型），合理设置 `meta.view2_label`（如 `"槽位、检查项与契约字典"`）。

### 第 3 步：按契约编写结构化模型 `skill_model.json`

阅读并严格遵循 [references/model-schema.md](./references/model-schema.md) 生成 `/tmp/skill_model.json`：
- 按认知阶段划分 `swimlanes`（每条新泳道重置 `col: 0`），用 `isolation_boxes` 标出上下文隔离区或零 AI 硬门禁区；
- 设计覆盖全部分叉与异常打回闭环的具象连通 `scenarios`（主干共享边可用 `"scenarios": ["*"]` 简写）；
- 按节点形态分级写透 `why_exists`、`executor_boundary`、`io`、`skill_logic`、`failure_handling`、`step_fields` 与 `redlines`，过一遍上方「反折叠五问自检须知」。
- **局部增量迭代原则**：若后续需增补节点或修正文案，优先用 `edit_file` 或小型 Python patch 脚本增量修改 `/tmp/skill_model.json`，严禁每次重吐数千行完整 JSON。

### 第 4 步：一键编译并运行六项硬门禁校验（`ok == true` 且 `errors == []` 方可交付）

```bash
python3 <skill-dir>/scripts/build_visual_html.py \
  /tmp/skill_model.json \
  --out <输出路径.html> \
  --out-md <可选极简流程摘要.md> \
  --inventory /tmp/skill_inventory.json \
  --source-root <目标 Skill 目录或仓库根目录> \
  --verify
```

- `--verify` 会在编译落盘后**同进程立即执行 `verify_html.py` 全部六项硬门禁**（零外部 CDN、`node --check` JS 语法、分级逻辑与反省略词、场景连通性与 SVG 零重叠、行段与 AST 函数范围真伪、`SKILL.md` + `references/*.md` + 脚本 100% 入图与反整篇笼统引用对账），同时输出 `deep_excavation_warnings_count` 深挖预警（单独复检亦可运行 `python3 <skill-dir>/scripts/verify_html.py <输出路径.html> --inventory /tmp/skill_inventory.json`）。
- 若 `errors` 非空，修清错误；若 `warnings` 提示某份分类规范或重型审计脚本仅绑了 1 个节点，主动核查是否应进一步拆箱展开，重跑本命令直至 `ok == true`。

交付回复中附上可点击的 `file://` 链接，简明汇报画布泳道/节点/分支数、模拟场景数、深挖展开的核心机制（思考框架/槽位/品类/门禁维度）、收录的契约与文件数及实测校验结果。
