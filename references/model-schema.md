# `skill_model.json` 结构化逻辑契约（`model-schema.md`）

> **设计目的**：将「重脑力的流程与逻辑拆解」与「重体力的 HTML/CSS/SVG/JS 样板代码」彻底解耦。Agent 只需把 100% 输出预算投入编写严谨的 `skill_model.json`，再调用 `scripts/build_visual_html.py` 即可确定性编译出符合 `design-system.md` 的离线交互画布，并接受 `scripts/verify_html.py` 的逐项硬校验。

---

## 1. 完整性与零省略红线

1. **禁止任何省略占位词**：非代码块的描述文本（`why_exists`、`data_delta`、`clauses`、字段 `desc`、文件 `purpose`）严禁出现 `"..."`、`"省略"`、`"其余略"`、`"其余字段略"`、`"同上"`、`"以此类推"`、`"TODO"`、`"TBD"`。
2. **每个画布节点必须答齐「逻辑五问」**：
   - **Q1 为什么存在（`why_exists`）**：这一步解决什么问题？如果删掉或合并它，会导致什么具体故障（如幻觉直入下游、上下文污染、缺字段崩溃）？（不少于 20 字）
   - **Q2 谁来执行、边界在哪（`role` + `executor_boundary`）**：明确归类为 `prep`（确定性预处理）/ `ai`（LLM 推理）/ `branch`（条件路由）/ `subagent`（独立子代理）/ `gate`（确定性门禁或修复）/ `cat`（下游汇总或落库），并写清**代码锁死什么 vs 模型判断什么**。
   - **Q3 数据怎么变形（`io.input` + `io.output` + `io.data_delta`）**：禁止笼统写“输入 JSON → 输出 JSON”，必须写明上游传入的具体文件/字段，以及本步新增、修改、过滤或派生的实质状态变化（`data_delta` 不少于 15 字）。
   - **Q4 遵循哪条规范与真实指令（`skill_logic`）**：精确到 `文件:L起-L止` 的归属章节、加载的 `references/*.md`、核心规则条款 `clauses[]`（至少 2 条）、以及实际下发的 **Prompt 骨架或标准 CLI 命令** `prompt_or_cmd`。
   - **Q5 分支判据与失败闭环（`failure_handling` + `predicate`）**：本步遇到异常或门禁不通过时怎么走（阻断退出 / 降级兜底 / 回跳哪一步重试）？若是 `diamond` 菱形节点，必填 `predicate`（精确判据及代码/文档行号）且至少有 **2 条带 `label` 的出边**。
3. **行号必须 100% 源自 `skill_inventory.json`**：所有 `file:Lstart-Lend` 必须 `1 <= start <= end <= 文件真实总行数`，越界或编造直接报错。
4. **全路径模拟覆盖**：画布上的**每一条有向边（含打回虚线与 Subagent 回传边）**都必须至少被 1 个具体的 `scenarios`（非 `all`）覆盖，确保读者点击顶部场景按钮能演练每一条真实分支。

---

## 2. 顶层 JSON 结构速览

```json
{
  "meta": {
    "title": "hci-paper-analyze 端到端架构与字段流转画布",
    "subtitle": "点击任意节点查看「逻辑五问」、真实 Prompt、精确 Lxx-Lyy 行号与完整产出字段",
    "target_root": "/abs/path/to/skill",
    "third_party_summary": "零第三方 Python 依赖（100% 标准库）"
  },
  "swimlanes": [
    { "id": "lane-main", "title": "主工作流泳道：单篇拆解与硬门禁", "role": "ai" },
    { "id": "lane-sub",  "title": "Subagent 协作子泳道：并发审计与隔离执行", "role": "subagent" }
  ],
  "isolation_boxes": [
    {
      "id": "iso-pass1",
      "title": "Pass 1 上下文隔离区（仅喂原文切片，屏蔽历史结论防锚定）",
      "node_ids": ["n-extract", "n-audit"]
    }
  ],
  "scenarios": [
    { "id": "all", "label": "🗺️ 全景架构", "desc": "展示全部主干步骤、条件分流、Subagent 派发与门禁回环" },
    { "id": "happy", "label": "✅ 标准通过路径", "desc": "输入合法 → 主链路推理 → 确定性门禁一次通过落盘" },
    { "id": "branch-sys", "label": "🔀 系统类路由分支", "desc": "命中系统构建类特征，加载系统专属评估维度与子代理" },
    { "id": "gate-retry", "label": "🛡️ 门禁拦截打回", "desc": "行号/枚举校验失败 → 携带错误定位回跳修复步骤重跑" }
  ],
  "nodes": [ ... ],
  "edges": [ ... ],
  "fields": [ ... ],
  "repo_files": [ ... ],
  "high_priority_branch_ledger": [ ... ]
}
```

---

## 3. `nodes[]` 节点规范（支持网格自动排布，零重叠）

你无需心算像素坐标！只需指定所属泳道 `lane`、横向列号 `col`（`0, 1, 2...` 从左到右）和泳道内纵向行号 `row`（`0, 1, 2...` 从上到下，支持 `0.5` 等小数居中对齐），渲染器会自动计算不重叠的精确 SVG 坐标并撑开泳道高度（也支持可选传入 `x`, `y`, `w`, `h` 手动覆盖）。

```json
{
  "id": "n-route",
  "lane": "lane-main",
  "col": 1,
  "row": 0,
  "shape": "diamond",
  "role": "branch",
  "badge": "STEP 2 · 路由决策",
  "title": "论文类型分流？",
  "subtitle": "按贡献形态匹配\n专属评估契约",
  "why_exists": "不同类型论文（系统工具 vs 实证研究）的真创新判据截然不同；若不先分流直接套同一套 Prompt，会把扎实的实证发现误判为缺乏技术深度。",
  "executor_boundary": "AI 依据 SKILL.md 判据做四分类路由，下游脚本 verify_record.py 硬校验 paper_type 枚举合法性。",
  "predicate": "依据 paper_type ∈ {system, empirical, method, theory} 分流（SKILL.md:L42-L68）",
  "io": {
    "input": "PDF 元数据与摘要/导言切片（sections.abstract, intro）",
    "output": "确定 paper_type 枚举值与对应专项检查清单句柄",
    "data_delta": "写入顶层 routing.paper_type 与 routing.rationale，决定下一步挂载哪份 references 子规范。"
  },
  "failure_handling": "若混合型论文无法单一归类，按主贡献选主类并在 secondary_type 记录副类；枚举非法则在 Step 5 门禁报错打回。",
  "skill_logic": {
    "entry_ref": "SKILL.md:L42-L68",
    "reference_refs": ["references/type-routing.md:L1-L94"],
    "subagent_contract": null,
    "clauses": [
      "严禁仅凭标题关键词猜测类型，必须核对实验章节结构与贡献声明（SKILL.md:L48-L55）",
      "路由结果必须同步决定防灌水严谨度表的必填子项（references/type-routing.md:L60-L94）"
    ],
    "prompt_or_cmd": "请阅读摘要与贡献声明，严格在 system / empirical / method / theory 中判定主类型，并给出原文句子依据。"
  },
  "step_fields": [
    { "path": "routing.paper_type", "type": "enum(system|empirical|method|theory)", "writer": "AI", "desc": "论文主类型路由结果，驱动下游专项评估维度" },
    { "path": "routing.rationale", "type": "string", "writer": "AI", "desc": "判定该类型的一句话原文证据说明" }
  ],
  "code_refs": [
    {
      "file": "scripts/validate_v6.py",
      "span": "L1-L210",
      "purpose": "校验路由枚举值与对应类型必填块是否齐全",
      "symbols": ["check_routing_contract() [L58-L96]"]
    }
  ],
  "redlines": [
    "禁止填写枚举表之外的自定义类型名",
    "禁止在未读取方法与实验章节前提前锁定 empirical/system"
  ]
}
```

- **`shape` 可选值**：
  - `"rect"`：常规执行步骤（圆角矩形）
  - `"diamond"`：条件判断 / 门禁分叉（`<polygon>` 菱形，**必须 `out_degree >= 2` 且填写 `predicate`**）
  - `"capsule"`：并行分叉轨道胶囊（`rx="14"`）
  - `"subagent"`：Subagent 独立角色卡（青绿双边框，**必须填写 `skill_logic.subagent_contract`**）
- **当涉及 Subagent 时，`skill_logic.subagent_contract` 必填结构**：
  ```json
  "subagent_contract": {
    "agent_name": "evidence-auditor",
    "definition_ref": "agents/evidence-auditor.md:L1-L64",
    "dispatch_via": "invoke_subagent (parallel fan-out)",
    "permissions": "read-only",
    "workspace_mode": "inherit",
    "context_passed": "单篇拆解草稿 JSON + PDF 原文页码索引（不传主会话历史）",
    "return_contract": "返回逐条证据核验结果 JSON（含行号/页码失配列表）"
  }
  ```

---

## 4. `edges[]` 有向边与路径绑定规范

```json
{
  "id": "e-gate-fail",
  "from": "n-gate",
  "to": "n-extract",
  "role": "danger",
  "style": "loopback",
  "label": "errors != [] 打回重修",
  "scenarios": ["gate-retry"]
}
```

- `role`：`prep` | `ai` | `branch` | `subagent` | `gate` | `cat` | `danger`
- `style`：`"solid"`（正常主干）| `"dashed"`（跨步数据直传 / Subagent 回传）| `"loopback"`（向上或下方绕行的红色回退弧线，自动避开中间节点不穿模）
- `scenarios`：该连线激活的场景 ID 数组（全景 `"all"` 会自动点亮全部连线，此处填具体业务场景 ID，**不能为空数组**）。

---

## 5. `fields[]`、`repo_files[]` 与 `high_priority_branch_ledger[]`

- **`fields[]`（视图 2 完整字段字典）**：收录目标 Skill 产出的全部结构化字段（若目标 Skill 不产出 JSON/DB 表，则收录其核心产物文件/状态契约项，不可留空）：
  ```json
  {
    "path": "pain_points[].severity",
    "step_id": "n-extract",
    "type": "enum(blocker|major|minor)",
    "writer": "AI",
    "desc": "用户痛点严重度分级，需绑定原子证据句"
  }
  ```
  （注：`writer` 严格取 `"AI"` | `"脚本"` | `"派生"`；若节点 `step_fields` 已写过的字段，`build_visual_html.py` 会自动合并去重到全局 `fields[]`，你只需确保全集无遗漏。）

- **`repo_files[]`（视图 3 代码库与行号矩阵）**：必须 100% 覆盖 `skill_inventory.json` 中的全部 `SKILL.md`、`references/*.md`、`agents/*.md`、配置文件与非测试脚本：
  ```json
  {
    "file": "SKILL.md",
    "group": "skills_md",
    "span": "L1-L142",
    "lines": 142,
    "purpose": "Skill 主入口：定义五步工作流、类型路由判据与交付门禁红线",
    "third_party_libs": [],
    "std_libs": [],
    "internal_modules": [],
    "data_assets": ["references/type-routing.md"],
    "highlights": [
      "核心红线 [L15-L28]",
      "阶段一：预处理与路由 [L30-L68]",
      "阶段二：证据拆解与门禁 [L70-L142]"
    ]
  }
  ```
  - `group` 标准值：`"skills_md"`（`📜 Skills & 规范 MD`）、`"subagents_md"`（`🤖 Subagents 定义`）、`"configs"`（`📊 共享词表与配置`）、或脚本目录名如 `"scripts"`（`💻 scripts/ 脚本`）。

- **`high_priority_branch_ledger[]`（高优分支对账单）**：对照 `skill_inventory.json` 中的 `high_priority_scopes[]`，逐项声明归属的画布节点 ID（或标明 `"internal_guard"` 底层防御检查及原因），确保零隐瞒业务分支：
  ```json
  {
    "scope": "scripts/validate_v6.py::check_routing_contract",
    "span": "L58-L96",
    "mapped_node": "n-gate",
    "note": "枚举非法或缺少对应类型必填块时返回非 0 并触发打回闭环"
  }
  ```
