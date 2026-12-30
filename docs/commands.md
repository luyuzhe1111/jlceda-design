# 逐项复验命令

从[仓库根目录](../README.md)运行。准备 Python 3.9+，复验原生文件时还需要嘉立创专业版 CLI。验收汇总与日志见[目标验收表](acceptance.md)。带副本或报告路径的命令只创建新文件，重复测试时更换名称。故障案例需要检查指定差异及退出码，单看退出码无法证明定位正确。

## 基础验收 A1–A7

| 案例 | 从仓库根目录运行 | 预期结果 |
|---|---|---|
| A1 原理图引用受损 | `python jlceda-design/scripts/native.py validate examples/native/orphan.esch2` | 退出 1，第 5 行 LINE_GROUP_DANGLING |
| A1 复验正常图页 | `python jlceda-design/scripts/native.py validate examples/native/base.esch2` | 退出 0，0 错误、0 警告，有 1 项跨文件信息 |
| A2 仅允许加宽电源 | `python jlceda-design/scripts/native.py audit examples/native/base.epcb2 examples/native/change.json examples/native/expected.epcb2` | 退出 0，exact=true |
| A3 地线意外变窄 | `python jlceda-design/scripts/native.py audit examples/native/base.epcb2 examples/native/change.json examples/native/drift.epcb2` | 退出 1，第 7 行 GND 从 18 变成 12 mil |
| A4 图板共同错接 | `python jlceda-design/scripts/check.py handoff examples/led/expected.csv examples/led/wrong.csv examples/led/pcb-wrong.csv` | 退出 1，D1.2 两处均误接 GND |
| A5 机械禁布 | `python jlceda-design/scripts/check.py bounds examples/placement/pcb.json` | 退出 1，只有 R1 与 H1_TOOL 冲突 |
| A6 装配核对 | `python jlceda-design/scripts/check.py assembly examples/led/bom.csv examples/led/cpl.csv --fitted examples/led/fitted.csv` | 退出 0，3 个应装位号，无差异 |
| A7 单段铜压降 | `python jlceda-design/scripts/calc.py copper --amps 1 --temp-c 60 --section 10.16,0.4064,35` | 退出 0，约 14.25 mV，改前约 22.80 mV |

## 扩展验收 A8–A61

**A8 导线组内断点**　下方第一条命令中，官方校验报告 0 错误，组内检查仍应退出 1。第 5、6 行的端点相差 0.01 英寸。第二条命令复验基准图页，应退出 0。[看坐标与判读方法](../examples/native/README.md)。

```sh
python jlceda-design/scripts/native.py wire-groups examples/native/gap.esch2
python jlceda-design/scripts/native.py wire-groups examples/native/base.esch2
```

**A9 邻线净距**　[同一改版单，换一块更拥挤的 PCB](../examples/native/README.md)。加宽后净距从 8 降到 5 mil。示例要求 6 mil，预期退出 1，定位第 7 行 GND，且不生成新文件。对照组使用 base.epcb2，改后净距 83 mil，允许生成副本。

```sh
python jlceda-design/scripts/native.py widen examples/native/tight.epcb2 examples/native/change.json local-preview-tight.epcb2 --min-clearance-mil 6
```

**A10 过孔外环**　[原生样例第 6 节](../examples/native/README.md) 分别指定线间距和线到过孔外环的净距。邻线合格，GND 通孔净距由 9 降至 6 mil，低于示例要求的 7 mil。预期退出 1，定位第 8 行，排除一个不接触顶层的埋孔。另一组教学规格设为 6 mil，验证等于下限的情况。

```sh
python jlceda-design/scripts/native.py widen examples/native/vias.epcb2 examples/native/change.json local-preview-via.epcb2 --min-clearance-mil 6 --min-via-clearance-mil 7
```

**A11 网名变了，连接也变了吗？**　[LED 改版对照](../examples/led/README.md) 可离线运行。下面两条命令均应退出 1。第一份 PCB 表有两个引脚随整网改名，同网引脚对不变。第二份只变了 D1.2，却少了 1 对原来的同网关系，多了 2 对与地脚的同网关系。

```sh
python jlceda-design/scripts/check.py topology examples/led/readback.enet examples/led/renamed.csv
python jlceda-design/scripts/check.py topology examples/led/readback.enet examples/led/pcb-wrong.csv
```

**A12 修复一个图页端点并复验**　[端点修订单](../examples/native/repair.json) 指定了图页、导线组、待修线段和对接线段。第一条命令只在新副本中把第 5 行 endX 由 139 改到 140，第二条只读复核。两条应退出 0，返回 `exact=true`。重复运行请换用同一个新输出名。原图页保留不变。

```sh
python jlceda-design/scripts/native.py repair-wire examples/native/gap.esch2 examples/native/repair.json local-preview-wire.esch2
python jlceda-design/scripts/native.py audit-wire examples/native/gap.esch2 examples/native/repair.json local-preview-wire.esch2
```

**A13 绕过原理图保留区**　在 [LED 局部窗口](../examples/led/README.md#7-绕过保留区连接两个引脚) 内连接 R1.2 与 D1.2。前两条应生成并核实 5 段正交线。第三条封死通道，预期退出 1，返回 `no_path` 且不生成文件。重复运行请换用新的输出名。

```sh
python -B jlceda-design/scripts/route.py examples/led/route.json local-route.json
python -B jlceda-design/scripts/check.py wires local-route.json
python -B jlceda-design/scripts/route.py examples/led/blocked.json local-route-blocked.json
```

**A14 在原生图页副本中绕开保留区**　把 A13 的规划条件用于 [LED_A 直线](../examples/native/straight.esch2)。先另存再复核，预期 `exact=true`，副本共 5 段。另见[第 7 节](../examples/native/README.md#7-原生图页绕线与错网复查)的反例。即使导线组保持连通，错改网名也会被拦截。

```sh
python -B jlceda-design/scripts/native.py reroute-wire examples/native/straight.esch2 examples/native/reroute.json local-preview-route.esch2
python -B jlceda-design/scripts/native.py audit-route examples/native/straight.esch2 examples/native/reroute.json local-preview-route.esch2
```

**A15 检查线端与独立贴片焊盘拐角**　[顶层对照图](images/pad-corner.svg)中，加宽后邻线和过孔分别满足各自要求，但线端到 GND 焊盘只剩 7 mil，低于本例 8 mil 下限。预期退出 1，不写副本。另见[临界值与只读复验](../examples/native/README.md#8-线端和焊盘拐角)。

```sh
python -B jlceda-design/scripts/native.py widen examples/native/pads.epcb2 examples/native/change.json local-preview-pad-tight.epcb2 --min-clearance-mil 6 --min-via-clearance-mil 6 --min-smd-clearance-mil 8
```

**A16 网名都对，为什么还少一个焊盘？**　[同号分盘示例](../examples/led/README.md#8-一个逻辑脚对应两个焊盘)中，J1 的 2 脚应有两个接地焊盘。第一份少一个，第二份有一个接错网，第三份符合预期。依次退出 1、1、0。三个快照均为模拟数据，可离线复现。

```sh
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/readback.enet examples/led/pads-missing.json --physical
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/readback.enet examples/led/pads-conflict.json --physical
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/readback.enet examples/led/pads.json --physical
```

**A17 离线核对报告**　[LED 教程第 9 节](../examples/led/README.md#9-生成可筛选的离线报告)把共同错接、缺盘、同号异网放在同一份输入中。退出 1，报告仍然生成。下方命令只在终端展示 1 处差异，页面保留全部 3 处。

```sh
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/wrong.csv examples/led/pads-mixed.json --physical --html local-review.html --limit 1
```

**A18 先核实图板关联**　这三次使用[教学快照](../examples/led/README.md#10-引脚全对也可能选错板)。先选错 PCB，再换一份没有关联字段的原理图，最后用配对的快照。严格模式下预期依次退出 2、2、0。

```sh
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/schematic.json examples/led/pads-other.json --physical --require-pair
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/readback.enet examples/led/pads.json --physical --require-pair
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/schematic.json examples/led/pads.json --physical --require-pair
```

**A19 把回流也算进压降**　[计算过程](../examples/native/README.md#9-把回流也算进压降)。先复现拦截，再单独生成一份只改宽度的教学候选，交给 audit 只读复核，最后用另一份基线对照。依次退出 1、0、1、0。验收器在临时目录直接构造第三步所需的候选，因此日志中只有三次带预算的命令。

```sh
python -B jlceda-design/scripts/native.py widen examples/native/series.epcb2 examples/native/change.json local-series.epcb2 --min-clearance-mil 6 --dc-budget examples/native/budget.json
python -B jlceda-design/scripts/native.py widen examples/native/series.epcb2 examples/native/change.json local-audit.epcb2
python -B jlceda-design/scripts/native.py audit examples/native/series.epcb2 examples/native/change.json local-audit.epcb2 --min-clearance-mil 6 --dc-budget examples/native/budget.json
python -B jlceda-design/scripts/native.py widen examples/native/series-wide.epcb2 examples/native/change.json local-series-wide.epcb2 --min-clearance-mil 6 --dc-budget examples/native/budget.json
```

**A20 端点接触与中部交叉**　[对照图与判读](../examples/native/README.md#10-端点接触与中部交叉)。依次退出 1、0。检查 `contacts.review` 和 `contacts.crossings`，两份图页都应报告第 5、8 行和坐标 (60, 40)。

```sh
python -B jlceda-design/scripts/native.py wire-groups examples/native/touch.esch2 --contacts
python -B jlceda-design/scripts/native.py wire-groups examples/native/cross.esch2 --contacts
```

**A21 线宽选择与余量**　[教学对照](../examples/native/README.md#11-线宽选择与余量)。第一条只读比较，原目标 16 mil 不通过，退出 1，状态为 `alternatives_only`。第二条按另一份教学修订单创建 14 mil 副本，退出 0。

```sh
python -B jlceda-design/scripts/native.py width-options examples/native/widths.epcb2 examples/native/change.json --dc-budget examples/native/budget.json --alternatives-mil 11 12 13 14 15 --min-clearance-mil 6 --min-via-clearance-mil 7
python -B jlceda-design/scripts/native.py widen examples/native/widths.epcb2 examples/native/change-14.json local-width-14.epcb2 --dc-budget examples/native/budget.json --min-clearance-mil 6 --min-via-clearance-mil 7
```

**A22 三方空网也要有依据**　[教学变体](../examples/led/README.md#11-三方空网也要有依据)。依次退出 1、0、1。第一条留下可筛选的离线报告，第二条核对有明确声明的空网，第三条识别清单与旧图板不匹配。

```sh
python -B jlceda-design/scripts/check.py handoff examples/led/expected-nc.csv examples/led/schematic-nc.json examples/led/pads-nc.json --physical --require-pair --nc-list examples/led/nc-none.json --html local-nc.html
python -B jlceda-design/scripts/check.py handoff examples/led/expected-nc.csv examples/led/schematic-nc.json examples/led/pads-nc.json --physical --require-pair --nc-list examples/led/nc-list.json
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/schematic.json examples/led/pads.json --physical --require-pair --nc-list examples/led/nc-list.json
```

**A23 同页邻线避障**　[对照图与判读](../examples/native/README.md#12-绕开图页上的已有导线)。在没有 local-detour.esch2 的目录运行，依次退出 2、0、0、0。第一条必须因第 8 行距离不足而拒绝写入，第二条才创建副本。

```sh
python -B jlceda-design/scripts/native.py reroute-wire examples/native/neighbor.esch2 examples/native/reroute.json local-detour.esch2
python -B jlceda-design/scripts/native.py reroute-wire examples/native/neighbor.esch2 examples/native/reroute.json local-detour.esch2 --avoid-lines
python -B jlceda-design/scripts/native.py audit-route examples/native/neighbor.esch2 examples/native/reroute.json local-detour.esch2 --avoid-lines
python -B jlceda-design/scripts/native.py wire-groups local-detour.esch2 --contacts
```

**A24 安装包离线自检**　在仓库根目录运行下方命令，预期退出 0，`status=passed` 且 `scope=offline_samples_only`。去掉 `--json` 显示中文结果。只下载了安装包时，见[解压后先试跑](getting-started.md#解压后先试跑)。

```sh
python -B jlceda-design/scripts/selftest.py --json
```

**A25 绕线局部预览**　[示例与图例](../examples/native/README.md#13-改线前预览规划窗口)。不需要客户端。输出文件必须是新文件，预期退出 0，`status=preview_only`。生成原生副本和复验使用 A23。

```sh
python -B jlceda-design/scripts/preview.py route examples/native/neighbor.esch2 examples/native/reroute.json local-preview-route.svg --json
```

**A26 线端到独立贴片焊盘**　[计算过程与图例](../examples/native/README.md#8-线端和焊盘拐角)。在无同名文件的目录运行。退出 0，`status=preview_only`，`below=true`，`contact=false`。同一输入执行 A15 的 8 mil 写入检查应退出 1。

```sh
python -B jlceda-design/scripts/preview.py smd examples/native/pads.epcb2 examples/native/change.json local-preview-smd.svg --minimum-mil 8 --json
```

**A27 串口线序**　图板都把 J2.2 接到 MCU_RX、J2.3 接到 MCU_TX，恰好和[独立接口表](../jlceda-design/assets/selftest/uart-expected.csv)相反。预期退出 1，shared_deviation=2，swap_candidates_count=1。打开生成的报告，核对 J2 两脚的焊盘记录。[复查方法](../jlceda-design/references/checks.md#排查同一器件上的两脚互换)

```sh
python -B jlceda-design/scripts/check.py handoff jlceda-design/assets/selftest/uart-expected.csv jlceda-design/assets/selftest/uart-sch.json jlceda-design/assets/selftest/uart-pads.json --physical --require-pair --html local-uart.html
```

**A28 单份网表排查**　从仓库根目录运行下列三条命令。第一条只看到 LED_A 的 R1.2。第二条按同号焊盘归并后，U1.5 和 J2.2 各自只有一个逻辑端点，两个网名只差 X 的大小写。前两条预期退出 1，第三条正常样例退出 0。[判读范围](../jlceda-design/references/checks.md#用单份网表查找缺少对端的网络)

```sh
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/wrong.csv
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/uart-case.json --physical
python -B jlceda-design/scripts/check.py endpoints examples/led/readback.enet
```

**A29 PCB 走线转角**　需要专业版 CLI。[同尺度图解](../examples/native/README.md#14-分层检查走线转角)。第一条退出 1，查看 `bends.issue_sample` 中的层别和行号。第二条退出 0，`inner_135=4`。锁定分支在两份样例中都单列。

```sh
python -B jlceda-design/scripts/native.py bends examples/native/bends.epcb2
python -B jlceda-design/scripts/native.py bends examples/native/eased.epcb2
```

**A30 三脚 T 接**　无需专业版客户端。第一条应创建新文件，接点为 (56, 46)。确认成功后复核几何，3 个引脚、9 个直段，均退出 0。[样例与检查步骤](../examples/led/README.md#12-为-led-增加测试点)

```sh
python -B jlceda-design/scripts/route.py --tee jlceda-design/assets/selftest/tee.json local-tee.json
python -B jlceda-design/scripts/check.py wires local-tee.json
```

**A31 原生 T 接与末端偏移**　需专业版 CLI。三条命令均应退出 0，输出文件须为新文件。按[示例说明](../examples/native/README.md#15-把三脚-t-接写入图页副本)检查接点。扩展验收还会在临时目录另造端头偏移的副本，预期退出 1。

```sh
python -B jlceda-design/scripts/native.py reroute-wire examples/native/tee-neighbor.esch2 examples/native/tee-order.json local-tee.esch2 --tee
python -B jlceda-design/scripts/native.py audit-route examples/native/tee-neighbor.esch2 examples/native/tee-order.json local-tee.esch2 --tee
python -B jlceda-design/scripts/native.py wire-groups local-tee.esch2 --contacts
```

**A32 PCB 直角倒角**　需要专业版 CLI。[图解及手算](../examples/native/README.md#16-倒角后还能避开过孔吗)。第一条因距过孔过近退出 1，不产生文件。第二条使用另一份修订单，输出须为新文件。后三条均退出 0。

```sh
python -B jlceda-design/scripts/native.py chamfer examples/native/corner.epcb2 examples/native/cut-50.json local-cut-50.epcb2
python -B jlceda-design/scripts/native.py chamfer examples/native/corner.epcb2 examples/native/cut-30.json local-cut-30.epcb2
python -B jlceda-design/scripts/native.py audit-chamfer examples/native/corner.epcb2 examples/native/cut-30.json local-cut-30.epcb2
python -B jlceda-design/scripts/native.py bends local-cut-30.epcb2
```

**A33 焊盘旁的退距比较**　需要专业版 CLI。前两条退出 1，目标净距不足，不写 PCB。后两条退出 0，生成新副本后按修订单复验。[手算与说明](../examples/native/README.md#17-焊盘旁的倒角退多少)

```sh
python -B jlceda-design/scripts/native.py chamfer-options examples/native/corner-pad.epcb2 examples/native/cut-pad-30.json --alternatives-mil 15 20 25 29
python -B jlceda-design/scripts/native.py chamfer examples/native/corner-pad.epcb2 examples/native/cut-pad-30.json local-pad-30.epcb2
python -B jlceda-design/scripts/native.py chamfer examples/native/corner-pad.epcb2 examples/native/cut-pad-20.json local-pad-20.epcb2
python -B jlceda-design/scripts/native.py audit-chamfer examples/native/corner-pad.epcb2 examples/native/cut-pad-20.json local-pad-20.epcb2
```

**A34 SPI 接口线序**　离线运行，依次预期退出 0、1、0。第一条只看端点。第二条在 HTML 中列出同一组 J3 三脚轮换。第三条用另两份修正快照复验。[判读方法](../jlceda-design/references/checks.md#排查-spi-接口的多脚轮换)

```sh
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/spi-pads.json --physical
python -B jlceda-design/scripts/check.py handoff jlceda-design/assets/selftest/spi-expected.csv jlceda-design/assets/selftest/spi-sch.json jlceda-design/assets/selftest/spi-pads.json --physical --require-pair --html local-spi.html
python -B jlceda-design/scripts/check.py handoff jlceda-design/assets/selftest/spi-expected.csv jlceda-design/assets/selftest/spi-fixed-sch.json jlceda-design/assets/selftest/spi-fixed-pads.json --physical --require-pair
```

**A35 三脚 T 接预览**　两次使用同一份修订单，均离线运行并退出 0。第一张图页有邻线，第 8 行挡住参考支线，接点改到 (64, 46)。第二张图页无邻线，接点保持 (56, 46)。[读图说明](../jlceda-design/references/revision.md#离线比较-t-接方案)

```sh
python -B jlceda-design/scripts/preview.py tee examples/native/tee-neighbor.esch2 examples/native/tee-order.json local-preview-tee.svg --json
python -B jlceda-design/scripts/preview.py tee examples/native/straight.esch2 examples/native/tee-order.json local-preview-clear.svg --json
```

**A36 PCB 倒角退距预览**　两次均无需客户端，退出 0，目标状态均为 `target_blocked`。第一张图由焊盘净距限制，第二张由过孔净距限制。[读图说明](../jlceda-design/references/layout.md#离线比较倒角退距)

```sh
python -B jlceda-design/scripts/preview.py chamfer examples/native/corner-pad.epcb2 examples/native/cut-pad-30.json local-preview-chamfer.svg --alternatives-mil 15 20 25 29 --json
python -B jlceda-design/scripts/preview.py chamfer examples/native/corner.epcb2 examples/native/cut-50.json local-preview-via-cut.svg --alternatives-mil 20 30 40 --json
```

**A37 USB-C 对端核对**　依次退出 0、1、1、1、0。先看单脚网，再看 J1 的 A6、B6 是否存在其他器件上的对端，最后按独立接口表核实图板共同偏差及两份修正快照。[判读方法](../jlceda-design/references/checks.md#查找只涉及一个位号的多脚网)

```sh
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/usb-sch.json
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/usb-sch.json --device-peers
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/usb-pads.json --physical --device-peers
python -B jlceda-design/scripts/check.py handoff jlceda-design/assets/selftest/usb-expected.csv jlceda-design/assets/selftest/usb-sch.json jlceda-design/assets/selftest/usb-pads.json --physical --require-pair
python -B jlceda-design/scripts/check.py handoff jlceda-design/assets/selftest/usb-expected.csv jlceda-design/assets/selftest/usb-fixed-sch.json jlceda-design/assets/selftest/usb-fixed-pads.json --physical --require-pair
```

**A38 指定接口分组检查**　依次退出 1、1、0、1、0。前两条检查 SPI，第三条用修正后的 PCB 复验。后两条比较 USB-C 原理图的两版数据。[判读与范围](../jlceda-design/references/checks.md#按指定引脚分组核对接口)

```sh
python -B jlceda-design/scripts/check.py links jlceda-design/assets/selftest/spi-links.csv jlceda-design/assets/selftest/spi-sch.json
python -B jlceda-design/scripts/check.py links jlceda-design/assets/selftest/spi-links.csv jlceda-design/assets/selftest/spi-pads.json --physical
python -B jlceda-design/scripts/check.py links jlceda-design/assets/selftest/spi-links.csv jlceda-design/assets/selftest/spi-fixed-pads.json --physical
python -B jlceda-design/scripts/check.py links jlceda-design/assets/selftest/usb-links.csv jlceda-design/assets/selftest/usb-sch.json
python -B jlceda-design/scripts/check.py links jlceda-design/assets/selftest/usb-links.csv jlceda-design/assets/selftest/usb-fixed-sch.json
```

**A39 接口分组离线报告**　依次退出 1、0、1。前两份报告分别查看 SPI 修正前后的 PCB 焊盘分组，第三份查看 USB-C 原理图的 D+ 拆分。[筛选与判读](../jlceda-design/references/checks.md#按接口分组生成离线报告)

```sh
python -B jlceda-design/scripts/check.py links jlceda-design/assets/selftest/spi-links.csv jlceda-design/assets/selftest/spi-pads.json --physical --limit 0 --html local-spi-map.html
python -B jlceda-design/scripts/check.py links jlceda-design/assets/selftest/spi-links.csv jlceda-design/assets/selftest/spi-fixed-pads.json --physical --html local-spi-fixed.html
python -B jlceda-design/scripts/check.py links jlceda-design/assets/selftest/usb-links.csv jlceda-design/assets/selftest/usb-sch.json --html local-usb-map.html
```

**A40 同层中心线接触**　需要专业版 CLI。第一条退出 1，定位异网交叉、同网 T 接和重叠。第二条退出 0，三段共端点单列。[图解和复查顺序](../examples/native/README.md#18-转角正常时检查异网交叉)

```powershell
python -B jlceda-design/scripts/native.py bends examples/native/contacts.epcb2 --contacts
python -B jlceda-design/scripts/native.py bends examples/native/eased.epcb2 --contacts
```

**A41 外层线间净距**　需要专业版 CLI。[四种间距对照](../examples/native/README.md#19-中心线分离时检查铜边净距)。先退出 1，三对低于示例下限。再退出 0，四对均恰好达标。

```powershell
python -B jlceda-design/scripts/native.py spacing examples/native/spacing.epcb2 --min-clearance-mil 6
python -B jlceda-design/scripts/native.py spacing examples/native/spacing-ok.epcb2 --min-clearance-mil 6
```

**A42 I²C 上拉**　离线执行，预期分别退出 1、1、0。核实并联上拉的灌电流、SCL 上升时间和候选阻值。[计算条件和板端测点](../jlceda-design/references/electrical.md)

```powershell
python -B jlceda-design/scripts/calc.py i2c --signal SDA --vmax-v 3.6 --vol-v 0.4 --sink-ma 3 --cap-pf 100 --rise-ns 300 --pullup 1800,5 --pullup 1800,5
python -B jlceda-design/scripts/calc.py i2c --signal SCL --vmax-v 3.6 --vol-v 0.4 --sink-ma 3 --cap-pf 100 --rise-ns 300 --pullup 4700,5
python -B jlceda-design/scripts/calc.py i2c --signal SCL --vmax-v 3.6 --vol-v 0.4 --sink-ma 3 --cap-pf 100 --rise-ns 300 --pullup 2200,5
```

**A43 ADC 混叠与开关频率范围**　离线执行，预期分别退出 1、0、1。第三条将三次谐波纳入复核。[原理图与 PCB 排查](../jlceda-design/references/sensitive.md#adc-读数里为什么有低频纹波)

```powershell
python -B jlceda-design/scripts/calc.py alias-band --sample-hz 50000 --source-hz 399500,400500 --band-hz 0,1000 --harmonics 2
python -B jlceda-design/scripts/calc.py alias-band --sample-hz 48000 --source-hz 399500,400500 --band-hz 0,1000 --harmonics 2
python -B jlceda-design/scripts/calc.py alias-band --sample-hz 48000 --source-hz 399500,400500 --band-hz 0,1000 --harmonics 3
```

**A44 切换 ADC 通道后的首样误差**　无需客户端。预期依次退出 1、0、0。第二次延长采样时间，第三次仅缩小前一通道到目标通道的电压阶跃。[分压与采集窗口](../jlceda-design/references/sensitive.md#adc-切换通道后的首样误差)

```powershell
python -B jlceda-design/scripts/calc.py adc-settle --bits 12 --divider-ohm 100000,100000 --series-ohm 1000 --switch-ohm 1000 --sample-pf 10 --clock-mhz 12 --cycles 47.5 --step-fs 1 --budget-lsb 0.5 --alternatives 47.5 59.5
python -B jlceda-design/scripts/calc.py adc-settle --bits 12 --divider-ohm 100000,100000 --series-ohm 1000 --switch-ohm 1000 --sample-pf 10 --clock-mhz 12 --cycles 59.5 --step-fs 1 --budget-lsb 0.5 --alternatives 47.5 59.5
python -B jlceda-design/scripts/calc.py adc-settle --bits 12 --divider-ohm 100000,100000 --series-ohm 1000 --switch-ohm 1000 --sample-pf 10 --clock-mhz 12 --cycles 47.5 --step-fs 0.125 --budget-lsb 0.5 --alternatives 47.5 59.5
```

**A45 USB-C 异号焊盘映射**　离线执行，预期退出 1、0。对照 J1 的两个逻辑脚和四个不同编号的焊盘，先定位 B6、B7 接反，再复核对照快照。[表格格式与限制](../jlceda-design/references/checks.md#逻辑脚与异号焊盘映射)

```powershell
python -B jlceda-design/scripts/check.py pin-map jlceda-design/assets/selftest/usb-map.csv jlceda-design/assets/selftest/usb-map-sch.json jlceda-design/assets/selftest/usb-map-swap.json
python -B jlceda-design/scripts/check.py pin-map jlceda-design/assets/selftest/usb-map.csv jlceda-design/assets/selftest/usb-map-sch.json jlceda-design/assets/selftest/usb-fixed-pads.json
```

**A46 逐盘离线报告**　依次退出 1、0。报告保留完整的盘号、实体盘 ID 和原理图对照。[搜索、筛选与打印](../jlceda-design/references/checks.md#逐盘离线报告)

```powershell
python -B jlceda-design/scripts/check.py pin-map jlceda-design/assets/selftest/usb-map.csv jlceda-design/assets/selftest/usb-map-sch.json jlceda-design/assets/selftest/usb-map-swap.json --limit 0 --html local-pad-swap.html
python -B jlceda-design/scripts/check.py pin-map jlceda-design/assets/selftest/usb-map.csv jlceda-design/assets/selftest/usb-map-sch.json jlceda-design/assets/selftest/usb-fixed-pads.json --limit 0 --html local-pad-ok.html
```

**A47 双板线束逐芯核对**　依次为线束接反、面板错网、四芯匹配，退出码为 1、1、0。见[线序图](images/harness.svg)和[输入说明](../jlceda-design/references/checks.md#双板线束逐芯核对)。

```powershell
python -B jlceda-design/scripts/check.py harness jlceda-design/assets/selftest/harness.json jlceda-design/assets/selftest/harness-cross.csv jlceda-design/assets/selftest/main-sch.json jlceda-design/assets/selftest/main-pads.json jlceda-design/assets/selftest/panel-sch.json jlceda-design/assets/selftest/panel-pads.json
python -B jlceda-design/scripts/check.py harness jlceda-design/assets/selftest/harness.json jlceda-design/assets/selftest/harness-ok.csv jlceda-design/assets/selftest/main-sch.json jlceda-design/assets/selftest/main-pads.json jlceda-design/assets/selftest/panel-sch.json jlceda-design/assets/selftest/panel-pads-bad.json
python -B jlceda-design/scripts/check.py harness jlceda-design/assets/selftest/harness.json jlceda-design/assets/selftest/harness-ok.csv jlceda-design/assets/selftest/main-sch.json jlceda-design/assets/selftest/main-pads.json jlceda-design/assets/selftest/panel-sch.json jlceda-design/assets/selftest/panel-pads.json
```

**A48 连接器固定脚与屏蔽脚**　依次为未声明、单盘错网和全部匹配。预期退出码 1、1、0。见[逐盘图解](images/mounts.svg)和[字段说明](../jlceda-design/references/checks.md#连接器固定脚与屏蔽脚)。

```powershell
python -B jlceda-design/scripts/check.py harness jlceda-design/assets/selftest/harness.json jlceda-design/assets/selftest/harness-ok.csv jlceda-design/assets/selftest/main-sch.json jlceda-design/assets/selftest/main-pads.json jlceda-design/assets/selftest/mounts-sch.json jlceda-design/assets/selftest/mounts-pads.json
python -B jlceda-design/scripts/check.py harness jlceda-design/assets/selftest/harness-mounts.json jlceda-design/assets/selftest/harness-ok.csv jlceda-design/assets/selftest/main-sch.json jlceda-design/assets/selftest/main-pads.json jlceda-design/assets/selftest/mounts-sch.json jlceda-design/assets/selftest/mounts-bad.json
python -B jlceda-design/scripts/check.py harness jlceda-design/assets/selftest/harness-mounts.json jlceda-design/assets/selftest/harness-ok.csv jlceda-design/assets/selftest/main-sch.json jlceda-design/assets/selftest/main-pads.json jlceda-design/assets/selftest/mounts-sch.json jlceda-design/assets/selftest/mounts-pads.json
```

**A49 两脚器件两端同网**　先看网络上有没有其他位号，再分别检查原理图与焊盘上的 R7，最后对照独立预期并复验。预期退出码 0、1、1、1、0、0。见[时钟网络图](images/two-pin.svg)和[结果解释](../jlceda-design/references/checks.md#两脚器件两端同网)。

```powershell
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/clock-sch.json --device-peers
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/clock-sch.json --two-pin
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/clock-pads.json --two-pin --physical
python -B jlceda-design/scripts/check.py handoff jlceda-design/assets/selftest/clock-expected.csv jlceda-design/assets/selftest/clock-sch.json jlceda-design/assets/selftest/clock-pads.json --physical --require-pair
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/clock-fixed-sch.json --two-pin
python -B jlceda-design/scripts/check.py handoff jlceda-design/assets/selftest/clock-expected.csv jlceda-design/assets/selftest/clock-fixed-sch.json jlceda-design/assets/selftest/clock-fixed-pads.json --physical --require-pair
```

**A50 直连差分对极性**　依次检查图板同时反接、仅 PCB 反接以及图板均修正后的快照，预期退出码 1、1、0。见[极性图解](images/polarity.svg)和[结果说明](../jlceda-design/references/checks.md#直连差分对极性)。

```powershell
python -B jlceda-design/scripts/check.py polarity jlceda-design/assets/selftest/pair.csv jlceda-design/assets/selftest/pair-cross-sch.json jlceda-design/assets/selftest/pair-cross-pads.json
python -B jlceda-design/scripts/check.py polarity jlceda-design/assets/selftest/pair.csv jlceda-design/assets/selftest/pair-sch.json jlceda-design/assets/selftest/pair-cross-pads.json
python -B jlceda-design/scripts/check.py polarity jlceda-design/assets/selftest/pair.csv jlceda-design/assets/selftest/pair-sch.json jlceda-design/assets/selftest/pair-pads.json
```

**A51 差分对经过串联器件**　使用同一份原理图和两张独立脚号表，只更换 PCB 焊盘快照。依次复现后段反接、两段反接、跨段同网和正常接线，预期退出码 1、1、1、0。见[分段图解](images/series.svg)和[结果说明](../jlceda-design/references/checks.md#差分对经过串联器件)。

```powershell
python -B jlceda-design/scripts/check.py polarity jlceda-design/assets/selftest/pair.csv jlceda-design/assets/selftest/series-sch.json jlceda-design/assets/selftest/series-cross.json --series jlceda-design/assets/selftest/series.csv
python -B jlceda-design/scripts/check.py polarity jlceda-design/assets/selftest/pair.csv jlceda-design/assets/selftest/series-sch.json jlceda-design/assets/selftest/series-double.json --series jlceda-design/assets/selftest/series.csv
python -B jlceda-design/scripts/check.py polarity jlceda-design/assets/selftest/pair.csv jlceda-design/assets/selftest/series-sch.json jlceda-design/assets/selftest/series-bypass.json --series jlceda-design/assets/selftest/series.csv
python -B jlceda-design/scripts/check.py polarity jlceda-design/assets/selftest/pair.csv jlceda-design/assets/selftest/series-sch.json jlceda-design/assets/selftest/series-ok.json --series jlceda-design/assets/selftest/series.csv
```

**A52 同层差分走线长度差**　需要专业版 CLI。两份 PCB 使用相同的端点和上限，依次退出 1、0。见[走线对照](images/pair-length.svg)和[边界说明](../jlceda-design/references/speed.md#从原生走线核对差分线长差)。

```powershell
python -B jlceda-design/scripts/native.py pair-length jlceda-design/assets/selftest/length.epcb2 jlceda-design/assets/selftest/length.json
python -B jlceda-design/scripts/native.py pair-length jlceda-design/assets/selftest/length-ok.epcb2 jlceda-design/assets/selftest/length.json
```

**A53 差分对线长差与时延偏斜**　需要专业版 CLI。使用同一份预算检查等长、大幅绕行和小幅绕行三份教学 PCB，依次退出 1、1、0。见[三组对照](images/pair-skew.svg)和[判读方法](../jlceda-design/references/speed.md#线长差与时延偏斜一起检查)。

```powershell
python -B jlceda-design/scripts/native.py pair-length jlceda-design/assets/selftest/length-ok.epcb2 jlceda-design/assets/selftest/skew.json
python -B jlceda-design/scripts/native.py pair-length jlceda-design/assets/selftest/length.epcb2 jlceda-design/assets/selftest/skew.json
python -B jlceda-design/scripts/native.py pair-length jlceda-design/assets/selftest/skew.epcb2 jlceda-design/assets/selftest/skew.json
```

**A54 按引脚预留直出距离**　前三条为离线规划、检查与受阻案例，退出码 0、0、1。后三条需专业版 CLI，生成副本后回读并复核邻线，均退出 0。输出文件名须未占用。见[对照图](images/pin-lead.svg)和[字段说明](../jlceda-design/references/checks.md#按引脚预留直出距离)。

```powershell
python -B jlceda-design/scripts/route.py jlceda-design/assets/selftest/lead.json local-lead.json
python -B jlceda-design/scripts/check.py wires local-lead.json
python -B jlceda-design/scripts/route.py jlceda-design/assets/selftest/lead-blocked.json local-lead-blocked.json
python -B jlceda-design/scripts/native.py reroute-wire jlceda-design/assets/selftest/neighbor.esch2 jlceda-design/assets/selftest/lead-order.json local-lead.esch2 --avoid-lines
python -B jlceda-design/scripts/native.py audit-route jlceda-design/assets/selftest/neighbor.esch2 jlceda-design/assets/selftest/lead-order.json local-lead.esch2 --avoid-lines
python -B jlceda-design/scripts/native.py wire-groups local-lead.esch2 --contacts
```

**A55 比较测试点接线的备用主线**　前三条离线命令依次退出 1、0、0，第一条不写文件。后三条使用专业版 CLI 生成、复审副本并检查导线组，均应退出 0。请使用空闲的输出文件名。见[接线对照](images/tee-retry.svg)和[比较字段](../jlceda-design/references/checks.md#比较三脚接线的备用主线)。

```powershell
python -B jlceda-design/scripts/route.py --tee jlceda-design/assets/selftest/tee-corner.json local-tee-corner.json
python -B jlceda-design/scripts/route.py --tee jlceda-design/assets/selftest/tee-retry.json local-tee-retry.json
python -B jlceda-design/scripts/check.py wires local-tee-retry.json
python -B jlceda-design/scripts/native.py reroute-wire jlceda-design/assets/selftest/tee-neighbor.esch2 jlceda-design/assets/selftest/tee-retry-order.json local-tee-retry.esch2 --tee
python -B jlceda-design/scripts/native.py audit-route jlceda-design/assets/selftest/tee-neighbor.esch2 jlceda-design/assets/selftest/tee-retry-order.json local-tee-retry.esch2 --tee
python -B jlceda-design/scripts/native.py wire-groups local-tee-retry.esch2 --contacts
```

**A56 走线到过孔外环的净距**　需要专业版 CLI，三条命令均只读，依次退出 0、1、0。看[对照图](images/via-spacing.svg)及[检查范围](../jlceda-design/references/layout.md#检查外层走线到过孔外环的净距)。同一份输入分别量线到线、线到过孔，最后用另一份样例检查临界值。

```powershell
python -B jlceda-design/scripts/native.py spacing jlceda-design/assets/selftest/via-near.epcb2 --min-clearance-mil 9
python -B jlceda-design/scripts/native.py via-spacing jlceda-design/assets/selftest/via-near.epcb2 --min-via-clearance-mil 9
python -B jlceda-design/scripts/native.py via-spacing jlceda-design/assets/selftest/via-limit.epcb2 --min-via-clearance-mil 9
```

**A57 网名特殊字符与拆网复查**　仅需 Python，依次退出 0、1、1、1、0、0。前两条比较同一份原理图网表，第三条读焊盘快照，第四条用独立引脚表确认拆网，最后两条复核修正后的逻辑网表。见[对照图](images/label-audit.svg)和[判读方法](../jlceda-design/references/checks.md#检查网名中的特殊字符)。

```powershell
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/label-sch.json
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/label-sch.json --label-audit
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/label-pads.json --physical --label-audit
python -B jlceda-design/scripts/check.py links jlceda-design/assets/selftest/label-links.csv jlceda-design/assets/selftest/label-sch.json --limit 0
python -B jlceda-design/scripts/check.py endpoints jlceda-design/assets/selftest/label-fixed.json --label-audit
python -B jlceda-design/scripts/check.py links jlceda-design/assets/selftest/label-links.csv jlceda-design/assets/selftest/label-fixed.json --limit 0
```

**A58 原理图和 PCB 外框间距**　只需 Python，退出码依次为 0、1、0、1、0。前三条复核同一图页的对角距离。后两条用同一组参数检查调整前后的 PCB。见[对照图](images/placement-gaps.svg)和[字段说明](../jlceda-design/references/checks.md#测量外框间距与边距)。

```powershell
python -B jlceda-design/scripts/check.py bounds jlceda-design/assets/selftest/gap-sheet.json
python -B jlceda-design/scripts/check.py bounds jlceda-design/assets/selftest/gap-sheet.json --item-gap 6
python -B jlceda-design/scripts/check.py bounds jlceda-design/assets/selftest/gap-sheet.json --item-gap 5
python -B jlceda-design/scripts/check.py bounds jlceda-design/assets/selftest/gap-board.json --item-gap 2 --keepout-gap 3 --edge-gap 2
python -B jlceda-design/scripts/check.py bounds jlceda-design/assets/selftest/gap-fixed.json --item-gap 2 --keepout-gap 3 --edge-gap 2
```

**A59 导线与文字留白**　离线运行，依次退出 0、1、0、0。第一条只查接线，第二条查同一根线与注释框的关系。第三条使用预先列好障碍的输入写入新文件，第四条用原文字框复验。输出名必须空闲。见[改线对照](images/wire-text.svg)和[判读方法](../jlceda-design/references/checks.md#检查导线与文字的留白)。

```powershell
python -B jlceda-design/scripts/check.py wires jlceda-design/assets/selftest/text-direct.json
python -B jlceda-design/scripts/check.py wires jlceda-design/assets/selftest/text-direct.json --text-boxes jlceda-design/assets/selftest/text-boxes.json
python -B jlceda-design/scripts/route.py jlceda-design/assets/selftest/lead.json local-text-wire.json
python -B jlceda-design/scripts/check.py wires local-text-wire.json --text-boxes jlceda-design/assets/selftest/text-boxes.json
```

**A60 普通通孔型过孔的钻孔与孔环**　需要专业版 CLI，四条命令只读，依次退出 0、1、0、1。先对同一份 PCB 分别查走线到外环、孔边间距与单侧孔环宽度，再复核临界值和未覆盖的埋孔。见[对照图](images/via-drills.svg)和[报告判读](../jlceda-design/references/layout.md#检查过孔的孔边间距和孔环宽度)。

```powershell
python -B jlceda-design/scripts/native.py via-spacing jlceda-design/assets/selftest/drill-near.epcb2 --min-via-clearance-mil 9
python -B jlceda-design/scripts/native.py via-drills jlceda-design/assets/selftest/drill-near.epcb2 --min-drill-gap-mil 8 --min-ring-mil 5
python -B jlceda-design/scripts/native.py via-drills jlceda-design/assets/selftest/drill-limit.epcb2 --min-drill-gap-mil 8 --min-ring-mil 5
python -B jlceda-design/scripts/native.py via-drills jlceda-design/assets/selftest/via-limit.epcb2 --min-drill-gap-mil 8 --min-ring-mil 5
```

**A61 规划时避让文字**　离线运行，使用空的输出位置。先复现直线压字，再用同一份文字框规划并分别复核两脚与三脚接线。依次退出 0、1、0、0、0、0。见[两种接法](images/text-path.svg)和[输入说明](../jlceda-design/references/checks.md#规划时直接避让文字框)。

```powershell
python -B jlceda-design/scripts/route.py jlceda-design/assets/selftest/text-path.json local-no-text.json
python -B jlceda-design/scripts/check.py wires local-no-text.json --text-boxes jlceda-design/assets/selftest/text-path-boxes.json
python -B jlceda-design/scripts/route.py --text-boxes jlceda-design/assets/selftest/text-path-boxes.json jlceda-design/assets/selftest/text-path.json local-text-pair.json
python -B jlceda-design/scripts/check.py wires local-text-pair.json --text-boxes jlceda-design/assets/selftest/text-path-boxes.json
python -B jlceda-design/scripts/route.py --tee --text-boxes jlceda-design/assets/selftest/text-path-boxes.json jlceda-design/assets/selftest/text-path-tee.json local-text-tee.json
python -B jlceda-design/scripts/check.py wires local-text-tee.json --text-boxes jlceda-design/assets/selftest/text-path-boxes.json
```

A1–A3 使用独立构造的 .esch2 和 .epcb2 源文件。脚本仅在新文件里生成候选，不回写已打开的工程。电气连通、净距、温升和制造状态需进一步验证。
