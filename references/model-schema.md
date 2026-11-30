# `skill_model.json` 结构化建模契约（`model-schema.md`）

> **单一真源定位**：本文件是编写 `skill_model.json` 的**唯一建模参考**。HTML/CSS/SVG 视觉样式与跨泳道走廊布线已固化在 `scripts/canvas_template.html` 与 `scripts/build_visual_html.py` 中，你只需专注**把目标 Skill 的内部细节无遗漏挖出来并准确建模**。

---

## 1. 质量引导与硬门禁红线（与 `verify_html.py` 100% 对齐）

### 1.1 利用 `skill_inventory.json -> detail_excavation` 做首轮深挖

打开 `/tmp/skill_inventory.json` 后，先看顶层 `detail_excavation` 字段，将其逐项转化为画布结构：
- **`parallel_groups[]`（同级并列组）**：若某章节下有 `N >= 3` 个同级品类/模式/阶段子标题（如 5 类术语原型、2 种批量构建模式），由 `diamond` 分叉出 `N` 个并行节点（`row: 0..N-1`）或串联阶段节点，严禁私自合并删减。
- **`numbered_lists[]`（有序推导/步骤链）**：如动手前 `5 问契约`、新建术语 `4 步注册流`，拆为独立节点或在对应阶段泳道展开，逐条写入 `clauses[]` 与 `step_fields[]`。
- **`structured_tables[]`（结构化契约/槽位表）**：如页面 `6 大槽位表`、条件准入表、色板 Token 表，将核心装配槽位拆为画布节点，将枚举/映射细则无遗漏录入 `step_fields[]`。
- **`conditional_sections[]`（条件/边缘章节）**：凡标题含“何时/不做/新增/批量/回退/独立验收”的章节，必须在画布上画出对应的 `diamond` 判断支路或回环边。
- **`script_audit_checks[]`（脚本硬门禁明细）**：若脚本含 `>= 8` 项检查（`checks[]`）或 `enum_sets` 合法值集合，用 `isolation_boxes` 包裹并按检查维度拆成 2–4 个门禁节点，写明具体量化阈值与枚举项。

### 1.2 按节点形态分级要求（拒绝无效凑字数填空）

- **执行类节点（`shape` 为 `"rect"` | `"capsule"` | `"subagent"`）**必须答齐五项实质内容：
  1. **`why_exists`（`>= 20` 字符）**：点破本步解决的具体工程问题及**反事实后果**（若删掉或合并它，下游会出现什么具体故障？）。
  2. **`role` + `executor_boundary`（`>= 12` 字符）**：写明哪部分由确定性脚本/硬规则锁死，哪部分交由 AI 语义判断或人工确认。
  3. **`io.input`（非空）+ `io.output`（`>= 12` 字符）**：写明上游传入的具体文件/参数，以及本步新增、过滤或落盘的实质产物变化（仅在需额外补充字段级差异时选填 `io.data_delta`）。
  4. **`skill_logic`**：包含精确到章节行段的 `entry_ref`（`"文件:L起-L止"`）、核心规则条款 `clauses[]`（`>= 1` 条，行内带 `文件:L起-L止` 会自动渲染为可点击原文预览胶囊）、以及真实 **Prompt 骨架、检查口诀或标准 CLI 命令** `prompt_or_cmd`（非空）。`subagent` 节点必填完整 `subagent_contract`。
  5. **`failure_handling`（`>= 10` 字符）**：说明报错、越界或门禁不通过时的阻断/降级/回环路径。

- **条件路由菱形节点（`shape: "diamond"`）**聚焦分支逻辑，免填冗余 Prompt 与凑数 IO：
  1. **`predicate`（`>= 10` 字符）**：精确的路由/门禁判定条件（可附 `文件:L起-L止`）；
  2. **`why_exists`（`>= 12` 字符）**：说明为什么要在此处分叉；
  3. **`skill_logic.entry_ref`**：分支规则所在的具体章节行段 `文件:L起-L止`；
  4. **出边拓扑约束**：必须有 **`>= 2` 条均带非空 `label` 的出边**。

### 1.3 反同义反复示例（Anti-Tautology Guide）

- ❌ **禁止水话复读**（字数够但零信息量）：
  - `"why_exists": "这一步用于运行扫描脚本生成 JSON 文件，如果删掉这一步下游就没有扫描 JSON 可用了。"`
  - `"executor_boundary": "由脚本执行扫描逻辑并输出结果。"`
- ✅ **推荐高信噪比写法**（直击机制、阈值与边界）：
  - `"why_exists": "用 AST 静态扫描预先锁定文件总行数、并列分类组与脚本检查项真源；若跳过让 LLM 凭印象建模，不仅行号易越界幻觉，还会漏拆 references 里的隐藏槽位与分类支路。"`
  - `"executor_boundary": "scan_skill_repo.py 100% 确定性提取行号、import 分类、detail_excavation 与路由作用域；AI 零参与，严禁手工篡改 inventory 真源。"`

### 1.4 五条确定性硬红线

1. **严禁省略占位词**：任何描述文本中不得出现 `"..."`、`"省略"`、`"其余略"`、`"同上"`、`"以此类推"`、`"TODO"`、`"TBD"`、`"待补充"`。
2. **严禁整篇文档 `L1-LN` 敷衍笼统引用**：对 `>= 60` 行且含多个章节的 `SKILL.md` 或 `references/*.md`，必须引用具体章节行段（如 `references/slot-checklists.md:L12-L80`），只贴一个 `L1-L162` 全文行段会被校验器直接判负拦截。
3. **行号与符号行段真伪核验**：所有 `file:Lstart-Lend` 必须源自 `skill_inventory.json` 且不越界；`code_refs[].symbols` 推荐直接写裸函数名（如 `"scan_root()"`），由编译器自动从 AST 回填精确 `[Lxx-Lyy]`。
4. **路径模拟器连通性约束**：每个具象 `scenarios` ID（非 `"all"`）激活的边必须构成**从工作流入口节点出发的连续连通子图**（严禁半空孤立飞线）。所有场景共享的主干边可写 `"scenarios": ["*"]` 自动展开。
5. **全仓核心文件 100% 入图对账**：所有 `SKILL.md`（及其工作流 `##` 章节）、**全部 `references/*.md`**、`agents/*.md` 与核心脚本必须绑定到至少 1 个画布节点（确属未被工作流引用的独立周边工具脚本，才可在 `meta.unreferenced_utility_files` 显式豁免）；`high_priority_scopes[]` 必须 100% 核销。

---

## 2. 七大语义角色色（用于 `swimlanes` / `nodes` / `edges` 的 `role`）

| `role` 值 | 视觉语义 | 适用场景 |
| --- | --- | --- |
| `"prep"` | 天蓝 · 确定性预处理 | 无模型调用的仓库扫描、环境勘测、索引构建、注册表准备 |
| `"ai"` | 靛蓝 · AI 语义推理 | 主 Agent 思考契约推导、槽位内容生成、交互模块设计 |
| `"branch"` | 紫色 · 条件路由决策 | `diamond` 分流判断、多品类/多模式选择、条件准入与豁免 |
| `"subagent"` | 青绿 · Subagent 协作 | 独立子代理角色卡、并发 Worker 子泳道、独立验收员派发与回传 |
| `"gate"` | 翠绿 · 确定性门禁/编译 | 确定性审计脚本、构建检查、Schema 预检与完整性硬校验 |
| `"sink"`（或 `"cat"`） | 琥珀 · 下游汇总/落盘 | 最终产物交付、元数据覆写落盘、浏览器实机巡检归档 |
| `"danger"` | 玫红 · 异常回退/拦截 | 门禁报错打回弧线（`style: "loopback"`）、禁止反模式拦截或阻断 |

---

## 3. 多泳道紧凑网格排版规范（`(lane, col, row)` 黄金法则）

- **纵向分泳道，每条新泳道重置 `col: 0`**：
  - 单条泳道内部按 `col: 0, 1, 2...` 从左向右推进，并行支路用 `row: 0, 1, 2...` 纵向排开；
  - **跨入下一条阶段泳道时，将该泳道首个节点重置为 `col: 0`**！编译器检测到跨泳道且目标列靠左（`dcx < scx`）时，会自动沿两条泳道之间的水平走廊平滑折返连线，既避免斜穿节点卡片，又能将多阶段复杂画布宽度控制在 `1600px–2600px` 黄金阅读比例。
- **同泳道并行汇合列对齐**：若 `col: 1` 分叉出 5 个并行品类节点（均在 `col: 2, row: 0..4`），下游汇合节点放在 `col: 3, row: 2`（居中行）或 `row: 0`，连线最舒展对称。

---

## 4. 顶层 `skill_model.json` 精简结构（零重复手抄版）

编译器 `build_visual_html.py` 会对未知键名执行严格预检报错，请严格使用以下键名：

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
    { "id": "lane-scan",  "title": "阶段一：全仓真源扫描与深层结构挖掘", "role": "prep" },
    { "id": "lane-build", "title": "阶段二：语义建模、编译与六项硬门禁", "role": "gate" }
  ],
  "isolation_boxes": [
    {
      "id": "iso-hard-gates",
      "title": "零 AI 确定性门禁隔离区（六项拓扑、行号真伪与反折叠校验）",
      "node_ids": ["n-verify"]
    }
  ],
  "scenarios": [
    { "id": "all",        "label": "🗺️ 全景架构",     "desc": "展示全部主干步骤、门禁判定、打回闭环与可选子代理复核" },
    { "id": "happy-path", "label": "✅ 一次通过路径", "desc": "扫描真源 → 深挖建模 → 编译 HTML → 六项门禁全绿交付" },
    { "id": "gate-retry", "label": "🛡️ 门禁拦截重修", "desc": "校验器检出漏绑参考文档或越界行号 → 回跳增量修正模型重编" }
  ],
  "nodes": [ ... ],
  "edges": [ ... ],
  "file_annotations": {
    "SKILL.md": "Skill 主入口：定义全量细节深挖五大准则、反折叠五问自检与标准四步工作流",
    "references/model-schema.md": "skill_model.json 唯一结构化契约、排版法则与分级门禁规范",
    "scripts/scan_skill_repo.py": {
      "purpose": "确定性仓库扫描器：提取精确行号、AST 符号、分类槽位深挖线索与高优路由作用域",
      "data_assets": []
    }
  },
  "high_priority_branch_ledger": []
}
```

---

## 5. `nodes[]` 节点规范

### 5.1 常规执行节点示例（`"rect"` / `"capsule"` / `"subagent"`）

```json
{
  "id": "n-scan",
  "lane": "lane-scan",
  "col": 0,
  "row": 0,
  "shape": "rect",
  "role": "prep",
  "badge": "STEP 1 · 确定性底座",
  "title": "全仓扫描与细节挖掘",
  "subtitle": "提取行号、并列分类组、\n槽位表与脚本审计检查项",
  "why_exists": "预先将全仓文件总行数、章节范围、并列分类组与脚本 check() 固化为 JSON 真源；若跳过此步凭印象建模，既会产生行号越界幻觉，又易把 references 里的核心分类与槽位漏在画布外。",
  "executor_boundary": "scan_skill_repo.py 纯标准库确定性扫描；AI 仅消费产出的 inventory 与 detail_excavation 真源，零人工篡改。",
  "io": {
    "input": "目标 Skill 目录或仓库根路径",
    "output": "生成 /tmp/skill_inventory.json（含 detail_excavation、markdown_files、scripts、high_priority_scopes）"
  },
  "failure_handling": "目标路径不存在时返回退出码 1 阻断后续流程；单文件语法损坏时记录异常标记而不中断全仓扫描。",
  "skill_logic": {
    "entry_ref": "SKILL.md:L65-L84",
    "reference_refs": ["references/model-schema.md:L11-L18"],
    "subagent_contract": null,
    "clauses": [
      "必须先运行扫描器获取实测 Lstart-Lend 与 detail_excavation 深挖线索（SKILL.md:L65-L84）"
    ],
    "prompt_or_cmd": "python3 <skill-dir>/scripts/scan_skill_repo.py <target_dir> --out /tmp/skill_inventory.json"
  },
  "step_fields": [
    {
      "path": "detail_excavation.parallel_groups",
      "type": "array<object>",
      "writer": "脚本",
      "desc": "自动识别出的同级并列模式/品类/阶段章节组，指导画布 1:1 并行展开"
    }
  ],
  "code_refs": [
    {
      "file": "scripts/scan_skill_repo.py",
      "purpose": "遍历仓库提取 Markdown 结构化细节、AST 函数行号、审计检查项与路由信号",
      "symbols": ["scan_root()", "_excavate_markdown_structures()", "scan_other_script()"]
    }
  ],
  "redlines": [
    "禁止跳过扫描手编 Lxx-Lyy 行号",
    "禁止忽略 detail_excavation 中的并列分类组与审计检查项"
  ]
}
```

- `step_fields[].writer` 枚举：`"AI"` | `"脚本"` | `"派生"` | `"用户"`。

### 5.2 轻量路由/门禁菱形节点示例（`"shape": "diamond"`）

```json
{
  "id": "n-gate-ok",
  "lane": "lane-build",
  "col": 2,
  "row": 0,
  "shape": "diamond",
  "role": "branch",
  "badge": "GATE · 准出判定",
  "title": "六项门禁全绿？",
  "subtitle": "ok == true 且无漏绑",
  "why_exists": "拦截漏绑参考文档、整篇 L1-LN 敷衍引用、断头模拟路径与越界行号，杜绝半成品画布交付。",
  "predicate": "build_visual_html.py --verify 返回 ok == true 且 errors == []（SKILL.md:L106-L120）",
  "skill_logic": {
    "entry_ref": "SKILL.md:L106-L120"
  }
}
```

> **菱形副标题提示**：菱形内部横向空间紧凑，编译器仅渲染 1 行副标题（超长自动加 `…` 并在悬浮 `<title>` 显示全文），建议 `diamond.subtitle` 控制在 `14` 个汉字以内。

### 5.3 Subagent 节点契约与四边拓扑规范（当目标含子代理时必填）

当 `shape == "subagent"` 或 `role == "subagent"` 时，`skill_logic.subagent_contract` 必须包含全部 7 个字段：

```json
"subagent_contract": {
  "agent_name": "evidence-auditor",
  "definition_ref": "agents/evidence-auditor.md:L1-L64",
  "dispatch_via": "invoke_subagent (parallel fan-out)",
  "permissions": "read-only",
  "workspace_mode": "inherit",
  "context_passed": "待验收产物路径 + 原规范切片（不传主会话推理草稿防锚定偏见）",
  "return_contract": "返回逐项合规审计结果与阻塞问题清单"
}
```

---

## 6. `edges[]`（含 `"*"` 主干通配）与 `high_priority_branch_ledger[]`

```json
[
  {
    "id": "e-scan-to-model",
    "from": "n-scan",
    "to": "n-author-model",
    "role": "prep",
    "style": "solid",
    "label": "注入 inventory 真源",
    "scenarios": ["*"]
  },
  {
    "id": "e-gate-retry",
    "from": "n-gate-ok",
    "to": "n-author-model",
    "role": "danger",
    "style": "loopback",
    "label": "errors != [] 增量修正",
    "scenarios": ["gate-retry"]
  }
]
```

- **`"scenarios": ["*"]` 主干简写**：所有场景必经的公共主干边只需写 `["*"]`，编译器会自动结合上下游可达性展开为途经该边的全部具象场景 ID；在 `diamond` 分叉出边与特定支路边上显式指定对应场景 ID 即可。
- `style` 枚举：`"solid"`（正常流向）| `"dashed"`（跨步数据直传 / Subagent 回传 / 可选支路）| `"loopback"`（自动从泳道底部绕行的回退弧线）。
- `high_priority_branch_ledger[]`：若 `skill_inventory.json` 中的某个 `high_priority_scopes[]` 未出现在节点 `code_refs[].symbols` 中，在此显式归属到对应节点 ID，或标为 `"internal_guard"` 并附 `>= 8` 字原因说明：
  ```json
  {
    "scope": "scripts/scan_skill_repo.py::_extract_python_io_signals",
    "span": "L325-L358",
    "mapped_node": "n-scan",
    "note": "按 open() 模式字符 w/a/x 区分读写信号，归属仓库扫描步骤"
  }
  ```
