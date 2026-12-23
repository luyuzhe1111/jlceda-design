# 离线核查

Python 3.9+ 标准库。脚本路径相对技能目录，输入与报告用项目路径。默认每类只显示 3 个例子，`--limit 0` 只给统计，`--report` 写完整 JSON 到指定新文件。退出 0 表示所比字段或几何检查通过，1 有差异，2 输入或执行错误。只读文件时无需启动 EDA。

## 外框预检

```sh
python scripts/check.py bounds placement.json --report boxes.json
```

每次读一张图页或一块 PCB 的矩形区域。以下是本工具的输入格式，坐标须由实际图形整理。每个框依次写 `[xmin, ymin, xmax, ymax]`，宽高均大于零。整份文件共用一个坐标系和单位（`mm`、`mil` 或 `10mil`），脚本不换算单位。

```json
{
  "kind": "pcb",
  "unit": "mm",
  "area": [0, 0, 40, 20],
  "items": [{"id": "U1", "side": "top", "box": [4, 6, 14, 16]}],
  "keepouts": [{"id": "H1", "side": "both", "box": [20, 6, 26, 12]}]
}
```

- `kind=sch` 时所有对象省略 `side`。取旋转、镜像、文字排版后的可见范围。可把符号、位号和值合为一框，独立网标另列，避免重复计入。标题栏、装订区列入 `keepouts`。
- `kind=pcb` 时每项写 `side`，可用 `top`、`bottom` 或 `both`。统一到同一板坐标系。双面占用的结构会与两面比较，穿板件按实际伸出范围建框。单面器件与另一面的器件不互查。需要装配间隙时先按项目依据扩框并记录余量，避免两边重复加整份间隙。
- `area` 是允许摆放的矩形，允许贴其边界。`items` 至少一项，`keepouts` 无禁区时写空数组。所有编号唯一。不要用器件原点或中心点替代外框。已有变换后的多边形时可先查本机 `SYS_Math.getBBox`，按返回的 minX、minY、maxX、maxY 整理。
- `OUTSIDE` 给出越界物体全框，`COLLISION` 和 `KEEPOUT` 分别给出物体间或物体与禁区的交集。点接触、边接触也会提示，标为 `touch=true`。报告用字符串保留坐标精度。禁区之间不互查。
- 结果仅覆盖输入矩形。对照原图核实异形外框造成的误报、遗漏对象和真实间隙。移动后重新读取外框，复查引线端点或焊盘网络。另核异形板框、开槽、铜与过孔、三维干涉和原生规则。

## 接线几何

```sh
python scripts/check.py wires plan.json --report wire-details.json
```

每次一个图页的局部方案，包含边界处实际端点、标签端子与邻线。坐标同单位，T 点在主线中显式增加顶点。示例为两个焊脚间一根线。

```json
{"terminals":[{"id":"U1.3","net":"OUT","at":[10,20]},{"id":"R1.1","net":"OUT","at":[30,20]}],"wires":[{"id":"w1","net":"OUT","points":[[10,20],[30,20]]}]}
```

查零长、斜线、端点冲突、缺端点、未拆 T 和重叠。`geometry_ok` 为真仍要查看 `crossings_without_junction_count` 和 `separate_groups_by_net_count`。同名分组须按网标作用域确认。接线检查不查图文碰撞，也不证明原生网表。

## 逐脚或实体盘

```sh
python scripts/check.py nets expected.csv schematic.enet --report pin-details.json
python scripts/check.py nets schematic.enet pcb.enet
python scripts/check.py nets expected-pads.csv readback-pads.tsv --physical
```

- CSV/TSV 用 `ref,pin,net` 或 `位号,引脚,网络`，每脚一行，保留脚号前导零。UTF-8 或有 BOM 的 UTF-16。`.enet/.json` 接受对象 `components → props.Designator + pinInfoMap → number/net`，脚号缺失时使用映射键。先验实际字段，若为 `pins` 数组或其他格式，按证实的映射另转 CSV，核转换数量及未映射项。不可仅改后缀。
- 两侧须来源独立、范围同口径。核每个空网、拆网/并网候选与缺失脚。网名不同可能是重命名。多单元、异号映射、非 PCB 件先核再转换。`--physical` 两侧均用一行一实体盘的表，同号同网保留数量。插件孔正反面重复记录先按实体归并。字段比对不判实际铜连通。

## 转板三方核对

```sh
python scripts/check.py handoff expected.csv schematic.enet pcb.csv --report handoff.json
```

按顺序提供独立连接预期、同版原理图网表和 PCB 逻辑针网表。格式同上方 `nets`。先核板号、变体和图页范围，按作用域区分跨页同名网。将异号焊盘映射为逻辑脚，记录排除的机械件和非 PCB 件。每份表按位号和脚号唯一，大小写及前导零保留。不要复制回读结果生成预期。缺少独立预期时用 `nets`，明确只验证图板一致性。

| 分类 | 对比结果 | 优先复查 |
|---|---|---|
| `pcb_only` | 仅 PCB 与预期不同 | 转板变更清单、封装脚号、板上改网 |
| `schematic_only` | 仅原理图与预期不同 | 图页版本、端点、网标作用域 |
| `shared_deviation` | 图板一致，均与预期不同 | 接口定义、原理图源头、预期表版本 |
| `all_different` | 三方各不相同 | 板号、变体、脚号映射与改版顺序 |

`union_pins` 统计三表出现过的全部脚，`matching_pins` 为三方相同的脚数。差异中 `null` 表示缺行，`""` 表示有脚但网名为空。三方都为空也算一致，另查 `blank_pins` 中每个脚的悬空依据。三表都漏掉的脚无法检出。分类只提示复查方向，不能据此自动改网。实体盘数量另跑 `nets --physical`，实铜、飞线与 DRC 仍需独立核验。

## 装配三方核对

```sh
python scripts/check.py assembly bom.csv cpl.csv --fitted fitted.csv --unit mm --report assembly.json
```

BOM 和独立原生应装清单用 `ref,qty,footprint,LCSC`，同组多个位号用双引号包裹逗号列表。坐标表用 `ref,footprint,LCSC,x,y,side,rotation`，每件一行，side 用 Top/Bottom。LCSC 可缺，只有双方有值时才能对比，核对覆盖数。坐标无后缀时按来源明确 `--unit mm` 或 `--unit mil`。手装差异用 `--bom-only "J1=手焊"` 等逐项说明。缺 `--fitted` 只比两表，不能发现共同漏件。脚本查表间集合、封装、可比料号和基本格式，坐标位置与角度仍要对着实板装配视图核。
