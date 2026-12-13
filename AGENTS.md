# Editable-Diagram-Studio 工作区指令

本仓库包含两个**完全独立自包含、共用同一设计系统**的可编辑图解 Skill。处理图表相关任务时，请根据输入类型按需路由，并在动手前完整阅读对应子项目的 `SKILL.md`：

## Skill 路由规则

1. **文生可编辑图（`text-to-editable-diagram`）**
   - **触发场景**：当用户要求将复杂文字、项目代码架构、调用链路、技术原理或方案对比转化为可视化图解、流程图、架构图，或要求"画张图解释一下""输出图形化说明"时。
   - **执行要求**：先完整阅读 [text-to-editable-diagram/SKILL.md](./text-to-editable-diagram/SKILL.md) 与 [text-to-editable-diagram/references/dsl.md](./text-to-editable-diagram/references/dsl.md)。只负责提炼结构和精炼文案，编写无坐标的 `plan.json`（长段解释写入 `detail`），严禁手算像素坐标；调用 `text-to-editable-diagram/scripts/render.py --plan <plan.json> --out <out_dir>` 生成 `.html` / `.svg` / `.drawio` / `.pptx`。

2. **图生可编辑图（`image-to-editable-diagram`）**
   - **触发场景**：当用户提供一张已有的流程图/架构图截图，要求将其精准还原为可二次编辑的原生 `.pptx` 时。
   - **执行要求**：先完整阅读 [image-to-editable-diagram/SKILL.md](./image-to-editable-diagram/SKILL.md) 并严格按其规范还原。

## 仓库维护约束

- **保持两个子项目独立自包含**：`image-to-editable-diagram/` 与 `text-to-editable-diagram/` 各自维护完整的 `themes/`、`icons/`、`scripts/` 与文档，不得在脚本间跨子项目导入，以确保各自可直接打包至 `release/` 独立分发。
- **尊重设计系统一致性**：新增或调整主题配色、语义角色（`role`）、语义色调（`tone`）或 MDI 图标规范时，保持两个子项目的视觉语言一致。
- **`image-to-editable-diagram/` 稳定性**：除非用户明确要求修改，否则保持 `image-to-editable-diagram/` 原有代码稳定。
