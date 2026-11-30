# `skill_model.json` 结构化建模契约（`model-schema.md`）

> **单一真源定位**：本文件是编写 `skill_model.json` 的**唯一建模参考**。HTML/CSS/SVG 样式已内置于 `scripts/canvas_template.html` 与 `scripts/build_visual_html.py`，你只需专注因果拆解、职责边界与拓扑建模。

---

## 1. 质量引导与硬门禁红线（与 `verify_html.py` 100% 对齐）

### 1.1 按节点形态分级要求（拒绝无效凑字数填空）

- **执行类节点（`shape` 为 `"rect"` | `"capsule"` | `"subagent"`）**必须答齐五项实质内容：
  1. **`why_exists`（`>= 20` 字符）**：点破本步解决的具体工程问题及**反事实后果**（若删掉或合并它，下游会出现什么具体故障？）。
  2. **`role` + `executor_boundary`（`>= 12` 字符）**：写明哪部分由确定性脚本锁死，哪部分交由 AI 语义判断。
  3. **`io.input`（非空）+ `io.output`（`>= 12` 字符）**：写明上游传入的具体文件/参数，以及本步新增、过滤或落盘的实质产物变化（无需再拆重复的 `data_delta`，仅在需额外补充字段级差异时选填 `io.data_delta`）。
  4. **`skill_logic`**：包含精确到行段的 `entry_ref`（`"文件:L起-L止"`）、核心规则条款 `clauses[]`（`>= 1` 条，可在行内带 `文件:L起-L止` 自动渲染为可点击原文胶囊）、以及真实 **Prompt 骨架或标准 CLI 命令** `prompt_or_cmd`（非空）。`subagent` 节点必填完整 `subagent_contract`。
  5. **`failure_handling`（`>= 10` 字符）**：说明报错、越界或门禁不通过时的阻断/降级/回环路径。

- **条件路由菱形节点（`shape: "diamond"`）**聚焦分支逻辑，免填冗余 Prompt 与凑数 IO：
  1. **`predicate`（`>= 10` 字符）**：精确的路由/门禁判定条件（可附 `文件:L起-L止`）；
  2. **`why_exists`（`>= 12` 字符）**：说明为什么要在此处分叉；
  3. **`skill_logic.entry_ref`**：分支规则所在的文件行段 `文件:L起-L止`；
  4. **出边拓扑约束**：必须有 **`>= 2` 条均带非空 `label` 的出边**。

### 1.2 反同义反复示例（Anti-Tautology Guide）

- ❌ **禁止水话复读**（字数够但零信息量）：
  - `"why_exists": "这一步用于运行扫描脚本生成 JSON 文件，如果删掉这一步下游就没有扫描 JSON 可用了。"`
  - `"executor_boundary": "由脚本执行扫描逻辑并输出结果。"`
- ✅ **推荐高信噪比写法**（直击机制与边界）：
  - `"why_exists": "用 AST 静态扫描预先锁定文件总行数与函数起止行号真源；若跳过让 LLM 凭记忆写行号，长脚本下必然出现行号偏移幻觉且无法对账。"`
  - `"executor_boundary": "scan_skill_repo.py 100% 确定性提取行号、import 分类与路由作用域；AI 零参与，严禁手工篡改产出的 inventory 真源。"`

### 1.3 四条确定性硬红线

1. **严禁省略占位词**：任何描述文本中不得出现 `"..."`、`"省略"`、`"其余略"`、`"同上"`、`"以此类推"`、`"TODO"`、`"TBD"`、`"待补充"`。
2. **行号与符号行段真伪核验**：所有 `file:Lstart-Lend` 必须源自 `skill_inventory.json` 且不越界；`code_refs[].symbols` 引用的函数行段必须与 AST 实测函数范围重合（**推荐直接写裸函数名如 `"scan_root()"`，由编译器自动回填精确 `[Lxx-Lyy]`**）。
3. **路径模拟器连通性约束**：每条有向边至少绑定 1 个具象 `scenarios` ID（非 `"all"`），且**每个具象场景激活的边必须构成从工作流入口节点出发的连续连通路径**（严禁出现与入口断开的半空孤立飞线）。
4. **核心资产与路由作用域 100% 覆盖**：所有 `SKILL.md`（及其工作流 `##` 章节）、`agents/*.md` 与核心脚本必须绑定到至少 1 个画布节点；`skill_inventory.json` 中的高优路由作用域 `high_priority_scopes[]` 必须映射到节点 `code_refs` 或在 `high_priority_branch_ledger` 说明。

---

## 2. 七大语义角色色（用于 `swimlanes` / `nodes` / `edges` 的 `role`）

| `role` 值 | 视觉语义 | 适用场景 |
| --- | --- | --- |
| `"prep"` | 天蓝 · 确定性预处理 | 无模型调用的仓库扫描、文件解析、索引构建、数据清洗 |
| `"ai"` | 靛蓝 · AI 语义推理 | 主 Agent 阅读理解、因果归纳、生成结构化模型或代码 |
| `"branch"` | 紫色 · 条件路由决策 | `diamond` 分流判断、多模式选择、按条件挂载子规范 |
| `"subagent"` | 青绿 · Subagent 协作 | 独立子代理角色卡、并发 Worker 子泳道、派发与回传边 |
| `"gate"` | 翠绿 · 确定性门禁/编译 | 确定性编译器、Schema 预检、完整性硬校验与后处理修复 |
| `"sink"`（或 `"cat"`） | 琥珀 · 下游汇总/落盘 | 最终产物交付、报告导出、数据库写入或下游 Skill 消费 |
| `"danger"` | 玫红 · 异常回退/拦截 | 门禁报错打回弧线（`style: "loopback"`）、超时终止或阻断 |

---

## 3. 顶层 `skill_model.json` 精简结构（零重复手抄版）

编译器 `build_visual_html.py` 会对未知键名（拼写错误）执行严格预检报错，请严格使用以下键名：

```json
{
  "meta": {
    "title": "skill-visual-explainer 端到端编译与门禁画布",
    "view2_label": "字段与契约字典",
    "target_root": "/abs/path/to/target-skill",
    "third_party_summary": "零第三方依赖（100% Python 标准库）",
    "unreferenced_utility_files": []
  },
  "swimlanes": [
    { "id": "lane-main", "title": "主工作流泳道：扫描 → 建模 → 编译 → 门禁", "role": "ai" },
    { "id": "lane-sub",  "title": "可选复核子泳道：独立语义审计", "role": "subagent" }
  ],
  "isolation_boxes": [
    {
      "id": "iso-clean-verify",
      "title": "只读语义复核隔离区（仅喂原 SKILL.md 与产物，不传建模草稿推理过程）",
      "node_ids": ["n-sub-review"]
    }
  ],
  "scenarios": [
    { "id": "all",        "label": "🗺️ 全景架构",     "desc": "展示全部主干步骤、门禁判定、打回闭环与可选子代理复核" },
    { "id": "happy-path", "label": "✅ 一次通过路径", "desc": "扫描真源 → 编写模型 → 编译 HTML → 六项门禁全绿交付" },
    { "id": "gate-retry", "label": "🛡️ 门禁拦截重修", "desc": "校验器检出越界行号或断头场景 → 回跳修正模型重新编译" }
  ],
  "nodes": [ ... ],
  "edges": [ ... ],
  "file_annotations": {
    "SKILL.md": "Skill 主入口：定义四大建模引导原则与标准五步工作流",
    "references/model-schema.md": "skill_model.json 唯一结构化契约与分级门禁规范",
    "scripts/scan_skill_repo.py": {
      "purpose": "确定性仓库扫描器：AST 提取行号、函数范围、依赖分类与高优路由作用域",
      "data_assets": []
    }
  },
  "high_priority_branch_ledger": []
}
```

> **省力机制说明**：
> - **视图 3 自动构建**：传入 `--inventory` 时，编译器自动从 `skill_inventory.json` 提取全量核心文件的真实 `span ("L1-LN")`、`lines`、`group`、依赖数组与默认章节/函数 `highlights[]`，并与 `file_annotations` 合并生成 `repo_files[]`（你仍可显式传 `repo_files[]` 覆盖自定义项，但无需手抄行号）。
> - **视图 2 单点维护**：各步骤节点 `step_fields[]` 会自动去重汇总为全局视图 2 表格；仅在存在跨步骤全局公共契约时，才需额外补充顶层 `fields[]`。

---

## 4. `nodes[]` 节点规范

### 4.1 常规执行节点示例（`"rect"` / `"capsule"` / `"subagent"`）

```json
{
  "id": "n-scan",
  "lane": "lane-main",
  "col": 0,
  "row": 0,
  "shape": "rect",
  "role": "prep",
  "badge": "STEP 1 · 确定性底座",
  "title": "扫描目标仓库真源",
  "subtitle": "提取实测行号、AST 符号\n与高优业务路由作用域",
  "why_exists": "预先将全仓文件总行数、章节范围与 AST 函数边界固化为 JSON 真源；若跳过此步让模型凭印象填行号，长文件必然产生越界或错位幻觉。",
  "executor_boundary": "scan_skill_repo.py 纯标准库确定性扫描；AI 仅读取输出真源，不介入提取逻辑。",
  "io": {
    "input": "目标 Skill 目录或仓库根路径",
    "output": "生成 /tmp/skill_inventory.json（含 markdown_files、python_scripts、schema_definitions、high_priority_scopes）"
  },
  "failure_handling": "目标路径不存在时返回退出码 1 阻断后续流程；单文件 Python 语法损坏时记录 [SyntaxError] 不中断全仓扫描。",
  "skill_logic": {
    "entry_ref": "SKILL.md:L41-L55",
    "reference_refs": [],
    "subagent_contract": null,
    "clauses": [
      "必须先运行扫描器获取实测 Lstart-Lend 真源，严禁凭文件名猜测内容（SKILL.md:L41-L55）"
    ],
    "prompt_or_cmd": "python3 <skill-dir>/scripts/scan_skill_repo.py <target_dir> --out /tmp/skill_inventory.json"
  },
  "step_fields": [
    {
      "path": "summary.high_priority_scope_count",
      "type": "integer",
      "writer": "脚本",
      "desc": "剔除底层异常/CLI 参数噪音后的高优业务路由作用域总数"
    }
  ],
  "code_refs": [
    {
      "file": "scripts/scan_skill_repo.py",
      "purpose": "遍历仓库提取 Markdown 章节、AST 函数行号、Schema 与业务路由信号",
      "symbols": ["scan_root()", "scan_markdown()", "scan_python()"]
    }
  ],
  "redlines": [
    "禁止跳过扫描手编 Lxx-Lyy 行号"
  ]
}
```

- `step_fields[].writer` 枚举：`"AI"` | `"脚本"` | `"派生"` | `"用户"`。

### 4.2 轻量路由/门禁菱形节点示例（`"shape": "diamond"`）

```json
{
  "id": "n-gate-ok",
  "lane": "lane-main",
  "col": 4,
  "row": 0,
  "shape": "diamond",
  "role": "branch",
  "badge": "GATE · 准出判定",
  "title": "六项门禁全绿？",
  "subtitle": "ok == true &\nerrors == []",
  "why_exists": "拦截漏填节点、断头模拟路径与越界行号，防止带缺陷的 HTML 直接流入交付。",
  "predicate": "verify_html.py 返回 ok == true 且 errors == []（SKILL.md:L80-L92）",
  "skill_logic": {
    "entry_ref": "SKILL.md:L80-L92"
  }
}
```

### 4.3 Subagent 节点契约与四边拓扑规范（当目标含子代理时必填）

当 `shape == "subagent"` 或 `role == "subagent"` 时，`skill_logic.subagent_contract` 必须包含全部 7 个字段：

```json
"subagent_contract": {
  "agent_name": "evidence-auditor",
  "definition_ref": "agents/evidence-auditor.md:L1-L64",
  "dispatch_via": "invoke_subagent (parallel fan-out)",
  "permissions": "read-only",
  "workspace_mode": "inherit",
  "context_passed": "单篇拆解草稿 JSON + 原文切片（不传主会话历史防锚定）",
  "return_contract": "返回逐条证据核验结果 JSON（含失配行号列表）"
}
```

画布连线需表达完整协作闭环：① **父→子派发边**（标注调用方式与传入任务片）→ ② **并发轨道**（多 Worker 纵向排在 `row: 0, 1...`）→ ③ **子→父回传边**（`style: "dashed"`，标注返回契约）→ ④ **可选异常终止/重试边**（`role: "danger", style: "loopback"`）。

---

## 5. `edges[]` 与 `high_priority_branch_ledger[]`

```json
{
  "id": "e-gate-retry",
  "from": "n-gate-ok",
  "to": "n-author-model",
  "role": "danger",
  "style": "loopback",
  "label": "errors != [] 打回修正",
  "scenarios": ["gate-retry"]
}
```

- `style` 枚举：`"solid"`（正常主干流向）| `"dashed"`（跨步数据直传 / Subagent 回传）| `"loopback"`（自动从泳道底部绕行的回退弧线）。
- `high_priority_branch_ledger[]`：若 `skill_inventory.json` 中的某个 `high_priority_scopes[]` 尚未出现在任何节点 `code_refs[].symbols` 中，在此显式归属到对应画布节点 ID，或标记为 `"internal_guard"` 并附 `>= 8` 字原因说明：
  ```json
  {
    "scope": "scripts/scan_skill_repo.py::_extract_python_io_signals",
    "span": "L325-L358",
    "mapped_node": "n-scan",
    "note": "按 open() 模式字符 w/a/x 区分读写信号，归属仓库扫描步骤"
  }
  ```
