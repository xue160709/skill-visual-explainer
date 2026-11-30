# skill-visual-explainer

将任意一个或多个 Agent Skill（含 `SKILL.md`、`references/*.md`、`agents/*.md`、配置文件与 Python/JS/TS/Shell 脚本）深度拆解并编译为**离线自包含的交互式 HTML 架构画布**与**极简 Mermaid / Markdown 流程摘要**。

## 效果预览

### 1. 交互式 SVG 流程图画布（支持拖拽平移、滚轮缩放与路径模拟）

![交互式流程图画布预览](./assets/preview-canvas.png)

### 2. 清爽节点检查器 + 点击行号在左侧并排预览真实源码

![检查器抽屉与左侧源码原文预览](./assets/preview-drawer-source.png)

### 3. 极简 AI 流程摘要（Mermaid + 步骤表一键复制，方便喂给其他 AI 排障）

![AI 极简流程摘要与 Mermaid 复制弹窗](./assets/preview-ai-brief.png)

## 核心特性

- **深度细节挖掘扫描器（`scripts/scan_skill_repo.py`）**：纯 Python 标准库，除提取 Markdown 章节精确行号（`Lxx-Lyy`）、Python/JS/TS/Shell 函数行号、Node/Python 标准库与第三方依赖分类、Subagent 拓扑与高优业务路由外，还自动挖掘文档中的**并列品类/模式组（`parallel_groups`）、有序思考推导链（`numbered_lists`）、结构化槽位/契约表（`structured_tables`）、条件准入章节（`conditional_sections`）以及脚本硬门禁检查项与枚举集（`script_audit_checks`）**。
- **逻辑建模与确定性布局渲染彻底分离（`scripts/build_visual_html.py` + `scripts/canvas_template.html`）**：
  - LLM 仅需按 `references/model-schema.md` 编写结构化 `skill_model.json`（支持 `"scenarios": ["*"]` 主干场景自动推导、`file_annotations` 自动生成全仓代码库卡片、裸函数名自动回填 AST `[Lxx-Lyy]`、`step_fields` 单点汇总字段/契约表）；
  - 编译器支持**多泳道重置 `col: 0` 跨泳道走廊折返布线**（告别超宽阶梯图）、零重叠网格排布、真实源码切片内联预览（点击任意 `文件:Lxx-Lyy` 或函数 `[Lxx-Lyy]` 即刻对照原文）、顶栏 `📋 AI 流程摘要` 动态生成，以及 `--verify` 一键编译带校验。
- **六项拓扑、反黑盒与行段真伪硬门禁（`scripts/verify_html.py`）**：校验零外部 CDN、JS 语法（`node --check`）、按节点形态分级的逻辑完整性、反省略词、**模拟场景子图连通性**、SVG 零重叠、**`SKILL.md` + 全部 `references/*.md` + 脚本 100% 入图绑定**、拦截整篇 `L1-LN` 敷衍笼统引用，并对并列分类或重型审计脚本被折叠成单黑盒发出预警。

## 目录结构

```text
skill-visual-explainer/
├── SKILL.md                      # Agent Skill 主入口、全量细节深挖五大准则与四步工作流
├── assets/                       # README 效果预览截图
├── references/
│   └── model-schema.md           # skill_model.json 唯一建模契约、紧凑排版法则与分级门禁规范
└── scripts/
    ├── scan_skill_repo.py        # 确定性仓库扫描与细节结构挖掘器（stdlib only）
    ├── build_visual_html.py      # 模型预检、通配场景展开、跨泳道走廊布线与 HTML 编译器
    ├── canvas_template.html      # 独立抽离的七色 Design System 与交互画布前端模板
    └── verify_html.py            # 六项完整性、反折叠、场景连通性与行段真伪校验器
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
# 1. 扫描目标 Skill 仓库真源与深层分类/槽位/审计检查线索
python3 scripts/scan_skill_repo.py <目标Skill目录> --out /tmp/skill_inventory.json

# 2. 一键编译 skill_model.json 为离线交互画布 + 极简摘要 MD，并同进程执行六项硬门禁校验
python3 scripts/build_visual_html.py /tmp/skill_model.json \
  --out /tmp/skill-visual.html \
  --out-md /tmp/skill-flow.md \
  --inventory /tmp/skill_inventory.json \
  --source-root <目标Skill目录> \
  --verify
```
