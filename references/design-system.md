# 确定性 HTML Design System 规范（`design-system.md`）

> **定位**：本文件是 `skill-visual-explainer` 生成交互式 HTML 的**唯一视觉与样式真源**。生成页面时必须直接沿用下方的 CSS Tokens、SVG `<defs>`、组件尺寸与排版阶梯，**严禁每次重新发明配色、阴影或退回传统后台卡片风**。

---

## 1. 确定性 CSS Tokens（原样写入 `<style>` 顶部）

```css
:root {
  /* 画布与表面 */
  --canvas-bg: #f8fafc;
  --dot-color: #cbd5e1;
  --surface: #ffffff;
  --surface-glass: rgba(255, 255, 255, 0.88);
  --surface-2: #f1f5f9;
  --border: #e2e8f0;
  --border-strong: #cbd5e1;

  /* 文本层级 */
  --text: #0f172a;
  --text-2: #334155;
  --text-muted: #64748b;

  /* 七大语义角色色（主色 + 浅底色，严禁混用） */
  --prep: #0284c7;        --prep-soft: #e0f2fe;     /* 确定性预处理 / 底座 */
  --ai: #4f46e5;          --ai-soft: #eef2ff;       /* AI 推理 / Prompt 步骤 */
  --branch: #7c3aed;      --branch-soft: #f5f3ff;   /* ◆ 分支菱形 / Skill 规范 */
  --subagent: #0d9488;    --subagent-soft: #ccfbf1; /* Subagent / 并行 Worker / 派发契约 */
  --gate: #059669;        --gate-soft: #d1fae5;     /* 修复 / 硬门禁 / 渲染 / 配置 */
  --cat: #d97706;         --cat-soft: #fef3c7;      /* 下游归类 / 关系库 / 最终产物 */
  --danger: #e11d48;      --danger-soft: #ffe4e6;   /* 纠错回退 / 门禁打回 / 第三方库告警 */

  /* 字体栈（100% 本地系统字体，零外部字体请求） */
  --mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
  --sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Segoe UI", sans-serif;

  /* 阴影与层级 */
  --shadow-float: 0 10px 30px -8px rgba(15, 23, 42, 0.12), 0 2px 6px rgba(15, 23, 42, 0.05);
  --shadow-drawer: -12px 0 40px rgba(15, 23, 42, 0.12);
  --z-hud: 60;
  --z-backdrop: 80;
  --z-drawer: 90;

  /* 圆角阶梯 */
  --r-sm: 6px;
  --r-md: 10px;
  --r-lg: 14px;
  --r-xl: 18px;
  --r-pill: 999px;
}
```

---

## 2. 空间布局与尺寸契约

| 组件 | 精确尺寸 / 样式参数 | 说明 |
| --- | --- | --- |
| **点阵画布背景** | `background-image: radial-gradient(var(--dot-color) 1.15px, transparent 1.15px); background-size: 22px 22px;` | 首页全屏背景，营造现代工作台空间感 |
| **顶部合一控制栏** | `position: sticky; top: 10px; z-index: 60;` 毛玻璃 `backdrop-filter: blur(14px)`，文档流内自适应高度 | 严禁顶部再叠一层标题/统计大横幅，严禁用 `position: fixed` 遮挡下方内容；同栏收纳：3 视图切换 + 路径模拟器 + 缩放控制 |
| **SVG 画布容器** | `max-width: 1560px; border-radius: 20px; background: rgba(255,255,255,0.72);` | 内嵌 `<svg min-width="1180px">` 自适应缩放 |
| **右侧检查器抽屉** | `position: fixed; top: 12px; right: 12px; bottom: 12px; width: min(760px, calc(100vw - 24px)); border-radius: 18px;` | 滑入缓动 `0.26s cubic-bezier(0.16, 1, 0.3, 1)` |
| **次级视图容器** | `max-width: 1440px; padding: 18px 24px 56px;` | 视图 2（字段字典）与视图 3（代码库矩阵） |
| **代码库卡片网格** | `grid-template-columns: repeat(auto-fill, minmax(410px, 1fr)); gap: 13px;` | Skill MD 卡片顶条 `3px solid #7c3aed`，配置卡 `3px solid #059669` |

---

## 3. 确定性 SVG 图形规范（节点、连线、箭头与动画）

### 3.1 节点几何标准

| 节点类型 | 图形 | 标准尺寸 | 视觉规则 |
| --- | --- | --- | --- |
| **常规步骤** | `<rect rx="12">` | 宽 `132–254`，高 `82–118` | 白底 + `1.8px` 语义色边框 + 顶部 `22px` 浅底色标签条 + `12.5px` 800 粗体标题 + `10.5px` 2 行副标题 |
| **条件分支 / 硬门禁** | `<polygon>` 菱形 | `rx: 52–58`，`ry: 48–54` | 浅底色填充 + `2.2px` 语义色边框 + 居中 3 行文字（标签 / 问句 / 条件） |
| **并行路由分支** | `<rect rx="14">` 胶囊 | 宽 `148–210`，高 `68–84` | 纵向等距排布（步进 `96px`），从菱形右侧用三次贝塞尔曲线分叉 |
| **Subagent 角色卡** | `<rect rx="12">` 双边框 | 宽 `188–244`，高 `96–116` | `--subagent` 青绿主边框 + 内嵌虚线副框 + 顶部权限/工作区角标（`read-only · inherit`） |
| **泳道背景** | `<rect rx="18">` | 距画布左右边距 `18px` | `fill-opacity: 0.52–0.72` + 左上角 `12px` 800 粗体泳道标题 |
| **上下文隔离框** | `<rect rx="16">` | 包裹隔离步骤组 | `fill: #eef2ff; fill-opacity: 0.32; stroke: #a5b4fc; stroke-dasharray: 7 5;` |

### 3.2 连线与路径模拟状态机

- **默认态（全景视图）**：`stroke-width: 2`，按语义色浅阶着色（`prep: #38bdf8`、`ai: #818cf8`、`branch: #a78bfa`、`subagent: #2dd4bf`、`gate: #34d399`、`cat: #f59e0b`、`danger: #fb7185`）；辅助数据流与回退环加 `stroke-dasharray: 6 5`。
- **激活态（模拟命中）**：`stroke-width: 2.8`，使用深语义色并叠加流动动画：
  ```css
  .flow-edge.active-edge { stroke-width: 2.8; stroke-dasharray: 8 6; animation: dashFlow 1.1s linear infinite; }
  @keyframes dashFlow { to { stroke-dashoffset: -28; } }
  ```
- **非命中态（降噪灰显）**：连线 `opacity: 0.16`，节点 `opacity: 0.24`，边标签 `opacity: 0.2`。
- **选中态（打开抽屉）**：节点边框 `stroke-width: 3`，叠加柔和靛紫光晕。

### 3.3 标准 SVG `<defs>`（直接复用）

```xml
<defs>
  <marker id="arr-gray"     viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#94a3b8"/></marker>
  <marker id="arr-prep"     viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#0284c7"/></marker>
  <marker id="arr-ai"       viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#4f46e5"/></marker>
  <marker id="arr-branch"   viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#7c3aed"/></marker>
  <marker id="arr-subagent" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#0d9488"/></marker>
  <marker id="arr-gate"     viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#059669"/></marker>
  <marker id="arr-cat"      viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#d97706"/></marker>
  <marker id="arr-danger"   viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#e11d48"/></marker>
  <filter id="cardShadow" x="-10%" y="-10%" width="120%" height="130%">
    <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#0f172a" flood-opacity="0.07"/>
  </filter>
</defs>
```

---

## 4. 排版阶梯与徽章编码规则

- **字号阶梯**：
  - 抽屉主标题：`18px / 700`
  - 卡片/模块标题：`13–13.5px / 700`
  - 正文说明：`12.5–13.5px / 400–500 / line-height: 1.5–1.6`
  - 区块小标题（`.sec-title`）：`12px / 700 / uppercase / letter-spacing: 0.04em / var(--text-muted)`
  - 代码与行号（`code` / `.repo-lines`）：`11–12.2px / var(--mono)`
- **依赖标签四色固定编码（全站一致）**：
  - **第三方库**（`.tag.ext`）：红底 `#fef2f2` / 边框 `#fecaca` / 字 `#991b1b`（一眼识别外部依赖）
  - **语言标准库**（`.tag.std`）：浅蓝 `#f0f9ff` / 边框 `#bae6fd` / 字 `#075985`
  - **内部模块**（`.tag.mod`）：浅紫 `#eef2ff` / 边框 `#c7d2fe` / 字 `#3730a3`
  - **数据/词表文件**（`.tag.data`）：浅绿 `#ecfdf5` / 边框 `#a7f3d0` / 字 `#065f46`
- **Skill 专属面板（`.skill-box`）**：
  - 紫底 `#f5f3ff` / `1.5px solid #ddd6fe` / 内嵌深靛紫代码块 `#1e1b4b`（字 `#e0e7ff`）展示真实 Prompt 或 CLI 命令。

---

## 5. 视觉红线（Do / Don't）

- ✅ **必须**：默认浅色点阵画布（长时阅读字段与代码行号不累眼）；所有动态渲染文本走 `escapeHtml()` 防 `<记录.json>` 被吃掉；支持 `Esc` 关闭抽屉。
- ❌ **禁止**：引入任何外网字体/CSS/JS CDN；在首页放超过 120px 高的深色营销 Banner；让 SVG 节点文字溢出卡片边界（超过宽度必须换行 `\n` 或拉宽节点）。
