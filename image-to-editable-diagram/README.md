# image-to-editable-diagram

<p>
  <img src="https://img.shields.io/badge/语言-简体中文-2563eb?style=flat-square" alt="简体中文" />
  <a href="./README_EN.md"><img src="https://img.shields.io/badge/Language-English-64748b?style=flat-square" alt="English" /></a>
  <a href="../README.md"><img src="https://img.shields.io/badge/⬅_返回总项目-Editable--Diagram--Studio-0f172a?style=flat-square" alt="Back" /></a>
</p>

把图片版流程图还原成可编辑的 .pptx，外观统一套用主题。思路：模型只做"看图 → 写 spec.json（结构+角色）"，样式、渲染、校验全交给脚本。

## 目录
- `SKILL.md` — 给模型看的工作流（核心）
- `references/spec.md` — spec 字段说明、主题文件格式
- `icons/` — 图标库：Material Design Icons 精选 67 个（面向芯片设计：门电路、波形、状态机、存储器、芯片、板级等），带中文名和关键词；`icons/sheet.png` 是预览图；许可见 `icons/NOTICE.md`
- `themes/` — 风格主题（clean-light 简洁浅色 / dark-tech 深色科技 / corporate-blue 企业蓝灰）
- `examples/` — 两张真实图的标准答案：`ai-static-verification.json`（竖向流程）、`i2c-test-platform.json`（分组 + 总线 + 双向箭头，附原图 png）；`examples/out/` 是它们在三个主题下的成品
- `scripts/render.py` — spec → pptx/svg/png，带校验
- `scripts/imgtools.py` — 量尺寸 / 网格 / 放大 / 取色 / 对比

## 选风格
`python scripts/render.py spec.json --out out/ --theme dark-tech`
- `--list-themes` 看有哪些主题；`--theme all` 每个主题各出一份（输出到 out/<主题名>/）。
- 同一份 spec 换主题不用改，直接重新渲染。默认主题是 clean-light。

## 找图标
`python scripts/render.py --find-icon 时钟`（搜名字/中文/关键词）、`--list-icons`（完整清单）。清单也在 `references/icons.md`。

## 安装
`pip install python-pptx pillow`；想要 PNG 预览，再装 LibreOffice + poppler，或 `pip install cairosvg`。

## 交给 Codex 等代码代理
1. 把整个文件夹放进项目（比如 `tools/image-to-editable-diagram/`）。
2. 在项目的 `AGENTS.md` 里加一句：
   `遇到"把图片还原成可编辑流程图/PPT"的任务，先完整阅读 tools/image-to-editable-diagram/SKILL.md 并严格照做。`
3. 提示词：`把 input/xxx.png 还原成可编辑的 pptx，用 dark-tech 主题，输出到 out/。`

## 怎么判断它好不好用
准备 5–10 张不同的图，让它各做一遍，每张记录：文字是否一字不差、元素数量是否一致、位置偏差、role 选得对不对、修正轮数。哪一项总出错，就把对应规则加粗写进 SKILL.md，或在 render.py 里加一条校验。

## 还没做的
- 把主题配色写进 .pptx 的主题（用户手动加元素时，取色板里就是主题色）。
