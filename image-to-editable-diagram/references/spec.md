# spec.json 字段说明

spec 只描述**结构、位置、角色、色调**。具体颜色、字号、粗细、圆角、字体全部来自主题（`themes/*.json`），在 spec 里写这些会报错。
所有长度单位都是**原图像素**。每个元素的 `id` 必须唯一。`elements` 按从下到上的叠放顺序写：先写外框，再写分组，再写里面的卡片，再写线，最后写需要压在线上的框。

## canvas
`{"width": 917, "height": 1096, "density": "compact"}`
`density`：`compact` / `standard`（默认）/ `loose`，把所有文字、图标、间距整体缩放为 0.9 / 1.0 / 1.1。原图文字偏小就用 compact。不能写 background。

## role 与 tone
- **role**（这个框是什么）：container 外框 / group 带标题分组 / card 卡片（=input=default）/ accent 突出框 / solid 实心块 / plain 淡色块（=check）/ process、output、human 预设。
- **tone**（什么色调）：neutral 灰 / blue 蓝 / green 绿 / purple 紫 / orange 橙 / red 红。不写就用 role 的默认色调（process 蓝、output 绿、human 橙，其余灰）。
- 同一个 role+tone 在不同主题里长得不同，含义不变。tone 也可以写在 row 上（item 继承）、line 和 dot 上。

主题里各 role 的字号（标准密度，标题行 ≥ 说明行，由主题校验保证）：group 标题 26 / card 20+18 / accent、plain、solid 22+20 / 页面标题 title 40、heading 26、label 24、body 20、caption 18。

## box（方框/卡片/分组）
| 字段 | 必填 | 默认 | 说明 |
|---|---|---|---|
| id, x, y, w, h | ✔ | | 左上角坐标和宽高 |
| role | | default | 见上 |
| tone | | role 默认 | 见上 |
| lines | | [] | 框内文字，**只能写字符串**；第 1 行是标题行，其余是说明行 |
| icon | | 无 | 图标库里的名字（`references/icons.md`，或 `--find-icon 关键词`）。普通框：图标在文字上方；**group：图标在标题左边** |
| shape | | round | rect / round / ellipse / diamond |
| align | | center | left / center / right（group 固定靠左） |

group 的标题在左上角，卡片要从标题栏下面开始放（大约距分组顶部 55px 起）。

## row（一行并排的方框）
`{"type":"row","id":"impl","role":"card","x":42,"y":671,"w":823,"h":78,"gap":9,"items":[{"id":"a","tone":"green","lines":["…"]}, …]}`
- 宽度 `w` 减去间距后**等分**给每个 item（item 可写 `"weight":2` 占两份）；
- `role`、`tone`、`icon`、`align` 写在 row 上是每个 item 的默认值，item 里写的优先；
- 箭头可以直接用 row 的 id 代表"这一整行"。

## text（无边框文字）
`id, x, y, w, h, lines(字符串), style, align(默认 center)`。`style`：title 页面标题 / heading 小标题 / label 较大的标注（如总线名 SDA）/ body 正文（默认）/ caption 灰色小字（如箭头旁的说明）。文字在 h 内垂直居中。

## arrow（箭头）
| 字段 | 说明 |
|---|---|
| from, to | 方框 id / row 的 id / id 数组 / `[x, y]` 坐标 |
| both | `true` = 两端都有箭头（双向） |
| gap | 两端各缩短多少像素（默认 0） |
| from_side, to_side | top/bottom/left/right，默认按相对位置自动判断 |
| dashed | 虚线 |

箭头颜色和粗细由主题决定。`gap` 为 0 且两端都是单个方框 id 时箭头会"粘"在方框上（在 PowerPoint 里拖动方框，箭头跟着走）。

## line（折线：总线、导线）
`{"type":"line","id":"sda","tone":"blue","weight":"normal","points":[[200,769],[200,832],[826,832]]}`
- `points`：至少两个点，按顺序连成折线（拐弯处圆角连接）；
- `weight`：thin / normal（默认）/ thick；`tone`：线的颜色（默认 neutral）；`dashed`：虚线；
- 线没有箭头；要带箭头请用 arrow。

## dot（连接点）
`{"type":"dot","id":"d1","x":307,"y":832,"tone":"blue"}`：以 (x, y) 为圆心的实心圆点，大小由主题决定，用来表示线与线的交汇。

## 常见坑
- 字号固定，文字放不下就加宽/加高方框，或 density 调小一档。中文字宽约等于字号，英文约 0.55 倍字号。
- 先写底层再写上层，否则被盖住。线要先于压在它上面的框。
- 不确定的坐标宁可先估一个，渲染后用 compare 看偏差再调。

## 主题文件（给维护者）
`themes/<名字>.json`：`canvas_bg`、`font`、`text.{title,heading,label,body,caption}`、`arrow`、`lines.{thin,normal,thick}`、`dot_radius`、`tones.{neutral,blue,green,purple,orange,red}`（每个含 tint/stroke/ink/solid/on_solid/on_solid_sub）、`roles.{container,group,card,input,default,accent,process,check,output,human,plain,solid}`。
role 里的颜色可写 `"@tint"`、`"@stroke"`、`"@ink"`、`"@solid"`、`"@on_solid"`、`"@on_solid_sub"`，表示取当前 tone 的对应颜色；`line2.size` 不能大于 `line1.size`，否则渲染前会报错。
新增风格：复制一个现有主题文件改颜色即可，文件名就是 `--theme` 的值。

## 图标库（给维护者）
`icons/catalog.json` 是图标名 → MDI 文件的对照表（含中文名、关键词），`icons/svg/` 放对应 svg。图标在 .pptx 里是**单个原生自由形状**，填充色取主题，可直接改色、缩放。
增加图标：把 MDI 的 svg 放进 `icons/svg/`，在 `catalog.json` 加一条，再运行 `python scripts/render.py --list-icons > references/icons.md` 和 `--icon-sheet --out icons/` 刷新清单与预览。不要混入别的图标库。
