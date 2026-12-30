# 从一句改版需求到可复查的候选

先分清只审查、输出新副本、直接改工程。把用户要求拆为允许改的对象、旧值与目标值、禁止改动的对象、复查指标。多项改动先确定依赖。审查只读，允许输出候选时在工程同步目录外新建文件。

## 校验原生源码

桌面版 CLI 可用时，运行以下命令，路径相对技能目录。

```sh
python scripts/native.py validate page.esch2
python scripts/native.py validate board.epcb2
```

输入是文件夹工程中的图页或 PCB 源文件。使用官方 `format validate --file`，无需连接已打开的窗口。路径不在 PATH 时把 `--exe "官方程序路径"` 放在子命令前。外层调用成功仍需读内部校验结果。退出码 0 表示该项未见错误和警告，1 表示存在报错、警告或候选偏差，2 表示输入、工具或执行异常。保留 info 中不能跨文件查证的引用。每份最多显示前 12 条诊断，详细输出用官方命令读取。

若出现 `LINE_GROUP_DANGLING`，定位该行的 `lineGroup` 和同一 SCH_PAGE 内的 WIRE 或 BUS。根据实际端点、网络名与相邻分支核对归属。不要按距离猜组或删除悬空段来消错。修正后重新校验该文件，再检查 [原理图](schematic.md) 和 [转板三方核对](checks.md#转板三方核对)。

修复原理图时，先从独立设计意图或已核准基线列出该组全部端点和相邻分支。把拟修改段与相接旧段共同送入 [接线预检](checks.md)，在 T 形接点拆段并核实端子身份。落图后等待画布重建，再对比逐脚网表和图面。若引用恢复但引脚跨网，暂停转板，按位号和引脚追查标签作用域与接点。不要把修后网表另存为预期值。

## 同组的导线段有没有真正接到一起

对已合并的 .esch2 源码运行 `python scripts/native.py wire-groups page.esch2`。只读检查先调用官方校验。若返回错误或警告，先处理并复验。随后按图页 UUID 和 WIRE / BUS 编号分组，依据 LINE 的起止点构图。坐标统一为 Y 朝上，单位 0.01 英寸。缺少方向标记按官方定义视为朝下。精确比较坐标，不用容差自动补线。

- 查 `wire_groups` 下的页数、组数、线段数和 `issues_count`。有问题或全文件找不到可检查的组时退出 1。最多列出 10 个问题。每个分离的组最多展示 4 块，各取一条代表线段，行号按源文件从 1 开始。代表线段仅用于定位，未必是距离最近的两段。
- `DISCONNECTED_ENDPOINTS` 表示按显式共端点分成多块。查组号、真实端点、网标和 T 形接点。几何交叉或端点落在另一段中部，不自动加结点。`ZERO_LENGTH`、`DUPLICATE_SEGMENT` 和 `EMPTY_GROUP` 分别标记零长、整段重叠（含反向）和空组。查明原因再处理，勿按距离并组或直接删段。
- `connected` 只说明各组内部达到上述几何要求。它不核引脚连接、局部重叠、跨组短接、网络名称、总线成员或跨页连通。等编辑器重建后，核对[独立预期、实际网表及转板差异](checks.md#转板三方核对)。在 PCB 上沿相应网络逐层追到分支与过孔，分别记录已查路径和未核段。

## 同页导线在哪里接触

转板前，或改动过导线端点、分支或网标时，运行 `python scripts/native.py wire-groups page.esch2 --contacts`。保留组内检查，额外逐页扫描 WIRE 的非零长 LINE。按 Y 向上、0.01 英寸为单位精确比较中心线，不加吸附容差。交点坐标按字符串输出，可为分数。结果按线段对统计，同一位置可能出现多对。

| `contacts` 中的记录 | 含义与处理 |
|---|---|
| `review` 中的 `SHARED_END` | 不同 WIRE 共端点。核实是否误碰或误拆组，即使 NET 同名也要核实。同组正常共端点不报 |
| `review` 中的 `UNSPLIT_T` | 一个端点落在另一段内部。确认同网分支才拆段，异网则核查实际连接目标与走向 |
| `review` 中的 `OVERLAP` | 两段共线且有长度重叠，`span` 给出范围。查重复线、折返、所属组及锁定状态，不直接删线 |
| `crossings` 中的 `CROSSING` | 两段都在中部经过交点。仅记录，不推断相连或绝缘 |

`review_count` 和 `crossing_count` 分别给出总对数，各展示前 10 对。按图页、行号、线段与组 ID 定位。`net` 仅取该组唯一的非空字符串 NET 属性，缺失或多条显示 null。网名不参与几何判定。组内检查失败、有待复核接触或全文件无可查 WIRE 均退出 1。为限制计算量，横向投影相交的候选对累计超过 50 万时退出 2，请分图页检查。

接触扫描跳过 BUS 和零长线段，分别计数，组内检查仍保留。扫描不核引脚、网标作用域、总线成员或跨页关系。原生格式校验和几何检查通过后，仍要等图页重建，按[转板三方核对](checks.md#转板三方核对)比对预期、实际图纸网络与 PCB 焊盘。不得仅凭交点改网或宣布短路。

## 按修订单接回单个端点

仅在已确认接线意图并允许输出新文件时使用 `repair-wire`。有现成候选可直接用 `audit-wire` 只读审查。先核真实引脚、网标、锁定状态和对接关系，不按最近距离自动选择对接线。

```json
{"document":"abcdef0123456789","group":"a000000000000001","id":"a000000000000003","endpoint":"end","mate":"a000000000000004","from":[139,100],"to":[140,100]}
```

`document` 是 SCH_PAGE 的 UUID，`group` 是 WIRE 编号，`id` 是待延长的 LINE，`endpoint` 可选 start 或 end，`mate` 是同组对接 LINE。from 和 to 都按 X、Y 顺序写数值，单位 0.01 英寸，Y 朝上。源码中向下的 Y 轴会换算回来。

```sh
python scripts/native.py repair-wire gap.esch2 repair.json preview.esch2
python scripts/native.py audit-wire gap.esch2 repair.json preview.esch2
```

- 基线须只有一处组内端点分离，指定 WIRE 恰好分成两块。目标端点只能沿原水平或垂直方向延长到 mate 的端点。补线部分接触第三条 LINE、与对接段重叠、涉及组合 WIRE 或显式锁定时拒绝。旧文件可能没有 locked 字段，缺省不会拦截，须另核实际锁定状态。
- 退出 0 时还要查 `exact` 和 `candidate_groups`。前者表示字节与修订单一致，后者描述实际候选。不要把 `repair.planned` 当作回读结果。官方校验报错、警告或候选不一致返回 1。修订单不适用、输入异常或输出已存在返回 2。无法确定的分支、总线或跨组连接，改在编辑器核实。
- 只核 LINE 几何，不检查元件引脚和标签落点。勿覆盖工程同步目录。真实修改走[官方 CLI](cli.md)，等画布重建后核[逻辑网表与转板](checks.md)，在 PCB 逐层复查受影响的端点、分支及过孔。

## 在图页副本中重排直线

适用于同一张图页上原本直连的两脚，中间需要给注释或其他对象留空间。先确认用户允许生成副本。新建 `reroute.json`，只含 `document`（图页 UUID）、`group`（WIRE 编号）、`id`（原 LINE 编号）、`route`（[两脚避障](checks.md#两脚避障)的完整输入对象）。输入原始约束，工具会重新规划。若指定了[引脚直出距离](checks.md#按引脚预留直出距离)，在修订单的 `route.pins` 中逐脚填写 `lead`，写入与复核使用同一份修订单。坐标单位 0.01 英寸，计划及目标段均须 Y 向上，两个脚须依次精确匹配原段起止点。

```sh
python scripts/native.py reroute-wire straight.esch2 reroute.json preview.esch2
python scripts/native.py audit-route straight.esch2 reroute.json preview.esch2
```

- 限已合并的单图页快照、单段正交 WIRE 和唯一隐藏 NET，网名须与计划一致。锁定、组合、可见网标、分支、无路、无需绕行或超过 256 段时停止。旧版未写 locked 时另查实际锁定。已有副本用第二条只读复核。
- 原段与其他 LINE 接触时停止。候选各段到同页其他 LINE 中心线的距离须严格大于 `margin`，含不同 Y 轴方向的邻线。默认只复核所选路径。希望规划时就避让邻线，可用下节的 `--avoid-lines`。引脚、本体、文字和实际线宽须自行核入，不会从工程库自动提取。
- 保留原 WIRE、首段编号、属性和样式，追加同组 LINE。`reroute` 描述预期改动，`candidate_groups` 描述候选端点。`exact` 逐字节比对，重排记录或重新序列化也会报差异。保留原始副本供核查。
- 在真实工程中另查授权、锁定、端点和引脚归属。仅改变图面走向时，预期逐脚网络和 PCB 同步差异均为零。重开后核对网表、图面与原生检查，遇到改网或器件变化先暂停同步，追查目标组、网标和分支。

## 寻路时避开图页邻线

同页已有导线或总线经过改线窗口时，在生成与只读复验两步使用相同选项。保持修订单里的 `avoid`，继续保护器件、注释和预留区域。

```sh
python scripts/native.py reroute-wire page.esch2 reroute.json detour.esch2 --avoid-lines
python scripts/native.py audit-route page.esch2 reroute.json detour.esch2 --avoid-lines
python scripts/native.py wire-groups detour.esch2 --contacts
```

- 读取同一图页内其他 LINE，将端点统一到 Y 向上。所有相邻线段都要避开，包括同名网络、不同组的线段和总线段。原线已有接触时停止，不推断接点或自动拆分。目标仍限符合上节条件的单段 WIRE。
- 按 `margin` 向外扩大搜索窗口，筛出外接框与之相交的邻线。寻路时检查每条完整栅格边到有限线段的距离，含斜线、端点及栅格点之间的相交。距离等于留距也拒绝。合并直线段后再逐段复核。窗口栅格点数乘以筛出的邻线数超过 50 万时，缩小窗口后重试。
- `reroute.line_avoidance` 的 `points` 是规划折点及两端，`considered` 是参与检查的邻线数，`closest` 报告这些邻线中最近的源文件行号和中心线距离，无参与对象时为 null。单位 0.01 英寸。留距需考虑实际线宽。没有合规路径时不生成副本，不自动降低留距。
- 接触扫描只检查 WIRE，不能替代原生 ERC、标签与真实引脚核对。图页重建后，按[转板三方核对](checks.md#转板三方核对)复查原理图网表与 PCB 焊盘。

## 离线比较 T 接方案

先核实[三脚输入](checks.md#三脚同网-t-接)，在技能目录运行下面的命令。使用新文件名。脚本只生成 SVG，不需要专业版 CLI。

```sh
python -B scripts/preview.py tee assets/selftest/tee-neighbor.esch2 assets/selftest/tee-order.json local-preview-tee.svg --json
```

- 左图画原直线，绿色空心点标出计划接入的第三脚。中图按指定矩形和出脚方向规划，随后与原图其他 LINE 逐段比较。邻线到任一参考段的中心线距离小于或等于 `margin` 时，给可见邻线加红色外框。右图使用与 `reroute-wire --tee` 相同的规划及内存回读，实心白点是三段共端点。
- 看 `draft_junction` 与 `junction`。教学例中，第 8 行挡住参考支线，接点由 (56, 46) 改到 (64, 46)。`third` 仍为 (60, 60)。主线分成两条折线，支线长 18，三条折线合计 9 段。长度和留距以 0.01 英寸为单位，图中笔画仅用于辨认。
- `draft_conflicts` 统计冲突的邻线记录数，`conflict_lines` 最多列前 10 个源文件行号。参考规划无解时前者为 null。考虑留距时会检查窗外紧邻的对象，`visible_neighbors` 只数可见记录。`closest` 指避障方案在筛选范围内最近的邻线，可能为空。
- 避障规划无解、栅格投影小于 8 像素或可见邻线与矩形合计超过 500 项时停止，不生成 SVG。图内不展开真实器件和文字。预览不验证接线端身份、网表或 ERC。确认后再用下节命令生成和复验图页副本。

## 在图页副本上增加 T 接

需要专业版 CLI。沿用[直线重排](#在图页副本中重排直线)的四个字段和保护条件，在 `route` 中填写[三脚输入](checks.md#三脚同网-t-接)。只接受一张图页、原先没有分支的单段正交 WIRE、唯一隐藏 NET 和未锁定目标。头两脚按顺序匹配原段起止点。第三脚为计划接入的同网端点，若已落在原线上先核实原有接线。以下命令在含 SKILL.md 的目录运行。输出文件须为新文件。

```sh
python -B scripts/native.py reroute-wire assets/selftest/tee-neighbor.esch2 assets/selftest/tee-order.json local-tee.esch2 --tee
python -B scripts/native.py audit-route assets/selftest/tee-neighbor.esch2 assets/selftest/tee-order.json local-tee.esch2 --tee
python -B scripts/native.py wire-groups local-tee.esch2 --contacts
```

- 生成和审核都要明确传 `--tee`。主线和支线自动避开同页其他 LINE，沿用 `--avoid-lines` 的严格留距规则。先定主线，再垂直接入直段中部。默认只试一条主线。可在修订单的 `route` 对象内指定 `"alternatives": 5` 来[比较备用主线](checks.md#比较三脚接线的备用主线)。回读时沿用同一修订单，核对 `reroute.comparison` 和实际拆段位置。所有候选均无法接入时不生成副本。原生版本限三条折线合计 256 个直段。
- 复用原 WIRE、隐藏 NET 和首段 ID，其余直段追加为同组 LINE。根据回读的组内记录检查恰有三个末端、一个三路接点，其他接点均为两段相接。禁止斜线、重叠、未拆 T 和中部交叉。检查 `reroute.tee.at`、`fileLines`、`third` 与 `line_avoidance.paths`。接点由共端点表达。
- `reroute` 描述依据修订单重建的预期副本。只有 `exact=true` 时，这些字段才能用于描述受检文件。若 `exact=false`，看 `unexpected` 和原始记录。组内仍连通也可能漏接真实引脚。最后复查全页 WIRE 的跨组接触与交叉。
- 只写导线几何，不创建元件或测试点。引脚 ID 和位置由修订单提供，必须回到编辑器核对真实的三脚几何、网表与 ERC。涉及新器件时，按设计意图更新独立预期，再核对 PCB 同步与探针可达性。不能用图页格式校验代替这些检查。

## 只加宽一条外层直线

适用于明确指定的一条未锁定 PCB LINE。先从稳定的已合并快照读 DOCHEAD.uuid、LINE 外壳 id、网名、层和宽度，逐项对照用户要求。电源网常有多段，不能按同名网整批修改。需要分支、过孔、弧线、差分或内层时转到 [客户端操作](cli.md)，评估相邻间距、阻抗、载流和回流。

用 UTF-8 新建改版单，例如 `change.json`。数值使用 mil，顶层 1、底层 2。下例仅展示格式。

```json
{"document":"bbbcdef012345678","id":"b000000000000002","net":"VCC_3V3","layer":1,"from_mil":10,"to_mil":16}
```

```sh
python scripts/native.py audit base.epcb2 change.json proposed.epcb2
python scripts/native.py widen base.epcb2 change.json preview.epcb2
python scripts/native.py audit base.epcb2 change.json preview.epcb2
```

1. 有候选先用 audit。基线和候选都需通过官方校验。脚本按改版单重建唯一允许的字节差异，连锁定位、元数据、顺序或空白变化也会拒绝。遇到编辑器重排需人工核对，不能据此认定一定有电气错误。摘要最多展示 10 个差异对象。
2. 未得到允许生成副本时停在审查。获准后从原基线 widen，校验临时结果、排他新建输出并回读。任何目标不明、锁定、身份不符、重复 ID、删除日志或格式不支持都应保留原件，改用原生 API 复查。
3. 重新 audit。若 exact=true，只说明该源码与预定副本一致。未推进编辑器时钟，不能直接覆盖双向同步中的文件。实作时在可恢复工程中通过官方 API 应用同一改动。先查接口签名，再确认保存、重开及实际改动。
4. 核两边新增占用各为线宽差的一半。按真实层和相邻净距复查，重铺受影响铜区，核原生 DRC、飞线、接入铜颈、回路和压降。按 [电源专题](power.md) 写清工况。未测项目保留待核。

## 加宽前预检相邻直线

项目给出适用的最小净距时，给 widen 和 audit 都加 `--min-clearance-mil 数值`，单位 mil，不设默认阈值。若不同网络对的规则不同，先确认适用范围，单一阈值无法复现整套规则。未传参数时不做几何判断。改动与改版单不一致时先报告差异。

- 对同一文档同层异网 LINE，按两端为圆头的有限线段求中心线最短距离，扣除两条线的半宽之和。负值表示重叠。比较用未舍入的距离平方，显示净距最多六位小数。恰好等于阈值不算越界，仍需考虑制造裕量。
- 读 `clearance.compared`、`violations`、`newly_below`、`closest` 判断覆盖、总违规数、新增数和最近邻。低于阈值或未找到可比直线均返回 1，widen 不产生副本。原生 PCB 按文件中同一坐标系计算，无需原理图的 Y 轴标记。遇到相互冲突的显式方向标记时暂停写入并核实。报告中 `exact` 只描述字节差异。
- 本参数只检查指定线段与邻线，不包括同网铜、焊盘、过孔、铜区、弧线、封装内部和板边。加宽受限时报告冲突对象与剩余空间，重新核对电流、压降和机械约束，再请用户决定改线宽还是换路径。最终按完整工程的实际规则做 DRC。

## 加宽前预检过孔外环

从项目规则里分别取线到线、线到过孔的最小铜间距。后者用 `--min-via-clearance-mil 数值`，可独立传给 widen 和 audit，或与邻线参数一起使用。两项均以 mil 为单位，不自动互相继承。只针对当前外层、同一 PCB 内异网 VIA 的圆形铜外缘。遇到按网络或区域不同的限值时，单个参数不足以复现项目规则。

- 用孔心到目标有限线段的最短距离，扣除 `viaDiameter / 2` 和走线半宽。靠近线段端点时按圆头计算。孔径 `holeDiameter` 用于核对尺寸有效性。钻孔到铜、环宽、阻焊、同网孔、封装焊盘、异形铜需另查。
- NORMAL 按通孔处理。BLIND 仅在当前文档的 BLIND 规则中，按 `ruleName` 唯一匹配 `blinds.content[].name`，读取 `staLayerId` 与 `endLayerId`。仅支持外层走线，目标层 1 或 2 须为层对端点。内层 ID 15–46 不能按数值大小与外层排序。另核真实叠层、分区和规则是否适用。
- 读 `via_clearance` 的 `compared`、`closest`、`off_layer` 和 `unresolved_count`。层对缺失、重名、无法判断的缝合孔等列入待核，最多显示 10 条。明确违规优先报告，仍要查待核数。无可比对象、层对不明或低于阈值都返回 1，几何输入错误返回 2。任一启用项未通过，widen 不生成副本。未传过孔参数时没有此项证据。

## 加宽前预检独立贴片焊盘

给 `widen` 或 `audit` 加 `--min-smd-clearance-mil 数值`。从工程的线到 SMD 焊盘规则单独取正数，不能沿用线间距或钻孔规则。可同时指定前两种净距。示例中的 8 mil 仅为演示。

```sh
python scripts/native.py widen board.epcb2 change.json preview.epcb2 --min-smd-clearance-mil 8
python scripts/native.py audit board.epcb2 change.json preview.epcb2 --min-smd-clearance-mil 8
```

- 只看本 PCB 文档直接列出的同层异网 PAD。空网名按潜在障碍处理。只检查圆、矩形、圆角矩形和长圆，非圆形旋转角度须为 90° 的整数倍。按有限线段到焊盘实际外形的距离扣除走线半宽，线端为圆头。精确比较阈值，等于下限算满足。间距显示到小数点后六位，接触或重叠显示 0 并标 `contact=true`。
- 看 `smd_clearance` 的 `compared`、`closest`、`violations`、`newly_below`。异形、非圆椭圆、特殊层定义、孔、偏移及不支持的角度列入 `unresolved_count`，最多列 10 个例子。违规、待核或无可比对象均退出 1，阻止写入。对侧与多层盘分别计入 `off_layer` 和 `multilayer_excluded`，不参与判断。
- `components_not_expanded` 统计未展开的 COMPONENT 记录数。封装内的焊盘、通孔盘、铺铜和阻焊不在此检查范围内。转板前按原理图位号、引脚和独立预期核对网名，转板后从编辑器回读实际焊盘的板面、旋转、网络及位置，核对实铜并跑整板 DRC。

## 核对供电与回流压降

先从原理图、电源公差和负载规格确认工况。把最低供电电压减去负载所需最低电压，预留连接器、保护器件等损耗以及设计余量，余下可分给走线的压降才是 `max_drop_mv`。记录各项依据。不得按网名猜电流、按环境温度猜铜温或为了通过而放宽预算。

以下 `budget.json` 仅示范字段。按实际 PCB 文档、供电起止点和回流起止点填写。`amps` 是正的串联直流电流，`temp_c` 为铜温（估算范围 −55 到 200 °C），`finished_um` 为各路径成品铜厚。端点使用原生 LINE 的 mil 坐标，不翻转 Y。

```json
{
  "document": "bbbcdef012345678",
  "amps": 1,
  "temp_c": 60,
  "max_drop_mv": 50,
  "supply": {"net":"VCC_3V3", "layer":1, "finished_um":35, "start":[100,200], "end":[700,200]},
  "return": {"net":"GND", "layer":1, "finished_um":35, "start":[700,300], "end":[100,300]}
}
```

```sh
python scripts/native.py widen board.epcb2 change.json candidate.epcb2 --dc-budget budget.json
python scripts/native.py audit board.epcb2 change.json candidate.epcb2 --dc-budget budget.json
```

- 两个不同网络各限一个外层（1 或 2），每网最多 400 段。必须能从给定末端经精确共端点走遍同网全部 LINE 到另一末端。目标必须在其中。遇到分支、断开、环路、转向超过 90°、非相邻段铜边相触、同网换层或同网名的 VIA、ARC、PAD、POUR 等记录，退出 2，转人工复查。脚本不展开封装、隐藏铜或跨文档连接，须先独立确认实际电流与串联假设。
- 逐段调用 [铜线估算](power.md)，按中心线长度、矩形截面积和均匀铜温计算。`dc_budget.legs` 分开列出去程和回程，`target` 给出改动段，`margin_mv` 为预算减去候选估值。按未舍入的合计判断，等于预算允许通过。`smallest_area` 与 `largest_drop` 分别列出候选最小截面与最大单段压降的行号、网名和锁定状态，并列各显示前 8 条。
- 超预算时退出 1，widen 不写副本，audit 保持已有文件。可叠加前述净距选项，所有启用的检查都须通过。若锁定段损耗高，报告对象和剩余差额，保持锁定。未计拐角电流拥挤、并联分流、焊盘、过孔、连接损耗与温升。通过仅说明所列铜段的估值符合预算，仍须核对整板 DRC、负载端实测和热裕量。

## 只读比较备选线宽

原目标与压降或间距冲突时，按成品铜厚、该网络的工艺规则和项目偏好列出备选。下面的数字仅作示范，修订单从 10 加宽至 16 mil，预算沿用上节结构。

```sh
python scripts/native.py width-options board.epcb2 change.json --dc-budget budget.json --alternatives-mil 11 12 13 14 15 --min-clearance-mil 6 --min-via-clearance-mil 7
```

- 必须给出供电回路预算和至少一类净距下限。直线、过孔外环与独立贴片焊盘的参数、支持范围和排除项同前文。按实际相邻对象启用相应类别。未启用的类别没有经过检查，不能据此判断整板可制造。
- 输入 1 至 15 个互不相同的正数，单位 mil，严格介于 `from_mil` 与 `to_mil` 之间。原目标自动加入。只试算列出的档位，不推断连续可用范围。官方 CLI 校验基线，比较过程不创建候选文件。
- `comparison.options` 按宽度升序列出回路压降、预算余量、各类最近对象和未通过项。按计算值判断，显示舍入后看似达标时以 `failed` 和 `below` 为准。`passing_mil` 是本次符合已启用条件的档位。不要自动选最大档，须区分刚好达界和留有余量。
- 原目标符合时 `target_passes` 退出 0。仅其他档符合时 `alternatives_only`、全部不符时 `none_pass` 均退出 1。路径不适用、任一启用类别无可比对象或有未解析对象则退出 2，停止给出选档结论。原修订单不变。实际采用备选时另用已确认的新修订单，带相同预算和净距条件运行 widen 和 audit，按真实工程复核 DRC。

## 展示拟改动

有原生快照和修订单时，可用 Python 标准库离线绘制对照图。输出必须是新的 SVG 路径。图只写入尺寸、行号、层别等固定展示项，不附原始网名或图元 ID。对外分享前仍须核对尺寸和坐标是否可以公开。

```sh
python scripts/preview.py wire gap.esch2 repair.json wire-view.svg
python scripts/preview.py route page.esch2 reroute.json route-view.svg --json
python scripts/preview.py tee page.esch2 tee-order.json tee-view.svg --json
python scripts/preview.py line board.epcb2 change.json trace-view.svg --minimum-mil 6
python scripts/preview.py via board.epcb2 change.json via-view.svg --minimum-mil 7
python scripts/preview.py smd board.epcb2 change.json pad-view.svg --minimum-mil 8 --json
```

- wire 按修订单裁出两段导线，左右比例一致。导线笔画供识别，间隔按原理图单位换算为 mil。只显示指定两段，不能据图判断周围其他器件与标签。
- route 在内存中运行[同页邻线避障](#寻路时避开图页邻线)，与 `reroute-wire --avoid-lines` 采用同一套规划条件。左图为原始单段，右图为候选折线。黄色是裁剪到窗口的已有邻线，阴影只表示指定矩形的外扩留距。图中不展开器件或标注。窗外对象仍可能影响留距，`visible_neighbors` 仅计可见邻线。栅格投影小于 6 像素、可见邻线与障碍合计超过 500 个或无可用路径时停止。先核窗口和障碍，不为出图改变电气要求。
- tee [比较原线、参考接点和避障方案](#离线比较-t-接方案)，只接收三脚修订单。
- chamfer [比较多档 PCB 倒角退距和缩短量](layout.md#离线比较倒角退距)。需要 `--alternatives-mil`，各类下限来自修订单。
- smd 预览同层异网独立贴片焊盘中距离目标走线最近的一对，范围与[独立贴片焊盘预检](#加宽前预检独立贴片焊盘)相同。用真实朝向和同一比例绘制局部，长线在图框处截断。标线指示最短铜边距离，红圈表示接触或重叠，此时净距显示 0。若有多个最近位置，仅示一处。遇到同层未解析焊盘、没有可比较对象、图面精度不足或零长目标时停止。
- `--minimum-mil` 取线到该类焊盘的项目规则，示例值不可直接套用。查看 `pad_line` 行号、`before_mil`、`after_mil`、`below` 和 `contact`，后两项针对拟加宽状态。`off_layer` 提示异层排除数量，`components_not_expanded` 仅计未展开的器件。还需按原理图脚号复核封装内焊盘，并在完整 PCB 上验证实际铜、阻焊和 DRC。
- 各模式可加 `--json` 取得绘图状态。route 另列原始长度、拟改长度、折点数、源文件行号和留距。长度及留距以 0.01 英寸为单位。`preview_only` 仅表示生成了 SVG。已有同名文件时不覆盖。
- line 和 via 分别取当前外层最近的异网直线或过孔，沿中心线最短距离展示宽度和净距。为便于比较，示意图把走线画成水平，长度和方向不代表原板。示例下限要替换为项目相应对象的规则。达标仅限图中这一对。层对未解析、无可比对象或显示精度不足时不能据图下结论。
- 退出 0 仅表示已出图。脚本不调用 CLI，不改工程。交付时标注拟改动和原始文件版本，按上文对应命令复验。需要评审真实图面时再取得同版的编辑器整页图与局部放大图，核对位号、坐标、层别和高亮对象。

## 交付

交付给用户的结论先写接受、拒绝或需补证，再给文件、行号、对象、基线和候选值、原因、最小修改、复验结果与尚未验证项。图页校验、候选字节检查、原生 DRC、实板测试分别报告。
