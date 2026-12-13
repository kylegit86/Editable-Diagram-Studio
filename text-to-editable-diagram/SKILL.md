---
name: text-to-editable-diagram
description: 当 AI 需要向用户解释复杂项目架构、代码调用链路、技术原理、方案对比或长篇流程说明时，自动将文字逻辑提炼并排版成统一组件库风格的图形化解释，同时导出为可交互与可二次编辑的格式（diagram.html 浏览器微调编辑器、内嵌状态的 diagram.svg、diagram.drawio 以及原生 diagram.pptx）。即使用户只说"画张图解释一下""用流程图帮我理清这个项目""输出图形化说明"而未提具体格式时也应使用。
---

# 复杂文字 → 可编辑可视化图解（统一组件库）

## 核心分工（最重要）
- **你只负责：读懂内容 → 提炼结构与精炼文案 → 写一份无坐标的逻辑结构 `plan.json`。**
- **不要自己手算任何 `x / y / w / h` 像素坐标**，也不要自己写 HTML / SVG / Draw.io / PPTX 代码。自动排版和四格式渲染全部由 `SKILL_DIR/scripts/render.py --plan plan.json`（内部调用 `layout.py`）确定性完成。
- **所有配色、字号、圆角、字体由主题决定**（复用 `themes/*.json`：`clean-light`、`corporate-blue`、`dark-tech`）。你只选语义 `role`、`tone` 和 `icon`。

---

## 第一步：把复杂文字“降维”为图解文案（最关键）

ChatGPT 式图解之所以美观易懂，核心是**画布上只放高度凝练的关键词，把长段解释留给详情区和图外正文**。填写 `plan.json` 前必须严格遵守以下文案拆分规范：

| 文本位置 | 字数/格式规范 | 正确示范 | 禁止写法 |
|---|---|---|---|
| **节点标题 (`lines[0]`)** | **2~8 个汉字**或 **1~4 个英文词**，名词或动宾短语，不加句号 | `API 网关`、`命令分发器`、`Static Lint` | `这里是一个负责校验所有请求权限的网关模块。` |
| **节点副标题 (`lines[1..2]`)** | 每行 **≤ 16 个字符**（写技术栈、关键职责、路径或状态） | `JWT 鉴权 · 限流`、`services/gateway` | 大段自然语言描述 |
| **连线标注 (`edge.label`)** | **2~6 个字** | `HTTPS`、`读缓存`、`触发告警` | `当校验失败时把错误信息返回给前端` |
| **详细伴读 (`detail`)** | **不限长度**（写完整原理、代码细节、设计取舍） | 放入节点的 `detail` 字段中 | 强行塞进卡片 `lines` 里把框撑爆 |

> **关键原则**：凡是一句话超过 16 个字，就把它拆进 `detail`（在 `diagram.html` 点击节点时会完整展示），而把高度浓缩的短语留给 `lines`！

---

## 第二步：选择最合适的版式 (`pattern`)

完整字段规范见 `SKILL_DIR/references/dsl.md`，常用四种版式：

1. **`flow`（流程 / 流水线）**：适合执行步骤、请求链路、CI/CD、信号处理管线。
   - `direction`: `"TB"`（纵向，默认）或 `"LR"`（横向）；
   - 用 `stages` 显式编排阶段（支持二维数组表示同一阶段并排分支，如 `["input", ["chk_a", "chk_b"], "report"]`），或省略 `stages` 由连线自动拓扑分层。
2. **`layered`（分层架构）**：适合系统分层、软件+硬件协同、模块分组（最常用）。
   - 用 `groups` 定义分组容器（带 `title`、`tone`、`icon`）包裹内部节点；
   - `direction`: `"LR"`（左到右调用栈）或 `"TB"`（上到下分层架构）。
3. **`comparison`（多栏对比）**：适合方案选型、架构演进对比（例如 A 方案 vs B 方案）。
   - 每个 `group` 作为一列自动等宽等高对齐；可用 `summary` 在底部放跨栏总结卡片。
4. **`hub`（中心辐射 / 网格总览）**：适合介绍一个核心中枢及其上下游，或纯模块清单总览。

---

## 第三步：选用组件角色、色调与图标

### 1. `role` 与 `tone`
- **常用 `role`**：
  - `card`（默认普通卡片，白底/深色卡片 + 彩色描边）
  - `process`（核心处理步骤，默认蓝）
  - `output`（产物/持久化结果，默认绿）
  - `human`（需人工介入/审阅环节，默认橙）
  - `accent`（需要重点突出的淡底框）
  - `solid`（实心色块，强强调）
  - `plain`（淡色无框说明块）
- **可选 `tone`**：`neutral` 灰、`blue` 蓝、`green` 绿、`purple` 紫、`orange` 橙、`red` 红。
- **用色纪律**：用 `tone` 区分逻辑分组、状态或风险等级；整张图内同一概念使用同一个 `tone`，不要每个框乱换颜色变成彩虹。

### 2. 选图标（`references/icons.md`）
- 图标库与本套件的 `image-to-editable-diagram` 完全一致（67 个 MDI 芯片/系统工程图标）。
- 不确定图标名时运行：`python SKILL_DIR/scripts/render.py --find-icon 关键词`（支持中英文）。
- **没有合适图标时直接省略 `icon` 字段**，严禁编造不存在的图标名。如果用户需要领域外的新图标，可引导其按 `README.md` 与 `references/icons.md` 末尾的开源图标查找方法扩充。

---

## 第四步：执行排版与多格式导出

默认主题为 `clean-light`（用户指定其他主题或“全主题”时切换 `--theme`）：

```bash
python SKILL_DIR/scripts/render.py --plan plan.json --out out/ --theme clean-light
```

* 一次命令将自动输出：
  * `out/spec.json`（自动计算坐标后的标准描述文件）
  * `out/diagram.html`（交互式讲解 + 浏览器轻量编辑器，支持拖拽微调、改字、换主题、导出 SVG 及导回重编）
  * `out/diagram.svg`（高清矢量图，内嵌可恢复状态 `<metadata>`，可重新导入 `diagram.html` 二次编辑）
  * `out/diagram.drawio`（Draw.io 原生文件，离线内嵌 MDI 图标）
  * `out/diagram.pptx`（PowerPoint 原生形状；若本机未装 `python-pptx` 会自动提示并跳过，不中断其余 3 种格式导出）

* **运行后自检**：
  1. 检查命令行是否输出 `[排版警告]` 或 `[校验警告]`（例如某个节点文字过长）。若有，精简对应 `lines`（把多余内容移入 `detail`）后重新运行；
  2. 打开 `diagram.svg` 检查整体布局是否合理、箭头方向和标签是否清晰。

---

## 第五步：交付给用户

向用户简要说明：
1. 生成了哪几个文件及其路径（重点提示 `diagram.html` 可直接在浏览器打开查看各节点点击详情并拖拽微调、`diagram.svg` 导回 HTML 仍可二次编辑、`diagram.drawio` / `diagram.pptx` 可用于深度编辑或汇报）；
2. 本次采用的版式与主题（提示可随时通过 `--theme clean-light / corporate-blue / dark-tech` 或直接在 `diagram.html` 右上角实时切换风格）；
3. 配合简明文字摘要，引导用户对照图形快速理解项目/概念。
