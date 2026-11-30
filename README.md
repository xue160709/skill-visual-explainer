# skill-visual-explainer

**简体中文** | [English](./README.en.md)

将任意单/多 Agent Skill（含 `SKILL.md`、`references/*.md`、`agents/*.md`、配置文件与 Python / JS / TS / Shell 脚本）深度拆解并编译为**离线自包含的交互式 HTML 架构画布** + **极简 Mermaid / Markdown AI 排障摘要**。

> **设计理念：人机职责彻底分离，首轮即把内部细节彻底挖出来**
> 确定性 Python 标准库脚本包揽「全仓行号/AST/深层结构挖掘、自动富化与函数行段回填、零重叠多泳道走廊布线、源码切片打包、六项硬门禁校验」；LLM 只需专注按 [references/model-schema.md](./references/model-schema.md) 编写结构化语义模型 `skill_model.json`，严禁手写 HTML/CSS/JS，也杜绝把核心品类、思考框架与审计门禁折叠成黑盒。

---

## 效果预览（自举示例：`skill-visual-explainer` 自解读）

### 1. 多泳道交互式 SVG 流程图画布（走廊折返布线 + 路径模拟器）

支持滚轮缩放、拖拽平移、一键适应整屏；顶部路径模拟器按具象业务场景高亮流动连线、自动灰显未经过分支。

![交互式流程图画布预览](./assets/preview-canvas.png)

### 2. 节点详情检查器 + 点击行号在左侧并排预览真实源码

点击画布任意节点在右侧滑出检查器，展示“解决什么问题 / 执行职责边界 / 输入输出 / 规范条款 / 异常处理”；点击任意 `文件:Lxx-Lyy` 或函数 `[Lxx-Lyy]` 胶囊，立即在左侧并排展示目标仓库真实原文切片。

![检查器抽屉与左侧源码原文预览](./assets/preview-drawer-source.png)

### 3. 极简 AI 流程摘要（Mermaid + 步骤速览表一键复制）

点击顶栏 `📋 AI 流程摘要` 或编译时传入 `--out-md`，直接生成高密度的 Mermaid 流程图与步骤因果表，方便一键复制喂给其他 AI 快速排障。

![AI 极简流程摘要与 Mermaid 复制弹窗](./assets/preview-ai-brief.png)

---

## 核心特性

- **零第三方依赖（100% Python 标准库 + 离线原生前端）**
  全套工具链无任何 pip/npm 运行时依赖，产物单文件离线双击可用，零外部 CDN 请求（门禁阶段可选调用本机 `node --check` 校验内联 JS 语法）。
- **确定性全仓扫描与深层结构挖掘（`scripts/scan_skill_repo.py`）**
  自动提取 Markdown `#/##/###` 精确行号、Python AST 函数/类/Schema、JS/TS/Shell 函数与配置文件顶层键；并独创 `detail_excavation` 深挖清单，一次性挖出**并列分类组（`parallel_groups`）、有序思考链（`numbered_lists`）、结构化槽位/契约表（`structured_tables`）、条件豁免章节（`conditional_sections`）、脚本硬门禁项（`script_audit_checks`）**及剔除底层噪音的高优业务路由作用域。
- **逻辑建模与视觉渲染解耦（`scripts/build_visual_html.py` + `scripts/canvas_template.html`）**
  - 模型前置校验（`validate_model_preflight`）秒级捕获未知键名与非法枚举；
  - 传入 `--inventory` 自动生成视图 3 全仓代码库卡片、为裸函数名回填 AST `[Lxx-Lyy]`、汇总各节点 `step_fields[]` 到视图 2 契约字典；
  - 支持多泳道每行重置 `col: 0` 的**跨泳道水平走廊自动折返布线**与 `"scenarios": ["*"]` 主干通配场景自动展开；
  - 传入 `--source-root` 自动打包目标仓真实行段源码切片，并同步编译极简 AI 流程摘要。
- **一键 `--verify` 六项硬门禁与反折叠审计（`scripts/verify_html.py`）**
  编译落盘后同进程直跑六项确定性门禁：① 零外部 CDN；② 七色 Design System 与 `node --check` 语法；③ 按节点形态分级的实质逻辑问答与反省略词；④ 模拟场景子图连通性与 0 像素 SVG 重叠；⑤ 文档行段与 AST 函数区间真伪核验；⑥ `SKILL.md` + 全部 `references/*.md` + 脚本 100% 入图、**拦截长文档整篇 `L1-LN` 敷衍引用**、高优路由核销与 `deep_excavation_warnings_count` 防折叠预警。

---

## 标准四步工作流

| 阶段 | 执行主体 | 核心动作 | 产出 |
| --- | --- | --- | --- |
| **第 1 步** | `scan_skill_repo.py`（确定性脚本） | 扫描全仓行号、AST 符号、依赖、路由作用域与 5 类 `detail_excavation` 深挖线索 | `/tmp/skill_inventory.json` |
| **第 2 步** | 主 Agent（AI 语义理解） | 按序精读 `SKILL.md`、全部 `references/*.md`、`agents/*.md` 与脚本，对齐深挖清单并定型混合原型 | 泳道、品类、槽位与门禁拆箱方案 |
| **第 3 步** | 主 Agent（契约建模 + 自检） | 按 `references/model-schema.md` 编写结构化模型，过一遍「反折叠五问自检」 | `/tmp/skill_model.json` |
| **第 4 步** | `build_visual_html.py --verify`（确定性编译与门禁） | 预检、富化、走廊布局、源码切片打包、编译 HTML/MD 并同进程直跑六项硬门禁 | 离线交互式 `.html` + 可选 `.md` 摘要 |

---

## 目录结构

```text
skill-visual-explainer/
├── SKILL.md                       # Agent Skill 主入口：深挖五大准则、反折叠五问自检与四步工作流
├── README.md                      # 中文说明文档
├── README.en.md                   # English documentation
├── assets/                        # README 效果预览截图（由本工具自解读生成）
│   ├── preview-canvas.png
│   ├── preview-drawer-source.png
│   └── preview-ai-brief.png
├── references/
│   └── model-schema.md            # skill_model.json 唯一建模契约、走廊排版法则与硬门禁规范
└── scripts/
    ├── scan_skill_repo.py         # 确定性仓库扫描与 detail_excavation 深挖器（stdlib only）
    ├── build_visual_html.py       # 模型预检、富化、走廊布线、源码切片与 --verify 一键编译器
    ├── canvas_template.html       # 七色 Design System 与交互式画布/抽屉/源码预览前端模板
    └── verify_html.py             # 六项完整性、场景连通性、行段真伪与反折叠门禁校验器
```

---

## 安装方式

### 方式一：通过 Vercel `skills` CLI 一键安装（推荐）

兼容 Claude Code、Cursor、Codex、Antigravity 等支持 Agent Skills 开放标准的工具：

```bash
npx skills add xue160709/skill-visual-explainer
```

### 方式二：本地软链安装

```bash
git clone https://github.com/xue160709/skill-visual-explainer.git
ln -s "$(pwd)/skill-visual-explainer" ~/.gemini/config/skills/skill-visual-explainer
```

安装后，在对话中直接向 Agent 提出类似需求即可自动触发：
> “用 `skill-visual-explainer` 可视化解读一下 `<目标 Skill 目录>` 的完整流程、分支与源码行号。”

---

## 快速命令行用法

```bash
# 1. 确定性扫描目标 Skill 仓库真源与深挖线索
python3 scripts/scan_skill_repo.py <目标Skill目录> --out /tmp/skill_inventory.json

# 2. 一键编译 skill_model.json 为离线交互画布 + 极简 AI 摘要，并同进程执行六项硬门禁
python3 scripts/build_visual_html.py /tmp/skill_model.json \
  --out docs/skill-visual.html \
  --out-md docs/skill-flow.md \
  --inventory /tmp/skill_inventory.json \
  --source-root <目标Skill目录> \
  --verify

# 3.（可选）单独复检已编译的 HTML 产物
python3 scripts/verify_html.py docs/skill-visual.html --inventory /tmp/skill_inventory.json
```
