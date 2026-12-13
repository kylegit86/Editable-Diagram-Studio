# 图标来源

本目录的图标取自 **Material Design Icons**（Pictogrammers 社区维护），按其 Pictogrammers Free License
（图标部分为 Apache 2.0，可商用）再分发，许可证全文见 `LICENSE-MDI.txt`。官网：https://pictogrammers.com/library/mdi/

- `svg/`：只收录 `catalog.json` 里挑选过的图标（统一用一个图标体系，保证风格一致，且已按芯片设计场景筛选）。
- `catalog.json`：我们自己的图标名 → MDI 文件名，附中文名和关键词（供 `render.py --find-icon` 搜索）。
- 增加图标：把 MDI 的 svg 放进 `svg/`，在 `catalog.json` 里加一条；不要混入别的图标库，否则风格会不一致。
