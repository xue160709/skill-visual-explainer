# skill-visual-explainer

将任意一个或多个 Agent Skill（含 `SKILL.md`、`references/*.md`、`agents/*.md`、配置文件与 Python/JS/TS/Shell 脚本）转化为**离线自包含的交互式 HTML 架构画布**与**极简 Mermaid / Markdown 流程摘要**。

## 效果预览

### 1. 交互式 SVG 流程图画布（支持拖拽平移、滚轮缩放与路径模拟）

![交互式流程图画布预览](./assets/preview-canvas.png)

### 2. 清爽节点检查器 + 点击行号在左侧并排预览真实源码

![检查器抽屉与左侧源码原文预览](./assets/preview-drawer-source.png)

### 3. 极简 AI 流程摘要（Mermaid + 步骤表一键复制，方便喂给其他 AI 排障）

![AI 极简流程摘要与 Mermaid 复制弹窗](./assets/preview-ai-brief.png)

## 核心特性

- **确定性仓库扫描（`scripts/scan_skill_repo.py`）**：纯 Python 标准库，自动提取 Markdown 章节精确行号（`Lxx-Lyy`）、Python/JS/TS/Shell 函数与类方法行号、Schema 字段真源、文件读写信号、Subagent 拓扑，以及过滤掉底层样板噪音的高优业务路由作用域。
- **逻辑建模与 UI 模板彻底分离（`scripts/build_visual_html.py` + `scripts/canvas_template.html`）**：
  - LLM 仅需按 `references/model-schema.md` 编写无冗余的 `skill_model.json`（支持 `file_annotations` 自动生成全仓代码库卡片、支持裸函数名自动回填 AST `[Lxx-Lyy]`、支持 `step_fields` 单点汇总字段/契约表）；
  - 编译器预先校验 JSON 键名拼写与枚举合法性，自动计算零重叠网格与跨列/打回弧线动态留白，打包真实源码切片（点击任意 `文件:Lxx-Lyy` 或函数 `[Lxx-Lyy]` 在左侧并排预览原文），并内置 `📋 AI 流程摘要` 动态生成器。
- **六项拓扑与行段真伪硬门禁（`scripts/verify_html.py`）**：校验零外部 CDN、JS 语法（`node --check`）、按节点形态分级的逻辑完整性、反省略词、**模拟场景子图连通性**、SVG 零重叠、**AST 函数真实行段匹配**以及核心资产/工作流章节/路由作用域 100% 覆盖。

## 目录结构

```text
skill-visual-explainer/
├── SKILL.md                      # Agent Skill 主入口、四大建模引导原则与五步工作流
├── assets/                       # README 效果预览截图
├── references/
│   └── model-schema.md           # skill_model.json 唯一建模契约、分级规则与反水话示例
└── scripts/
    ├── scan_skill_repo.py        # 确定性仓库扫描器（stdlib only）
    ├── build_visual_html.py      # 模型预检、自动富化与 SVG/HTML 编译器
    ├── canvas_template.html      # 独立抽离的七色 Design System 与交互画布前端模板
    └── verify_html.py            # 六项完整性、场景连通性与行段真伪校验器
```

## 安装方式

### 方式一：通过 Vercel `skills` CLI 一键安装（推荐）

支持 Claude Code、Cursor、Codex、Antigravity 等兼容 Agent Skills 开放标准的工具：

```bash
npx skills add xue160709/skill-visual-explainer
```

### 方式二：本地软链安装

```bash
ln -s /Volumes/macOS/Github/skill-visual-explainer ~/.gemini/config/skills/skill-visual-explainer
```

## 快速命令行用法

```bash
# 1. 扫描目标 Skill 仓库真源
python3 scripts/scan_skill_repo.py <目标Skill目录> --out /tmp/skill_inventory.json

# 2. 编译 skill_model.json 为离线交互画布 + 极简 AI 流程摘要 MD
python3 scripts/build_visual_html.py /tmp/skill_model.json \
  --out docs/skill-visual.html \
  --out-md docs/skill-flow.md \
  --inventory /tmp/skill_inventory.json \
  --source-root <目标Skill目录>

# 3. 运行六项硬门禁校验
python3 scripts/verify_html.py docs/skill-visual.html --inventory /tmp/skill_inventory.json
```
