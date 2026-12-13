# text-to-editable-diagram

<p>
  <img src="https://img.shields.io/badge/语言-简体中文-2563eb?style=flat-square" alt="简体中文" />
  <a href="./README_EN.md"><img src="https://img.shields.io/badge/Language-English-64748b?style=flat-square" alt="English" /></a>
  <a href="../README.md"><img src="https://img.shields.io/badge/⬅_返回总项目-Editable--Diagram--Studio-0f172a?style=flat-square" alt="Back" /></a>
</p>

将 AI 的复杂文字解释、代码架构说明或技术方案对比，自动提炼并排版成**统一组件库风格**的可视化图解，同时导出为多种可二次编辑的本地文件。

它是 **Editable-Diagram-Studio** 的第二个独立子项目，与 `image-to-editable-diagram` 完全解耦、可独立打包分发，且 **100% 共用相同的可视化组件库规范**（`themes/*.json`、`role/tone` 语义体系、MDI `icons/` 图标库）。

---

## 四种导出格式与各自定位

执行一次渲染即可同时产出以下文件（零第三方依赖即可生成前三种；装了 `python-pptx` 可同时生成第四种）：

| 输出文件 | 适用场景 | 二次编辑方式 |
|---|---|---|
| **`diagram.html`** | **日常阅读讲解 + 浏览器轻量微调** | 浏览器双击直接打开：<br>1. **阅读模式**：点击任意节点/连线查看完整 `detail` 长文解释；<br>2. **编辑模式**：鼠标拖拽移动/缩放、双击改字、增删卡片与连线、实时切换 3 套主题；<br>3. 支持导出 `.svg`、导入旧 `.svg` 恢复编辑、保存新版 `.html`。 |
| **`diagram.svg`** | **高清矢量成图 / 插入文档** | 文件内 `<metadata id="editable-diagram-state">` 藏有无损结构状态；**随时可重新导入任意 `diagram.html` 中恢复拖拽编辑并再次导出**。 |
| **`diagram.drawio`** | **大型架构重构 / 专业级绘图** | 使用 Draw.io 桌面端、网页版或 IDE 插件打开。卡片内**已离线内嵌 MDI 矢量图标**，支持复杂正交折线自动避障和无限画布扩展。 |
| **`diagram.pptx`** | **PPT 汇报与正式演示** | 使用 PowerPoint / WPS / Keynote 打开，全部为原生形状、黏连连接器与自由形状矢量图标。 |

---

## 目录说明

- `SKILL.md` — 给 AI 代理看的规范与工作流（含文案降维约束与版式选型）
- `references/dsl.md` — 无坐标逻辑输入 `plan.json` 的完整语法与示例
- `references/icons.md` — 当前 67 个图标清单及**图标查找/扩展指南**
- `themes/` — 统一主题配色库（`clean-light` / `corporate-blue` / `dark-tech`）
- `icons/` — 精选 67 个 Material Design Icons 矢量图标（Apache 2.0 协议，详见 `icons/NOTICE.md`）
- `examples/` — 4 种版式的可运行示例：
  - `fullstack-arch.json`（`layered` 分层架构）
  - `ai-review-flow.json`（`flow` 流程与并行分支）
  - `uvm-vs-python.json`（`comparison` 多栏对比 + 总结卡片）
  - `soc-debug-hub.json`（`hub` 中心辐射中枢）
- `scripts/layout.py` — 自动排版引擎（逻辑结构 `plan.json` → 带精确坐标的 `spec.json`）
- `scripts/render.py` — 多格式统一渲染引擎（输出 `.html` / `.svg` / `.drawio` / `.pptx`）
- `scripts/editor_template.html` — 自包含离线 HTML 交互讲解与轻量白板编辑器模板

---

## 快速使用

### 1. 环境准备
* 生成 `diagram.html`、`diagram.svg`、`diagram.drawio`：**仅需 Python 3.8+ 标准库，无需安装任何第三方包**。
* 需要同时输出 `diagram.pptx` 时安装：
  ```bash
  pip install python-pptx
  ```
  *(若当前环境未安装 `python-pptx`，`render.py` 会自动提示并优雅跳过 `.pptx`，确保其他三种格式正常产出。)*

### 2. 一键排版并渲染

```bash
# 直接传入逻辑结构 plan.json，自动排版并生成 clean-light 主题的四合一产物
python scripts/render.py --plan examples/fullstack-arch.json --out out/fullstack --theme clean-light

# 一次生成全部 3 套主题
python scripts/render.py --plan examples/fullstack-arch.json --out out/fullstack-all --theme all

# 仅输出部分格式（如只出 html 和 svg）
python scripts/render.py --plan examples/fullstack-arch.json --out out/fullstack --formats html,svg
```

### 3. 搜索与查看主题/图标

```bash
python scripts/render.py --list-themes
python scripts/render.py --list-icons
python scripts/render.py --find-icon 数据库
```

---

## 图标库来源与扩充方法（给分发用户）

本套件默认内置 **67 个面向芯片设计、嵌入式与系统工程的高频图标**，均源自开源图标库 **Material Design Icons (MDI)**（Pictogrammers 社区维护，Apache 2.0 协议，可商用）。

如果你将本 Skill 分发给其他领域的用户，他们可以按以下方法找到风格完全统一的新图标（**同样也能搜到本套件目前使用的全套 MDI 图标**）：

1. **MDI 官方图标库（源头库，7000+ 图标）**
   * 官网：`https://pictogrammers.com/library/mdi/`（GitHub: `Templarian/MaterialDesign-SVG`）
   * 检索后直接下载 `.svg` 文件，风格与现有图标 100% 一致。
2. **Iconify 开源图标聚合站**
   * 官网：`https://icon-sets.iconify.design/`
   * 搜索并筛选前缀 **`mdi:`（Material Design Icons）** 即可找到本套件同源图标；如想切换其他风格，站内也收录了 `carbon`、`lucide`、`tabler` 等 150+ 套开源矢量图标集。
3. **Yesicon（中文检索最方便）**
   * 官网：`https://yesicon.app/`
   * 支持输入中文关键词搜索，在图标集筛选中勾选 **Material Design Icons**，即可直接下载对应 SVG。

### 把新图标接入本套件（仅需 2 步）
> **兼容性要求**：`render.py` 解析图标时会提取 SVG 中的 `<path d="...">` 并做单色填充（`fill`）。请务必选择**单色填充型 `<path>` SVG**（MDI 官网下载的图标全部满足），避免纯 `stroke` 描边或未合并的 `<circle>/<rect>` 图形。

1. 将下载的 `.svg` 放入 `icons/svg/`（例如 `my-queue.svg`）；
2. 在 `icons/catalog.json` 中新增一条映射：
   ```json
   "queue": {
     "mdi": "my-queue",
     "zh": "消息队列",
     "tags": "消息队列 queue kafka rabbitmq async 异步"
   }
   ```
   之后即可在 `plan.json` 中使用 `"icon": "queue"`，HTML / SVG / Draw.io / PPTX 会自动同步支持。
