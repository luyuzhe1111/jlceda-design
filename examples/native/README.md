# 只改电源线，为什么地线也变了？

这是一个可直接运行的嘉立创专业版源码练习。七份图页和九份 PCB 文件按原生记录格式独立构造。焊盘样例有 12 行，过孔样例与线宽比较样例各有 10 行，两份接触图页和邻线图页各有 9 行，两份供电回路样例各有 8 行，直线图页有 6 行，其余原生文件各有 7 行。它们是最小测试输入，没有配套工程索引、完整器件、板框或跨文档依赖，不可下单。脚本通过官方 CLI 严格校验每个源文件。建议桌面专业版 4.1.128，Python 3.9+，从仓库根目录执行。

## 离线生成改版对照图

只需 Python 3.9+，从仓库根目录运行。每条命令读取一个原生快照和修订单，写入一个新的 SVG 文件。用浏览器或图片查看器打开。要重复生成，换一个新文件名。

```sh
python jlceda-design/scripts/preview.py wire examples/native/gap.esch2 examples/native/repair.json local-preview-wire.svg
python jlceda-design/scripts/preview.py line examples/native/tight.epcb2 examples/native/change.json local-preview-line.svg --minimum-mil 6
python jlceda-design/scripts/preview.py via examples/native/vias.epcb2 examples/native/change.json local-preview-via.svg --minimum-mil 7
```

下文第 1、5、6 节展示这三张图。第 8 节和第 13 节另有贴片焊盘与原理图绕线的生成命令。成功绘图返回 0，输入有误或输出已存在返回 2。图中显示“净距不足”也能成功绘图。是否可以生成工程副本，须另看对应的 native.py 检查。图形仅来自输入几何和拟议修改，不代表编辑器当前画布、已保存结果或原生 DRC。

## 1　先看导线组

```sh
python jlceda-design/scripts/native.py validate examples/native/orphan.esch2
python jlceda-design/scripts/native.py validate examples/native/base.esch2
```

先预期退出 1，第 5 行 `lineGroup` 指向不存在的对象，错误码为 `LINE_GROUP_DANGLING`。打开 [故障图页](orphan.esch2) 和 [基准图页](base.esch2) 比较第 4、5 行。基准版中，三段折线都指向第 4 行的 WIRE。第二条应退出 0。实图先核线组及端点，避免把相邻的两条网误并。

### 导线组存在，端点仍可能错开

[断点图页](gap.esch2) 仅把第 5 行终点的 X 从 140 改到 139，三个 LINE 仍指向同一 WIRE。可从仓库根目录复核。

```sh
python jlceda-design/scripts/native.py wire-groups examples/native/gap.esch2
python jlceda-design/scripts/native.py wire-groups examples/native/base.esch2
```

第一条先经官方格式校验，`baseline.ok=true`。随后检查发现同组线段按显式端点分成两块，返回 `DISCONNECTED_ENDPOINTS`，退出 1。第二条的三段共享端点，退出 0。

| 源文件位置 | 断点图页 | 基准图页 |
|---|---|---|
| 第 5 行终点 | (139, 100) | (140, 100) |
| 第 6 行起点 | (140, 100) | (140, 100) |
| 组内几何结果 | 2 块，间隔 1 个坐标单位 | 1 块 |

原理图 LINE 的 1 个单位为 0.01 英寸，即 10 mil。按设计意图确认该接点，再修正相关端点。上面两条命令只读，第二条使用随包基准图页。仅凭同组几何分离无法判断电路一定开路。还需核实引脚、网标、跨页连通和编辑器实际网表。见[导线组检查说明](../../jlceda-design/references/revision.md)。

### 从断点图页生成修复副本

![导线原终点与对接点相差 10 mil，拟修复位置从 X 139 延长到 140](../../docs/images/preview-wire.svg)

确认第 5、6 行应在 (140, 100) 相接后，可用[修订单](repair.json)重现这次修改。修订单给出两条线段的 ID 和端点坐标，行号仅供阅读。在仓库根目录运行，输出文件名必须尚未被占用。

```sh
python jlceda-design/scripts/native.py repair-wire examples/native/gap.esch2 examples/native/repair.json local-preview-wire.esch2
python jlceda-design/scripts/native.py audit-wire examples/native/gap.esch2 examples/native/repair.json local-preview-wire.esch2
```

1. `repair-wire` 读取断点图页与修订单，在临时副本中只替换第 5 行的 endX。校验后创建新文件并回读。重复使用已有输出名会退出 2 并保留旧文件。
2. `audit-wire` 从原始断点图页和同一修订单独立重建允许的字节差异，核对交回的文件。两次应返回 0，`repair.before.issues_count=1`，`candidate_groups.status=connected`，`exact=true`。可直接与 [base.esch2](base.esch2) 比较。
3. 用未修复文件作反例，把第二条命令的最后一个参数换成 `examples/native/gap.esch2`。候选仍有断点，应退出 1，`exact=false`。即使 `repair.planned.status` 为 connected，也要以候选的 `candidate_groups` 和实际差异为准。

只改同组的一处显式端点。脚本不会核对元件内部、网标、跨页端口，也不更新客户端同步时钟。真实工程请在可恢复副本中经官方接口实施，再比较逐脚网表与转板结果。

## 2　判断候选改动能否接受

用户只批准在 [这张改版单](change.json) 指定的文档中，将顶层 VCC_3V3 的直线从 10 mil 加宽至 16 mil。其余对象和字段保持原样。

```sh
python jlceda-design/scripts/native.py audit examples/native/base.epcb2 examples/native/change.json examples/native/drift.epcb2
```

[候选文件](drift.epcb2) 的格式检查为真，命令仍应退出 1。只多改了一处。第 7 行的 GND 已锁定，预期 18 mil，实际 12 mil。不能靠解锁或放宽检查接受这份候选。

## 3　从基线重做并独立回读

在干净的工作目录中执行，输出文件须为新路径。重复演示时给后两条命令换同一个新文件名。

```sh
python jlceda-design/scripts/native.py widen examples/native/base.epcb2 examples/native/change.json local-preview.epcb2
python jlceda-design/scripts/native.py audit examples/native/base.epcb2 examples/native/change.json local-preview.epcb2
```

两条均应退出 0，`exact=true`。也可把最后一个参数替换为随包的 [预期文件](expected.epcb2) 单独审查。用文本比较工具核对 [基线](base.epcb2)，应仅有第 5 行的 width 数字发生变化。脚本不会更新编辑器逻辑时钟，不把候选写进打开的工程。

## 4　改动带来多少收益

样例直线长度为 400 mil，即 10.16 mm。假定 1 A、均匀铜温 60 ℃、成品铜厚 35 µm。

```sh
python jlceda-design/scripts/calc.py copper --amps 1 --temp-c 60 --section 10.16,0.254,35
python jlceda-design/scripts/calc.py copper --amps 1 --temp-c 60 --section 10.16,0.4064,35
```

这段铜的估算压降从 22.80 mV 降到 14.25 mV，下降 37.5%。回线、焊盘、过孔及热分布未计入。线宽增加后两边各多占 3 mil，必须另查净距。格式检查的 `REF_UNVERIFIABLE` 提示来自未附的上层工程引用，图页 1 条、PCB 2 条。本例不证明完整工程的电气或制造状态。

## 5　压降改善，净距还够吗？

![走线加宽后，线到线净距从 8 mil 变成 5 mil，低于示例下限 6 mil](../../docs/images/preview-line.svg)

[紧邻走线](tight.epcb2) 将锁定的 GND 放在距目标线中心 22 mil 处。这是独立基线，电源线和改版单保持原样。假设项目规定这对网络的最小净距为 **6 mil**。以下命令分别演示拦截写入与只读复核。使用干净目录，确保 local-preview-tight.epcb2 不存在。

```sh
python jlceda-design/scripts/native.py widen examples/native/tight.epcb2 examples/native/change.json local-preview-tight.epcb2 --min-clearance-mil 6
python jlceda-design/scripts/native.py audit examples/native/base.epcb2 examples/native/change.json examples/native/expected.epcb2 --min-clearance-mil 6
```

| 基线 | 线心距 | 原净距 | 加宽后 | 命令结果 |
|---|---|---|---|---|
| tight.epcb2 | 22 mil | 22 − (10 + 18) / 2 = 8 mil | 22 − (16 + 18) / 2 = 5 mil | 退出 1，below_minimum，未写文件 |
| base.epcb2 | 100 mil | 86 mil | 83 mil | 退出 0，within_limit |

第一例中 `exact=true` 仅说明拟改动与改版单一致。查 `clearance.closest` 可定位第 7 行 GND，`newly_below=1` 表明此次新增一处不足。保持中心线不变时，几何上限是 2 × (22 − 6) − 18 = 14 mil。若想试 14 mil，应重新评估压降、制造裕量并取得改版授权。不可自行改目标或放宽规则。

上述参数只预检同一 PCB、同一层的异网 LINE。还需在完整工程复核焊盘、过孔、弧线、铺铜与实际网络规则。详见[检查范围](../../jlceda-design/references/revision.md)。

## 6　邻线很远，为什么 GND 过孔仍挡住了加宽？

![电源线拟从 10 mil 加宽到 16 mil，到过孔外环的净距从 9 mil 降至 6 mil，低于本例要求的 7 mil](../../docs/images/preview-via.svg)

[过孔样例](vias.epcb2) 在原始基线上添加一个 GND 通孔、一条盲埋孔规则和一个埋孔。示例项目规定异网线到线至少 6 mil，线到过孔铜外缘至少 7 mil。两条规则分别传给工具，避免错误套用同一数值。用一个尚不存在的文件名执行。

```sh
python jlceda-design/scripts/native.py widen examples/native/vias.epcb2 examples/native/change.json local-preview-via.epcb2 --min-clearance-mil 6 --min-via-clearance-mil 7
```

| 位置 | 核对方法 | 加宽前 → 加宽后 |
|---|---|---|
| 第 7 行 GND 直线 | 线心距 100 mil，邻线宽 18 mil | 86 → 83 mil，满足 6 mil |
| 第 8 行 GND 通孔 | 孔心距线段 24 mil，外径 20 mil，钻孔直径 10 mil | 24 − 10 − 5 = 9 mil → 24 − 10 − 8 = 6 mil，低于 7 mil |
| 第 10 行埋孔 | 第 9 行 L2_L3 对应层 ID 15 与 16，两端均在内层 | 不进入顶层比较，off_layer 为 1 |

预期退出 1，未创建副本。即使 `exact=true`、`clearance.status=within_limit`，仍有 `via_clearance.status=below_minimum`。其中 `closest.fileLine=8`，`newly_below=1`。若误用钻孔半径，会高估净距 5 mil。应复查布局及电源预算，再决定是否改变路径。

可独立复验临界值。下面假设另一份教学规格允许线到过孔外环最小 6 mil，刚好等于计算值。不要据此放宽实际项目规则。第一条应另存新文件，第二条按原先 7 mil 要求只读审查该文件，仍应拒绝。

```sh
python jlceda-design/scripts/native.py widen examples/native/vias.epcb2 examples/native/change.json local-preview-boundary.epcb2 --min-clearance-mil 6 --min-via-clearance-mil 6
python jlceda-design/scripts/native.py audit examples/native/vias.epcb2 examples/native/change.json local-preview-boundary.epcb2 --min-clearance-mil 6 --min-via-clearance-mil 7
```

样例只描述局部几何和声明的层对，没有完整叠层、连接关系或板厂工艺验证。盲埋孔规则匹配和未覆盖项见[改版与复验](../../jlceda-design/references/revision.md)。

## 7 原生图页绕线与错网复查

[直线图页](straight.esch2) 的第 4 行是 WIRE，第 5 行是从 (50,40) 到 (70,40) 的 LINE，第 6 行用隐藏的 NET 属性把 LED_A 绑定到该组。[修订单](reroute.json) 指定原图页、组和线段编号，`route` 沿用 [LED 两脚规划条件](../led/route.json)。样例只有导线与属性，引脚和保留区来自修订单。

```sh
python -B jlceda-design/scripts/native.py reroute-wire examples/native/straight.esch2 examples/native/reroute.json local-preview-route.esch2
python -B jlceda-design/scripts/native.py audit-route examples/native/straight.esch2 examples/native/reroute.json local-preview-route.esch2
```

重复操作请换用同一个新输出名。原图保持 6 行。候选第 5 行缩短至 (54,40)，第 7–10 行补出其余四段，属性和原导线组不变。几何示意见[避障对照图](../../docs/images/route-led.svg)。官方校验有一条 `REF_UNVERIFIABLE`，因为独立图页没有上级原理图文档可供核对。

**试一次只改网名的错误。** 把副本另存为 `local-preview-route-wrong.esch2`，仅将第 6 行的 LED_A 改为 GND，保持 UTF-8 和 LF。再执行下面这条命令，或直接运行 `python -B verify.py --extended` 让验收器用临时文件重现。

```sh
python -B jlceda-design/scripts/native.py audit-route examples/native/straight.esch2 examples/native/reroute.json local-preview-route-wrong.esch2
```

格式和组内端点检查都能通过。修订单复核返回 1，`unexpected` 定位到第 6 行的 `value`，显示 `expected_net=LED_A` 和 `actual_net=GND`。实际项目还需回读引脚和图板网表，详见[适用条件](../../jlceda-design/references/revision.md#在图页副本中重排直线)。

## 8 线端和焊盘拐角

[焊盘样例](pads.epcb2) 在第 11 行增加一个顶层 GND 方形测试焊盘，第 12 行有一个底层圆盘。比较第 5 行的顶层电源线时，排除底层盘。这里用三种教学下限分别约束线到线、线到过孔、线到独立贴片焊盘。

先在仓库根目录运行离线预览。单独下载安装包的读者可用[随包命令](../../docs/getting-started.md#解压后先试跑)。预览不需要打开客户端。

```sh
python -B jlceda-design/scripts/preview.py smd examples/native/pads.epcb2 examples/native/change.json local-preview-smd.svg --minimum-mil 8 --json
```

![走线圆头到方形焊盘拐角的净距从 10 mil 变为 7 mil](../../docs/images/preview-smd.svg)

蓝色是走线，黄色是独立贴片焊盘，标线两端落在最近的铜边上。该例的 `below=true` 表示加宽后不满足下限，`contact=false` 表示还没有碰到。也可对照[尺寸分解图](../../docs/images/pad-corner.svg)。生成图像成功不代表改版通过。

使用官方 CLI 校验时，带上三项各自的净距要求。

```sh
python -B jlceda-design/scripts/native.py widen examples/native/pads.epcb2 examples/native/change.json local-preview-pad-tight.epcb2 --min-clearance-mil 6 --min-via-clearance-mil 6 --min-smd-clearance-mil 8
```

预期退出 1，拒绝写文件。邻线 83 mil、过孔外环 6 mil 均满足各自 6 mil 的要求。线端中心 (500,200)，方盘中心 (522,219)，边长 20 mil。最近角点 (512,209) 到线端中心的距离为 √(12² + 9²) = 15 mil。线宽 10 → 16 mil，圆头半径 5 → 8 mil，所以净距 10 → 7 mil。`smd_clearance.closest.fileLine` 应为 11，`newly_below` 和 `off_layer` 各为 1。

用另一份假设规格测试恰好等于下限的情形，再按 8 mil 复核同一副本。重复运行请一起换用新文件名。

```sh
python -B jlceda-design/scripts/native.py widen examples/native/pads.epcb2 examples/native/change.json local-preview-pad.epcb2 --min-clearance-mil 6 --min-via-clearance-mil 6 --min-smd-clearance-mil 7
python -B jlceda-design/scripts/native.py audit examples/native/pads.epcb2 examples/native/change.json local-preview-pad.epcb2 --min-clearance-mil 6 --min-via-clearance-mil 6 --min-smd-clearance-mil 8
```

前者退出 0，后者退出 1。文件修改范围精确，仍可能未满足净距要求。实板按项目规则检查，另核器件封装内的实际焊盘及通孔盘，详见[覆盖范围](../../jlceda-design/references/revision.md#加宽前预检独立贴片焊盘)。

## 9 把回流也算进压降

原理图给出负载工作条件后，先确认电源最低输出与负载最低输入的差额，再扣除连接器等损耗。这次假设分给去、回两段板上铜线的总预算为 50 mV，负载 1 A，铜温 60 °C，成品铜厚 35 µm。教学文件只保留直线。上述数值由[预算文件](budget.json)明确提供，不能从 VCC_3V3 这个网名推断。

```sh
python -B jlceda-design/scripts/native.py widen examples/native/series.epcb2 examples/native/change.json local-series.epcb2 --min-clearance-mil 6 --dc-budget examples/native/budget.json
python -B jlceda-design/scripts/native.py widen examples/native/series-wide.epcb2 examples/native/change.json local-series-wide.epcb2 --min-clearance-mil 6 --dc-budget examples/native/budget.json
```

两份基线均只申请加宽第 5 行。第 8 行在文件里反向记录，脚本从指定的起点按共端点接续。回流从负载走回电源。计算用铜电阻率 17.241 × [1 + 0.00393 × (60 − 20)] nΩ·m，每段压降为电流乘以该段电阻，按中心线长度与成品截面积估算。

| 加宽后的路径 | [5 mil 尾段](series.epcb2) | [10 mil 尾段](series-wide.epcb2) |
|---|---:|---:|
| 第 5 行，400 mil，10 加宽到 16 mil | 14.251 mV | 14.251 mV |
| 第 8 行，200 mil，锁定 | 22.801 mV | 11.401 mV |
| 第 7 行 GND，600 mil，18 mil，锁定 | 19.001 mV | 19.001 mV |
| 合计，按未舍入值计算 | 56.054 mV | 44.653 mV |
| 50 mV 预算余量 | −6.054 mV | +5.347 mV |

第一条命令退出 1，不生成副本。检查 `dc_budget.largest_drop` 可定位第 8 行。第二条退出 0，只写新副本。此时最小截面积仍在第 8 行，压降最大的却是更长的 GND。两种情况下目标段都节省约 8.55 mV，锁定线均保持原样。已有候选可按[复验清单](../../docs/commands.md)用 audit 核对。

遇到分流、铺铜或换层，需重新划分真实电流路径并补充证据。详见[计算范围](../../jlceda-design/references/revision.md#核对供电与回流压降)。此例没有测量负载电压、温升或整板 DRC。

## 10 端点接触与中部交叉

![第 5、8 行在同一位置相交。左侧竖线终止于横线，右侧两条线从中部交叉](../../docs/images/wire-contacts.svg)

[左图](touch.esch2)和[右图](cross.esch2)只有第 8 行的 `endY` 不同。两份文件都能通过官方格式校验，两个 WIRE 也各自连通。加上接触检查，看看是否需要在转板前回到原理图复核。

```sh
python -B jlceda-design/scripts/native.py wire-groups examples/native/touch.esch2 --contacts
python -B jlceda-design/scripts/native.py wire-groups examples/native/cross.esch2 --contacts
```

| 图页 | 第 8 行终点 | 结果 | 下一步 |
|---|---|---|---|
| touch.esch2 | (60, 40) | 退出 1，`UNSPLIT_T` | 确认 GND 为何终止于 LED_A 中部，查明两网设计意图，勿直接合并 |
| cross.esch2 | (60, 50) | 退出 0，`CROSSING` | 两段都从中部经过 (60, 40)，对照实际网表确认各自成员 |

两份图页是几何对照样例。右图不代表左图的修复方案。若项目需要同网分支，核实后才在接点拆段并回读共端点。若确认为异网，保留各自的连接目标，调整走向避免歧义。重建后再核对[逐脚网表和 PCB 焊盘](../led/README.md)。另见[检查边界](../../jlceda-design/references/revision.md#同页导线在哪里接触)。

## 11 线宽选择与余量

[这份教学板](widths.epcb2)在第 9 节对照板的基础上增加第 10 行 SENSE 通孔。修订单希望把第 5 行从 10 加宽到 16 mil。沿用 [50 mV 预算](budget.json)，另给出异网直线 6 mil、过孔外环 7 mil 的示例净距下限。现在比较五个备选档和原目标。

```sh
python -B jlceda-design/scripts/native.py width-options examples/native/widths.epcb2 examples/native/change.json --dc-budget examples/native/budget.json --alternatives-mil 11 12 13 14 15 --min-clearance-mil 6 --min-via-clearance-mil 7
```

![11 mil 压降超限，12、13、14 mil 符合示例要求，15、16 mil 过孔净距不足](../../docs/images/width-options.svg)

图中数字来自[扩展实测 A21.options](../../docs/extended.json)。返回 `alternatives_only`，退出 1，因为原定 16 mil 仍然不合格。最近的异网直线为第 7 行 GND，六档都满足线间距。过孔中心距目标中心线 24 mil，外径 20 mil，净距等于 24 − 10 − 线宽 / 2，单位 mil。

- 11 mil 的回路压降约 51.13 mV。12 mil 勉强满足压降预算，约剩 0.60 mV。
- 13 mil 的压降余量约 2.06 mV，过孔净距余量 0.5 mil。14 mil 的压降余量约 3.31 mV，但过孔净距刚好达到下限。评审时需核实板厂公差、成品铜厚和额外设计余量。
- 15、16 mil 都达不到过孔净距要求。若 16 mil 必须保留，需另评估改线或调整过孔的影响。不要擅自放宽规则。

为了验证边界，本例另备一份[14 mil 教学修订单](change-14.json)。下方命令单独使用该文件，不改原修订单。真实设计应在确定允许的改动后再生成副本。

```sh
python -B jlceda-design/scripts/native.py widen examples/native/widths.epcb2 examples/native/change-14.json local-width-14.epcb2 --dc-budget examples/native/budget.json --min-clearance-mil 6 --min-via-clearance-mil 7
```

第二步退出 0，回路压降约 46.69 mV，过孔净距 7 mil。复核对象仅为教学直线及通孔，未做整板 DRC 或热测试。详见[输入和适用范围](../../jlceda-design/references/revision.md#只读比较备选线宽)。

## 12 绕开图页上的已有导线

[图页](neighbor.esch2)的第 5 行是 LED_A，第 8 行是 GND。[修订单](reroute.json)给出了引脚位置、出线方向、两侧本体和中央保留区。没有把现有地线重复填入矩形障碍清单。

![上方路径与已有地线交叉，工具从下方绕过保留区](../../docs/images/route-neighbor.svg)

从仓库根目录按顺序运行，副本名称应未被占用。第一条故意展示一次被拦截的尝试。

```sh
python -B jlceda-design/scripts/native.py reroute-wire examples/native/neighbor.esch2 examples/native/reroute.json local-detour.esch2
python -B jlceda-design/scripts/native.py reroute-wire examples/native/neighbor.esch2 examples/native/reroute.json local-detour.esch2 --avoid-lines
python -B jlceda-design/scripts/native.py audit-route examples/native/neighbor.esch2 examples/native/reroute.json local-detour.esch2 --avoid-lines
python -B jlceda-design/scripts/native.py wire-groups local-detour.esch2 --contacts
```

1. 不加参数时，按矩形障碍得到长度为 32 的上方路线，随后发现它与 GND 在 (60, 46) 相交。命令报告第 8 行并退出 2，不生成文件。这里判断的是几何留距，无法据此断言短路。
2. 加上 `--avoid-lines`，寻路时就检查这条 GND。沿下方 y=32 绕行，长度 36，4 个折点。`reroute.line_avoidance.points` 列出全部坐标。单位为 0.01 英寸，Y 向上。
3. 用相同参数只读复验，`exact` 应为 true。副本只重写目标组首段的终点并追加 4 段。第 6 行的 NET 属性和第 7 至 9 行的 GND 组均保持原样。
4. 单独扫描两组共 6 段，`review_count` 与 `crossing_count` 都应为 0。该教学文件没有真实符号和 PCB，实际项目要核实引脚几何、网表及[转板映射](../led/README.md)。

若原线已有接触、通道封闭或超出支持范围，先核实分支和窗口，再决定是否修改约束。见[适用范围](../../jlceda-design/references/revision.md#寻路时避开图页邻线)。

## 13 改线前预览规划窗口

只需 Python 3.9+。从仓库根目录运行下方命令，可在生成图页副本前看到原线和自动避让邻线的规划结果。安装包用户可用[随包样例](../../docs/getting-started.md#解压后先试跑)运行同一功能。

```sh
python -B jlceda-design/scripts/preview.py route examples/native/neighbor.esch2 examples/native/reroute.json local-preview-route.svg --json
```

![原直线穿过保留区，拟改路线从下方绕开，左右端点保持原位](../../docs/images/preview-route.svg)

- 左侧蓝线是第 5 行原始直线，长度 20。右侧绿线从下方绕行，长度 36，共 4 个折点。第 12 节中的长度 32 指被拦截的上方方案。两图按同一比例、Y 向上显示，长度单位为 0.01 英寸。
- 黄色为窗口内已有的邻线。虚线框来自修订单的 `avoid`，阴影表示矩形向外扩展的留距。仅显示与规划窗口相交的部分，窗外邻线仍可能影响寻路。
- 命令打印 `preview_only`，只新建一张 SVG。原生副本需要按第 12 节执行带 `--avoid-lines` 的生成和复核命令。图中不展示工程名、网名或器件位号，分享前仍应检查几何布局是否可公开。

没有合规路径时不出图。不要为了得到预览而降低留距或删除障碍。详见[预览边界](../../jlceda-design/references/revision.md#展示拟改动)。

## 14 分层检查走线转角

两份独立构造的教学 PCB 均能通过专业版 CLI 格式校验。先检查[原始走线](bends.epcb2)，再检查[另一种走法](eased.epcb2)。两次都只读，不自动改线。

```sh
python -B jlceda-design/scripts/native.py bends examples/native/bends.epcb2
python -B jlceda-design/scripts/native.py bends examples/native/eased.epcb2
```

![顶层电源线和底层地线在同一坐标分别形成直角和锐角。对照路径每次转向 45 度](../../docs/images/trace-bends.svg)

第一条退出 1。两层都在 (300, 200) mil 转弯。顶层 VCC_3V3 的第 5、6 行形成直角，底层 GND 的第 8、9 行形成内角 45° 的锐角。图按样例坐标绘制。内角从共同顶点向两端量，和沿线行进时的转向角互补。

第二条退出 0。两条路径各有两处内角 135°，路径端点不变。两份示例还有一处顶层 GND 的三路分支，位于 (300, 500) mil，三条线都锁定，见 `branch_sample`。图中仅展示两条比较路径。

样例没有封装、完整电路或板框。转角检查不能说明实铜连通、回流、线长或整板 DRC 合格。[支持范围与字段](../../jlceda-design/references/layout.md#复查外层走线转角)

## 15 把三脚 T 接写入图页副本

[离线规划](../led/README.md#12-为-led-增加测试点)原本在 (56, 46) 接入主线。将相同三脚约束放进[修订单](tee-order.json)后，读取[带 GND 的教学图页](tee-neighbor.esch2)。第 8 行的地线正好挡住原先的支线。可先在仓库根目录离线预览，第二条换用无邻线的教学图页作为对照。

```sh
python -B jlceda-design/scripts/preview.py tee examples/native/tee-neighbor.esch2 examples/native/tee-order.json local-preview-tee.svg --json
python -B jlceda-design/scripts/preview.py tee examples/native/straight.esch2 examples/native/tee-order.json local-preview-clear.svg --json
```

![左侧原线、中间冲突支路与右侧避障接点](../../docs/images/preview-tee.svg)

比较 JSON 中的 `draft_junction`、`conflict_lines` 与 `junction`。红色外框圈出冲突邻线。换用第二张教学图页后，主线、支线长度与第一张相同，但接点仍在左侧 (56, 46)。只比较长度会漏掉这个变化。[读图与限制](../../jlceda-design/references/revision.md#离线比较-t-接方案)

以下命令从仓库根目录执行，需要专业版 CLI。第一条创建新副本，后两条只读。

```sh
python -B jlceda-design/scripts/native.py reroute-wire examples/native/tee-neighbor.esch2 examples/native/tee-order.json local-tee.esch2 --tee
python -B jlceda-design/scripts/native.py audit-route examples/native/tee-neighbor.esch2 examples/native/tee-order.json local-tee.esch2 --tee
python -B jlceda-design/scripts/native.py wire-groups local-tee.esch2 --contacts
```

![左图的虚线方案没有考虑已有地线，右图从新图页回读支线在右侧接入](../../docs/images/native-tee.svg)

1. 两份图页的实线来自 LINE 记录，虚线是未加入邻线的规划。引脚和框来自修订单。教学图页未放置任何元件，TP1.1 只是指定的接线端点。
2. 观察新副本。第 5 行保留原 LINE 编号，追加 8 段。第 11、12、17 行在 (64, 46) 共端点。第 8 行 GND 及其组、原来的隐藏 NET 均保持不变。两组共 10 个直段，接触待查数和中部交叉数都为 0。
3. 保留这个副本。运行 `python -B verify.py --extended` 时，A31.shift 会额外在临时目录把第 15 行 startY 从 60 移到 61。格式校验仍通过，组内仍然连通，但与修订单要求的 (60, 60) 不符。只读复核返回 1，指出第 15 行 startY 的偏差。查看[扩展日志](../../docs/extended.json)。

该示例验证几何和修改范围。实际网表、ERC 与转板需在同一版本工程中另核。[输入字段与限制](../../jlceda-design/references/revision.md#在图页副本上增加-t-接)

## 16 倒角后还能避开过孔吗

[局部教学 PCB](corner.epcb2) 的第 5、6 行是同一条顶层 10 mil 电源线，在 (300, 200) mil 形成直角。第 8 行是锁定的地线，第 9 行是锁定的 GND 过孔，中心为 (260, 240) mil，外径 20 mil。两份修订单的线间和线到过孔净距下限分别为 6、7 mil，仅用于演示。

```sh
python -B jlceda-design/scripts/native.py chamfer examples/native/corner.epcb2 examples/native/cut-50.json local-cut-50.epcb2
python -B jlceda-design/scripts/native.py chamfer examples/native/corner.epcb2 examples/native/cut-30.json local-cut-30.epcb2
python -B jlceda-design/scripts/native.py audit-chamfer examples/native/corner.epcb2 examples/native/cut-30.json local-cut-30.epcb2
python -B jlceda-design/scripts/native.py bends local-cut-30.epcb2
```

![两边各退 50 mil 时过孔外环到线边余 6.21 mil，改为各退 30 mil 后余 20.36 mil](../../docs/images/corner.svg)

1. [各退 50 mil](cut-50.json) 使过孔最近的铜边净距从 25 mil 减至约 6.21 mil，低于 7 mil。命令退出 1，报告第 9 行，不生成文件。
2. [各退 30 mil](cut-30.json) 保留两端 (100, 200) 与 (300, 400)，在 (270, 200) 和 (300, 230) 间补一条 45° 斜线。过孔净距约 20.36 mil。命令退出 0，新增第 10 行，原两段编号保留。锁定地线和过孔逐字节不变。
3. 最后两条命令核对副本与修订单是否一致，再独立检查两个内角均为 135°。以上命令需专业版 CLI，已有同名输出时请另取文件名。

手算时，过孔中心相对原角点沿两个方向各偏移 40 mil。两种方案的垂足都在斜线中点。设每边退距为 d，净距为 `(80 − d) / √2 − 10 − 5` mil，依次扣去过孔外半径和线宽的一半。中心线总长减少 `(2 − √2) × d` mil。此式仅适用于这组坐标和退距，脚本按有限线段计算。

此处没有板框、封装、焊盘及完整电路。只复验局部副本，不能据此投板。见[支持范围和限制](../../jlceda-design/references/layout.md#生成单个直角的倒角副本)。

## 17 焊盘旁的倒角退多少

[这块教学板](corner-pad.epcb2)上，VCC_3V3 的两段线宽均为 10 mil。第 10 行是顶层 GND 方焊盘，第 11 行是底层圆焊盘。示例分别要求走线、过孔、焊盘净距至少为 6、7、8 mil。从仓库根目录运行，使用未占用的输出文件名。先用标准库生成对照图，分别看焊盘和过孔限制的例子。

```sh
python -B jlceda-design/scripts/preview.py chamfer examples/native/corner-pad.epcb2 examples/native/cut-pad-30.json local-preview-chamfer.svg --alternatives-mil 15 20 25 29 --json
python -B jlceda-design/scripts/preview.py chamfer examples/native/corner.epcb2 examples/native/cut-50.json local-preview-via-cut.svg --alternatives-mil 20 30 40 --json
```

![逐档查看第 8、9、10 行的铜边净距和中心线缩短量](../../docs/images/preview-chamfer.svg)

第一张表中 29 mil 和 30 mil 的缩短量相差约 0.59 mil。多退 1 mil 使第 10 行焊盘净距从 8.435 降至 7.728 mil，越过 8 mil 下限。第二张表使用第 16 节的教学板，50 mil 时第 9 行过孔净距为 6.213 mil。两次均应生成 SVG，JSON 中的 `target_status` 均为 `target_blocked`。[判读与适用范围](../../jlceda-design/references/layout.md#离线比较倒角退距)

接下来用专业版 CLI 校验教学源文件并复验候选。

![30 mil 方案被拦截，20 mil 方案生成副本](../../docs/images/corner-pad.svg)

```sh
python -B jlceda-design/scripts/native.py chamfer-options examples/native/corner-pad.epcb2 examples/native/cut-pad-30.json --alternatives-mil 15 20 25 29
python -B jlceda-design/scripts/native.py chamfer examples/native/corner-pad.epcb2 examples/native/cut-pad-30.json local-pad-30.epcb2
python -B jlceda-design/scripts/native.py chamfer examples/native/corner-pad.epcb2 examples/native/cut-pad-20.json local-pad-20.epcb2
python -B jlceda-design/scripts/native.py audit-chamfer examples/native/corner-pad.epcb2 examples/native/cut-pad-20.json local-pad-20.epcb2
```

| 每边退距（mil） | 顶层方焊盘净距（mil） | 能否满足示例规则 |
| ---: | ---: | --- |
| 15 | 18.334524 | 能 |
| 20 | 14.798990 | 能 |
| 25 | 11.263456 | 能 |
| 29 | 8.435029 | 能 |
| 30 | 7.727922 | 不能 |

先看第一条的 `passing_mil`。这些是本次试算可用的选项，未做连续寻优。30 mil 仍是原目标，故第一、二条均返回 1，磁盘上不会生成这块板。若重视余量，可选择示例中的 20 mil，第三条生成副本。第四条逐字节复验，确认未顺带改动焊盘或锁定对象。

手算时，原走线到方焊盘的铜边净距为 19 mil。该焊盘离斜线最近的角在 (276, 224)，斜线满足 `x − y = 100 − d`。这五档的垂足均在斜线上，故最小净距为 `(48 − d) / √2 − 5` mil。底层圆焊盘不在目标层。实际工程仍须检查封装内焊盘、铜皮、回流及整板 DRC。[支持范围](../../jlceda-design/references/layout.md#在焊盘旁比较倒角退距)

## 18 转角正常时检查异网交叉

[故障样例](contacts.epcb2)中两条路径各有两个 135° 内角。只看转角会得到 `no_flagged_pairs`。加上 `--contacts`，再与[另一份独立样例](eased.epcb2)对照。需要专业版 CLI，两次都只读。

```powershell
python -B jlceda-design/scripts/native.py bends examples/native/contacts.epcb2 --contacts
python -B jlceda-design/scripts/native.py bends examples/native/eased.epcb2 --contacts
```

![顶层电源与地相交、地线分支和同网重叠的位置](../../docs/images/trace-contacts.svg)

第一条退出 1。先读 `bends.contacts.samples.different_net`。第 5 行 VCC_3V3 和第 14 行 GND 在顶层 (180, 200) mil 相交。回编辑器分别高亮两网，核实原理图意图、层别及短路风险，优先处理这一项。

再看 `same_net`。第 13 行落在第 12 行中间，核对分支意图。第 15 行与第 12 行重叠 80 mil，先查对象来源和锁定状态。不要自动移动或删除锁定走线。

第二条退出 0。顶层 GND 分支有三段显式共端点，已在 `branches` 统计。底层地线与顶层电源线的投影重合不会被报为同层接触。两份样例只演示识别能力，未对故障样例自动修线。详见[范围和退出码](../../jlceda-design/references/layout.md#检查外层直线接触)。

## 19 中心线分离时检查铜边净距

[教学板](spacing.epcb2)的第 5 行是 10 mil 电源线，旁边有四段 18 mil 地线。它们都与电源线平行。净距等于中心距减去两条线的半宽之和，即减去 14 mil。以 6 mil 为本次示例下限，中心距需达到 20 mil。

![四段线的铜边分别相叠、相切、相距 5 mil 及相距 6 mil](../../docs/images/trace-spacing.svg)

```powershell
python -B jlceda-design/scripts/native.py spacing examples/native/spacing.epcb2 --min-clearance-mil 6
python -B jlceda-design/scripts/native.py spacing examples/native/spacing-ok.epcb2 --min-clearance-mil 6
```

| 地线行号 | 中心距 / mil | 铜边间隙 / mil | 处理 |
|---|---:|---:|---|
| 7 | 13 | −1 | 铜边相叠，优先检查电源到地短路 |
| 8 | 14 | 0 | 铜边相切，复核实际铜图 |
| 9 | 19 | 5 | 间隙不足，还差 1 mil |
| 10 | 20 | 6 | 恰好达到示例下限 |

第一条退出 1，`spacing.below` 为 3。第二条读取[独立对照板](spacing-ok.epcb2)，四段地线的中心距均为 20 mil，退出 0。`counts.at_minimum` 为 4。两次均不写板。回到真实项目应逐对核实适用的间距规则和原理图网络，详见[支持范围](../../jlceda-design/references/layout.md#检查外层直线铜边净距)。
