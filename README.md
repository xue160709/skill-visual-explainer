# skill-visual-explainer

将任意一个或多个 Agent Skill（含 `SKILL.md`、`references/*.md`、`agents/*.md`、共享配置与 Python/JS/TS/Shell 脚本）转化为**离线自包含的交互式 HTML 架构画布**与**极简 Mermaid / Markdown 流程摘要**。

## 效果预览

### 1. 交互式 SVG 流程图画布（支持拖拽平移、滚轮缩放与路径模拟）

![交互式流程图画布预览](./assets/preview-canvas.png)

### 2. 清爽节点检查器 + 点击行号在左侧并排预览真实源码

![检查器抽屉与左侧源码原文预览](./assets/preview-drawer-source.png)

### 3. 极简 AI 流程摘要（Mermaid + 步骤表一键复制，方便喂给其他 AI 排障）

![AI 极简流程摘要与 Mermaid 复制弹窗](./assets/preview-ai-brief.png)

## 核心特性

- **确定性仓库扫描（`scripts/scan_skill_repo.py`）**：纯 Python 标准库，自动提取 Markdown 章节精确行号（`Lxx-Lyy`）、Python/JS/TS/Shell 函数与类方法行号、Schema 字段真源、文件读写信号、Subagent 拓扑以及按 `file::symbol` 聚合的高优分支作用域。
- **数据与渲染分离（`scripts/build_visual_html.py`）**：按 `references/model-schema.md` 编写结构化 `skill_model.json`，自动编译为：
  - 白板级交互 SVG 流程图（鼠标拖拽平移、滚轮指针缩放、自动适应整屏、零重叠布局与跨列/打回弧线避让、顶部路径模拟器）
  - 清爽的右侧检查器抽屉（核心问题卡 + INPUT/OUTPUT + 分支判据 + Skill 规范与真实 Prompt + 字段表 + 代码依赖与函数行号）
  - 点击任意 `文件:Lxx-Lyy` 或函数 `[Lxx-Lyy]` 在大面板左侧并排预览真实源码原文（离线打包）
  - 顶栏 **`📋 AI 流程摘要`** 一键复制极简 Mermaid + 步骤表（并支持 `--out-md` 独立导出，方便喂给其他 AI 排障）
- **六项完整性硬校验（`scripts/verify_html.py`）**：校验零外部 CDN、JS 语法（`node --check`）、节点逻辑五问完整性、省略词拦截、行号越界真伪核验、核心文件/章节入图率、高优分支 100% 对账与 SVG 零重叠。

## 目录结构

```text
skill-visual-explainer/
├── SKILL.md                      # Agent Skill 主入口与五步工作流
├── assets/                       # README 效果预览截图
├── references/
│   ├── model-schema.md           # skill_model.json 结构化契约
│   ├── canvas-blueprint.md       # 交互画布、抽屉与源码预览布局规范
│   └── design-system.md          # 七大语义角色色 CSS Tokens 与 SVG 规范
└── scripts/
    ├── scan_skill_repo.py        # 确定性仓库扫描器（stdlib only）
    ├── build_visual_html.py      # 离线交互 HTML + 极简 Mermaid MD 编译器
    └── verify_html.py            # 六项完整性与拓扑交叉校验器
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
# 1. 扫描目标 Skill 仓库
python3 scripts/scan_skill_repo.py <目标Skill目录> --out /tmp/skill_inventory.json

# 2. 编译 skill_model.json 为离线交互画布 + 极简 AI 流程摘要 MD
python3 scripts/build_visual_html.py /tmp/skill_model.json \
  --out docs/skill-visual.html \
  --out-md docs/skill-flow.md \
  --inventory /tmp/skill_inventory.json

# 3. 交叉覆盖率与语法硬校验
python3 scripts/verify_html.py docs/skill-visual.html --inventory /tmp/skill_inventory.json
```
