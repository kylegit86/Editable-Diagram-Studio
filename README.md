# Editable-Diagram-Studio（可编辑图解工坊）

<p>
  <img src="https://img.shields.io/badge/语言-简体中文-2563eb?style=flat-square" alt="简体中文" />
  <a href="./README_EN.md"><img src="https://img.shields.io/badge/Language-English-64748b?style=flat-square" alt="English" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-16a34a?style=flat-square" alt="MIT License" /></a>
</p>

> **将 AI 生成的视觉化解释，与原生可二次编辑的工程交付物统一起来。**

---

## 为什么有这个项目？

在使用 ChatGPT 等对话式 AI 时，我们经常会体验到它生成图形化解释的能力——美观、直观、一眼就能看懂复杂逻辑。但在实际工程与办公场景中，这类对话内置图形存在两个痛点：

1. **看图容易改图难**：很多时候 AI 画的图 90% 都很好，只是几个字需要调整、或想增删一两个分支，却只能整张截图或重新对话抽卡，无法直接二次编辑；
2. **文字解释过长时难以消化**：当让 AI 介绍一个复杂代码项目或技术原理时，大段纯文字阅读负担极重；而一旦用一般绘图工具生成图片，又容易风格不统一、在不同软件和系统上显示走样。

**Editable-Diagram-Studio** 的核心思路是：**用同一套标准化的可视化组件库（Design System：主题配色 + 语义角色 `role` + 语义色调 `tone` + 统一矢量图标规范），驱动两个方向互补的子项目**，既保留“ChatGPT 组件库式”的统一审美，又确保产物随时可导出、可离线渲染、可二次编辑。

---

## 两个独立子项目定位对比

两个子项目均保持**完全独立自包含**（各自内置 `themes/`、`icons/`、`scripts/` 与说明文档），可以分别打包为 `.zip` 分发给不同团队或在不同 AI Agent（Antigravity、Claude Code、Codex、Cursor 等）中使用。

| 子项目 | 一句话定位 | 输入 | 核心输出 | 典型使用场景 |
|---|---|---|---|---|
| **[image-to-editable-diagram](./image-to-editable-diagram/)** | **图生可编辑图**（逆向复刻） | 已有流程图/架构图截图 | `.pptx`（原生形状+粘连连接器+矢量图标）+ `preview.svg/png` | 把 ChatGPT 等生成的示意图截图精准还原成可汇报、可改字的 PPT |
| **[text-to-editable-diagram](./text-to-editable-diagram/)** | **文生可编辑图**（正向图解） | 复杂文字说明、代码架构逻辑、对比需求 | `diagram.html`（交互式讲解+轻量编辑器）+ `diagram.svg`（内嵌可恢复状态）+ `.drawio` + `.pptx` | 让 AI 解释复杂项目或长文档时，先降维提炼结构，再自动排版出图并支持二次编辑 |

---

## 共享设计系统（可视化组件库）

两个子项目严格遵守同一套视觉规范，保证生成的所有图表外观高度一致：

* **三套内置主题**（`themes/*.json`）：
  * `clean-light`（简洁浅色，适合文档与打印）
  * `corporate-blue`（企业蓝灰，实心主节点突出主次，适合正式汇报）
  * `dark-tech`（深色科技，适合看板与大屏演示）
* **统一语义角色（`role`）**：`container` / `group` / `card` / `accent` / `solid` / `plain` / `process` / `output` / `human`
* **统一语义色调（`tone`）**：`neutral` / `blue` / `green` / `purple` / `orange` / `red`
* **统一图标规范（`icons/`）**：基于 **Material Design Icons (MDI)**（Apache 2.0 协议）精选的 67 个单色矢量图标，面向芯片设计与嵌入式/系统工程领域（详见各子项目的 `icons/NOTICE.md` 与 `references/icons.md`）。

---

## 目录结构

```text
Editable-Diagram-Studio/
├── README.md                          # 本文件：项目起源、双 Skill 对比与维护备忘
├── AGENTS.md                          # 工作区自动路由规则：按任务类型自动调用对应 Skill
├── image-to-editable-diagram/         # 子项目 1：已有图片 -> 可编辑 PPT（独立自包含）
├── text-to-editable-diagram/          # 子项目 2：复杂文本/代码 -> 自动排版与多格式可编辑图解（独立自包含）
└── release/                           # 各自打包后的独立 .zip 发布目录
    ├── image-to-editable-diagram.zip
    └── text-to-editable-diagram.zip
```

---

## 维护备忘（TODO / 已知记录）

* **`image-to-editable-diagram` 的 `python-pptx` 依赖降级问题（由 Gemini 4 提出）**：
  * 当前 `image-to-editable-diagram/scripts/render.py` 中会先无条件执行 `build_pptx()` 再执行 `build_svg()`。如果运行环境的 Python 未安装 `python-pptx`，脚本会直接报错退出，导致纯标准库即可生成的 `preview.svg` 也无法输出。
  * 按当前规划暂不改动 `image-to-editable-diagram` 原有代码以保持稳定；该优雅降级机制已在新建的 `text-to-editable-diagram` 中优先实现，后续如需同步回 `image-to-editable-diagram` 可参考处理。
* **各子项目单独打包方式**：
  * 直接分别压缩 `image-to-editable-diagram/` 或 `text-to-editable-diagram/` 文件夹至 `release/` 即可独立分发使用，两者互不依赖。
