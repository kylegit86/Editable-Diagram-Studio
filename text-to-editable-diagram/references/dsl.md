# plan.json 逻辑输入规范（无坐标 DSL）

AI 只需编写无像素坐标的 `plan.json`，由 `scripts/layout.py` 依据目标主题字体、字号和间距规则自动计算全部坐标并生成标准 `spec.json`。

---

## 顶层结构

```json
{
  "title": "标题（建议 ≤ 20 字）",
  "subtitle": "可选副标题",
  "pattern": "layered",
  "direction": "LR",
  "density": "standard",
  "groups": [ ... ],
  "nodes": [ ... ],
  "stages": [ ... ],
  "edges": [ ... ],
  "summary": { ... }
}
```

| 字段 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `title` | 建议 | 无 | 图表顶部主标题 |
| `subtitle` | 否 | 无 | 标题下方灰色小字说明 |
| `pattern` | ✔ | `"flow"` | 版式：`flow` / `layered` / `comparison` / `hub` |
| `direction` | 否 | `flow` 默认 `"TB"`；`layered` 默认 `"LR"` | 排布方向：`"TB"`（从上到下）或 `"LR"`（从左到右） |
| `density` | 否 | `"standard"` | 缩放密度：`"compact"` (0.9x) / `"standard"` (1.0x) / `"loose"` (1.1x) |

---

## node（节点）

```json
{
  "id": "c_gateway",
  "role": "card",
  "tone": "purple",
  "icon": "api",
  "lines": [
    "API 网关",
    "JWT 鉴权 · 限流",
    "services/gateway"
  ],
  "detail": "详细解释文案（不会挤在图上，在 diagram.html 中点击该节点即可展开阅读）。"
}
```

* `id`：全局唯一字符串标识。
* `role`：`card`（默认）/ `accent` / `process` / `output` / `human` / `solid` / `plain`。
* `tone`：`neutral` / `blue` / `green` / `purple` / `orange` / `red`（省略则使用 `role` 默认色）。
* `icon`：必须来自 `references/icons.md`，找不到就省略该字段。
* `shape`：`round`（默认）/ `rect` / `ellipse` / `diamond`。
* `lines`：字符串数组，**第 1 行为加粗标题（建议 2~8 汉字），后续 1~2 行为短说明（每行 ≤ 16 字符）**。
* `detail`：可选长文解释，用于 `diagram.html` 伴读展示。

---

## group（分组容器，用于 `layered` 和 `comparison`）

```json
{
  "id": "grp_access",
  "title": "接入与网关层",
  "tone": "blue",
  "icon": "network",
  "layout": "row",
  "nodes": ["c_client", "c_gateway"],
  "detail": "该分层的整体职责介绍。"
}
```

* `nodes`：该分组包含的节点 ID 列表（也可以直接内联写节点对象）。
* `layout`：组内排布方式，`"auto"`（默认）/ `"row"`（强行横排）/ `"col"`（强行竖排）/ `"grid"`（多列网格）。
* `rows`：进阶用法，显式指定组内二维行列，如 `"rows": [["dispatcher"], ["hw_i2c", "sw_i2c", "pio"]]`。

---

## stages（阶段数组，用于 `flow` 模式）

当 `pattern` 为 `"flow"` 时：
* 若写明 `stages`，可精准控制每一阶段的串行或并行节点：
  ```json
  "stages": [
    ["in_spec", "in_rtl"],
    "ai_engine",
    ["chk_lint", "chk_cdc", "chk_func"],
    "report_out"
  ]
  ```
* 若省略 `stages`，`layout.py` 会自动根据 `edges` 进行拓扑分层排序。

---

## edge（连线 / 箭头）

```json
{
  "id": "e1",
  "from": "c_client",
  "to": "c_gateway",
  "label": "HTTPS",
  "both": false,
  "dashed": false,
  "routing": "auto",
  "tone": "neutral",
  "detail": "该调用链路的具体协议、鉴权和超时策略说明。"
}
```

* `routing`：`"auto"`（默认：无遮挡走直线，若跨节点遮挡自动切换正交折线）/ `"straight"` / `"elbow"`。
* `label`：建议 2~6 个字，渲染器会自动居中放置在连线上并加背景遮罩。
* `both`：`true` 表示双向箭头。

---

## summary（跨栏总结卡片，常用于 `comparison` 模式）

```json
"summary": {
  "id": "conclusion",
  "role": "accent",
  "tone": "blue",
  "icon": "review",
  "lines": ["选型建议", "高频验证用硬件加速，复杂场景保留软件兜底"]
}
```
