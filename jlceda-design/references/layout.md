# 从网表到实铜

## 同步与布局

1. 绑定同版图页、Board 和 PCB。查位号、关联 ID、封装、逐盘网、变体与禁动对象。先比较预期 ECO 增删改，再应用授权差异，回读确认没有把换件变成删放或重编号。改版保留锁定件、已调通的线、规则与未涉及区域。转板后用 [三方核对](checks.md#转板三方核对) 对照独立预期、原理图与 PCB。若逻辑脚号与封装盘号不同，先用[独立映射表](checks.md#逻辑脚与异号焊盘映射)逐盘核对。只审板可直接从 PCB 开始，记录缺少的对照。高亮只覆盖部分预期焊盘时，用焊盘快照[查网名特殊字符](checks.md#检查网名中的特殊字符)，再查物理铜连接。串阻布线前从焊盘快照[复核两端网名](checks.md#两脚器件两端同网)，再沿源端与负载端分别查铜连接。差分对经过串阻或隔直电容时，[分段查极性](checks.md#差分对经过串联器件)，再复核两路焊盘引出、参考面与器件周围的局部间距。
2. 按实物坐标核闭合板框、开槽、孔型、边距、螺帽和工具空间、插拔路径、反面器件、限高与禁布。外部坐标用两处已知点校尺度和方向，第三个非共线点查镜像，核单位、封装锚点和实际外形。分面做 [外框预检](checks.md#外框预检)。用机械图确定[器件、禁区和边缘的间距](checks.md#测量外框间距与边距)，核清哪些连接器须紧贴板边或伸出板外，再按实物核对异形边界、穿板件和插拔空间。
3. 从固定件和接口向内排。先摆保护和回流入口、变换器和负载、主控与内存、时钟与模拟前端。把去耦的供电脚、电容两端、地孔、参考面视为一条闭环。试几种合法朝向，以真实焊盘和器件外形比较环路、出口、热、串扰与装配。别按中心距离或飞线总长单独排序。
4. 抽最挤区域，连同相邻扇出、电源地孔、差分通道、爬电和返修空间一起试走。检查几条线能否同时通过。放不下先调朝向、器件位置、层分配或工艺。约束未满足的候选不参与美观排名。

## 布线与回流

- 先保关键环路、参考面和通道，再排时钟/差分、敏感采样、主干与一般信号。按电气优先级穿插供电与地。关键网先人工规划并保护，批量布剩余许可网，先试一组、回读再扩大。分支和换层须有意图。
- 同类总线尽量顺序一致、少绕折、易追踪。常规优先 45°、短直出盘、合理居中。差分相位、载流和制造优先。按网组比较新旧长度、折点、孔数、最小净距和铜颈。同层无分支的差分走线可[从快照核对长度差](speed.md#从原生走线核对差分线长差)。封装延迟不对称时[同时核对偏斜](speed.md#线长差与时延偏斜一起检查)，确认较晚到达的一侧。避免为减一个孔绕远或切地。
- 每次改线、孔、铜区或优先级都重建受影响覆铜。核层别、网络、正负片、避让、热焊盘、孤岛、细颈及焊盘实际接入。负片内电层画线可能形成避空，要看最终铜图。不要跨隔离带缝地。
- 沿每条关键线向相邻参考面投影，查跨分割、孔阵和板边缺口。反向再查新加的孔、开窗、铜区是否切断旧线回流。双层板优先保持连续地路径，局部换层查就近同网回流通道。

模拟采样通道先从 ADC 盘追到串联电阻和分压支路。比较各通道的回流细颈和高阻段走向，再做[首样与扫描顺序对照](sensitive.md#adc-切换通道后的首样误差)。

## 复查外层走线转角

有专业版 CLI 时，在技能目录用 `python -B scripts/native.py bends board.epcb2` 只读检查已合并的 PCB 快照。先做[官方格式校验](revision.md#校验原生源码)，有错误或警告时先核诊断。用 `assets/selftest/bends.epcb2` 和 `assets/selftest/eased.epcb2` 替换文件名即可试跑，预期分别退出 1 和 0。

1. 范围限 PCB 文档中顶层 1、底层 2 的具名 LINE。同一文档、层、网名、精确坐标分组。检查 `lines`、`other_layer_lines`、`unnamed_lines`。不会将空网直线并成一网，也不跨层或跨板拼接。
2. 恰好两段共端点算一对。以共端点为原点向两端作向量，点积为零是直角，正值且不共线是锐角，共线同向是重叠。原生记录起止顺序不影响结果。查 `right`、`acute`、`overlap` 和最多 10 个 `issue_sample`。按 `document`、`net`、`layer`、`at_mil`、行号和 ID 回查。坐标用精确分数字符串表示。保留锁定状态。
3. `inner_135` 表示内角 135°，即行进方向转了 45°。`straight` 是直行，`other_obtuse` 是其余钝角。三段或更多共端点单列 `branches`，不拆成多个转角。最多展示 10 个分支，每处分支展示前 4 条线及总度数 `degree`。
4. `review` 和 `no_pairs` 退出 1。前者有需复核的转角或重叠，后者无可检查的二段接点。`no_flagged_pairs` 退出 0，仅说明已查接点没有上述提示。异常输入、零长具名线段或坐标标记冲突退出 2。

默认只检查中心线的显式共端点。回编辑器查看完整邻域，按项目要求判断是否需要改线。保留有依据的调长、焊盘入口及特殊结构。改后重铺、检查回流与间距、复核 DRC。原理图的正交接线另按[图页流程](schematic.md)核查。

## 检查外层直线接触

排查异网短路风险、重复线段或隐藏分支时，先在技能目录运行 `python -B scripts/native.py bends board.epcb2 --contacts`。替换成 `assets/selftest/contacts.epcb2` 可复现三对提示，换成 `assets/selftest/eased.epcb2` 复现对照。输出保留原转角结果，另看 `bends.contacts`。

1. 先查 `samples.different_net`。同一 PCB、同一外层的不同网名直线若共端点、交叉、T 接或重叠，按行号和 ID 回查实际网络、设计意图和编辑器 DRC。原理图上交叉可无连接，PCB 同层铜线交叉需优先排查短路。
2. `unknown_net` 表示至少一条线未分配网名。先核实归属。再看 `same_net`，只列出未拆段 T 接、内部交叉、共线重叠。分支可能有意保留。核实锁定状态和邻近走线后再决定是否调整。
3. `SHARED_END`、`UNSPLIT_T`、`CROSSING` 给出交点 `at`，`OVERLAP` 给出区间 `span`。单位 mil，坐标为精确分数字符串。每类网名关系最多展示 10 对，`counts` 按线段对统计，多线汇合时同一坐标可出现多次。
4. 仅当转角为 `no_flagged_pairs` 且接触为 `clear` 时退出 0。任一项为 `review` 或 `no_pairs` 均退出 1。横向投影相交的候选超过 50 万对时退出 2，缩小范围后应保留邻网和跨边界走线。

上述检查只比较直线中心线。中心线分离时仍可能发生铜边接触，可继续检查线间净距。

## 检查外层直线铜边净距

先按原理图和实际板卡确认网络用途，再从当前项目的线对线间距规则取值。不同网络类的下限可能不同，本命令每次统一使用一个正数，逐对照实际规则复核。若只在准备加宽一条线，另用 [单线改版预检](revision.md) 对比前后差值。

在技能目录试跑。需要专业版 CLI。第一份样例有 3 对低于教学下限，第二份有 4 对恰好达到下限。两次都只读。

```powershell
python -B scripts/native.py spacing assets/selftest/spacing.epcb2 --min-clearance-mil 6
python -B scripts/native.py spacing assets/selftest/spacing-ok.epcb2 --min-clearance-mil 6
```

1. 先看 `spacing.pairs`。只比较同一 PCB 同一外层的 LINE，排除具名同网对。空网保留参与筛查并标记 `unknown_net`。多板合计时须核实目标板是否有可比较的对象。其他层直线计入 `other_layer_lines`。
2. 看 `counts` 和 `samples`。先复查铜边相叠 `overlap` 和相切 `touching`，再看留有间隙但不足的 `below_minimum`。这三项合计为 `below`。恰好达标的 `at_minimum` 单列。每类最多展示 10 对，含层、网名、文件行号、对象 ID、锁定状态和线宽。
3. `signed_gap_mil` 为有限中心线间距减去两线半宽之和，按圆头等宽直线计算。负值说明模型中铜边相叠。显示值保留至多六位小数，分类按精确距离平方判断。小数参数可能以分数字符串返回。
4. 有低于下限的线对、存在空网或全局无可比线对时退出 1。输入异常、横向候选超过 50 万对时退出 2。仅 `within_limit` 退出 0。先处理官方校验报出的错误和警告。
5. 对照原理图逐脚检查网络是否分配正确，再在编辑器中高亮两条线，检查层别、规则优先级和邻近实铜。圆弧、焊盘、过孔、内层、覆铜、板边与特殊规则均未覆盖。修改后重铺并运行整板 DRC。

## 检查外层走线到过孔外环的净距

`spacing` 只比较外层走线。查过孔时，先对照原理图、PCB 实际网名和层叠，再从项目规则读取**线到过孔铜外缘**的下限。它可能与线间距、钻孔到铜的距离各不相同。以下示例恰好都用 9 mil，不能作为其他板的默认规则。需安装专业版 CLI，在含 SKILL.md 的目录运行。

```powershell
python -B scripts/native.py spacing assets/selftest/via-near.epcb2 --min-clearance-mil 9
python -B scripts/native.py via-spacing assets/selftest/via-near.epcb2 --min-via-clearance-mil 9
python -B scripts/native.py via-spacing assets/selftest/via-limit.epcb2 --min-via-clearance-mil 9
```

| 输入与检查 | 如何核实 |
|---|---|
| [近孔样例](../assets/selftest/via-near.epcb2)的走线之间 | 两条异网直线间距足够，退出 0。仍需另查过孔 |
| 同一文件的走线到孔环 | 顶层第 5 行 VCC_3V3 宽 10，第 8 行 GND 通孔外径 20。孔心到有限线段的距离为 23，铜边净距为 23 − 5 − 10 = 8 mil。退出 1 |
| [临界样例](../assets/selftest/via-limit.epcb2)的走线到孔环 | 通孔中心 y 从 223 变为 224，净距恰好 9 mil。退出 0。两份数据是独立教学样例。第 8 行通孔已锁定，命令只读 |

**回读结果**

1. 核对 `via_spacing.pairs` 和 `boards_without_pairs`。同一 PCB 内，逐层比较外层直线和普通通孔，排除具名同网。盲埋孔须有唯一有效的 BLIND 层对，仅比较实际涉及的外层。第 10 行埋孔只连内层 15、16，计入 `inner_only_vias`。一颗通孔可与两面各自的走线形成多对。
2. 查看 `counts` 和 `samples` 中的重叠、相切、不足及恰好达标四类，含义同[走线间距](#检查外层直线铜边净距)。每类最多列 10 对。按 `line.fileLine`、`via.fileLine`、对象 ID、网名、层和孔心坐标回到板上确认。按圆头线段和过孔外圆的包络计算，重叠只提示复查。分类使用精确距离平方，显示净距保留至多六位小数，分数字符串表示精确坐标或尺寸。
3. `below` 非零、层对未解析、外层对象网名为空或任一板无可比对象时退出 1。多个问题可能同时存在，逐项核对 `unresolved_count`、`unnamed_lines` 和 `unnamed_outer_vias`。仅 `within_limit` 退出 0。数据错误、非正下限或横向候选超过 50 万对时退出 2。先处理官方校验错误和告警。
4. 该命令使用一次指定的统一下限。按网络类别、实际孔环和特殊规则复核，尤其注意钻孔公差、非圆铜形、焊盘、圆弧、铺铜、内层、孔间距和回流路径。修改后按层重新确认连接，重铺并运行整板 DRC。

## 检查过孔的孔边间距和孔环宽度

地孔阵列、散热过孔或回流过孔靠得很近时，先核对原理图的地网划分与 PCB 实际网名。检查[走线到过孔外环](#检查外层走线到过孔外环的净距)后，另查钻孔间距和单侧孔环。两个孔即使同网也要核对钻孔间距。

**先确认尺寸定义**　向板厂核实当前工艺对钻孔、成品孔、孔边间距、孔环和公差的定义。命令按快照中的名义 `holeDiameter`、`viaDiameter` 计算，同心圆模型不补偿钻偏、镀铜和蚀刻。以下 9、8、5 mil 都是教学值，实际下限取自本项目和适用工艺。参数均须为正数，以 mil 为单位。

在含 SKILL.md 的目录运行，需专业版 CLI。命令只读，先看官方校验结果。

```powershell
python -B scripts/native.py via-spacing assets/selftest/drill-near.epcb2 --min-via-clearance-mil 9
python -B scripts/native.py via-drills assets/selftest/drill-near.epcb2 --min-drill-gap-mil 8 --min-ring-mil 5
python -B scripts/native.py via-drills assets/selftest/drill-limit.epcb2 --min-drill-gap-mil 8 --min-ring-mil 5
python -B scripts/native.py via-drills assets/selftest/via-limit.epcb2 --min-drill-gap-mil 8 --min-ring-mil 5
```

| 样例 | 核对结果 |
|---|---|
| [两个 GND 过孔](../assets/selftest/drill-near.epcb2) | 第 1 条比较电源走线和两个孔的外环，最小铜距 9 mil，退出 0。第 2 条按同一文件第 8、9 行比较孔边，中心距 17 减去两个 5 mil 半径，只剩 7 mil。第 9 行单侧孔环宽 (18 − 10) ÷ 2 = 4 mil。两项均不足，退出 1 |
| [临界例](../assets/selftest/drill-limit.epcb2) | 第 9 行中心 x 从 317 改为 318，外径从 18 增至 20。孔边间距达到 8 mil，两个孔环均为 5 mil，退出 0。两文件为独立教学输入 |
| [含埋孔的例子](../assets/selftest/via-limit.epcb2) | 第 10 行是 BLIND 类型且仅涉及内层，列在 `unsupported`。仅余一个普通通孔型过孔，无法比较孔对，退出 1 |

**报告判读**

1. 在 `via_drills` 中看 `normal_vias`、`pairs` 和 `boards_without_pairs`。同一 PCB 中的普通圆形 NORMAL 过孔两两比较，每对仅计一次。网名为空也比较，`same_net` 为 `null`。不同 PCB 不互查。
2. `pairs_below` 合计孔相叠、相切和留有间隙但不足的孔对。`counts.at_minimum` 单列等于下限的孔对。`samples` 每类给出最多 10 对，按对象 ID、`fileLine` 和孔心坐标定位。`signed_gap_mil` 是孔心距减去两个孔半径，负值表示名义孔相叠。显示最多六位小数，判定按精确距离平方。
3. `rings_below` 统计孔环过窄的过孔，`ring_samples` 最多给出 10 个。`narrowest_ring` 标出最窄的一例，`rings_at_minimum` 统计恰好达标的数量。尺寸可能显示为分数字符串。
4. 仅 `within_limit` 退出 0。有不足、非 NORMAL 过孔或任一板没有可比孔对时退出 1，查看全部计数。输入或执行错误、横向候选超过 50 万对时退出 2。该命令不覆盖焊盘孔、安装孔、槽、背钻、盲埋孔层对或过孔间铜距。调整后重新核对回流和相邻铜，运行整板 DRC，并在[制造包](release.md)中叠加实际钻孔图完成 DFM 核查。

## 生成单个直角的倒角副本

适合原生简化走线样例和独立复验。先查[转角检查](#复查外层走线转角)的 `right` 样本，结合原理图、图板版本和网络用途核实改线范围。原理图的正交接线不参与此项。电脑有专业版 CLI 时从技能目录试跑，文件名须未占用。

```sh
python -B scripts/native.py chamfer assets/selftest/corner.epcb2 assets/selftest/cut-50.json local-cut-50.epcb2
python -B scripts/native.py chamfer assets/selftest/corner.epcb2 assets/selftest/cut-30.json local-cut-30.epcb2
python -B scripts/native.py audit-chamfer assets/selftest/corner.epcb2 assets/selftest/cut-30.json local-cut-30.epcb2
python -B scripts/native.py bends local-cut-30.epcb2
```

- `document`、`ids`、`net`、`layer`、`corner_mil`、`width_mil` 指定唯一 PCB、两条原始 LINE、网名、外层、共同角点和相同线宽。原线须水平与垂直相接，未组合、未锁定、无附加字段。坐标、线宽及每边退距 `setback_mil` 为整数 mil。退距须大于零且小于两边长度。
- 按实际规则分别输入 `line_gap_mil` 和 `via_gap_mil`。对同层异网直线和普通通孔计算圆头铜边净距。检查两条保留段和新斜线，精确比较距离平方，等于下限允许。负间距代表重叠。同网对象接触截去部分或新斜线时停止，避免更改分支。
- 例中第一条退出 1，净距不足，检查 `chamfer.failed_lines`。第二条生成新副本。只缩短原两段靠近角点的一端，追加同网同宽的斜线。后两条复验 `exact` 和内角。核对 `closest`、`shorter_mil` 与 `unchanged_ends_mil`。未遇到某类邻居时不报告该类净距。
- 只接受 DOCHEAD、META、CANVAS、NET、外层 LINE、普通 VIA 和下述独立贴片 PAD。拒绝目标 NET 标注的差分或等长组。复杂板含器件、多层焊盘、圆弧、铺铜、板框等内容时，请在编辑器内处理，不能删掉这些对象来通过检查。例中 6 和 7 mil 仅为教学输入。限于局部几何，实际改板还要核对线长、时序、回流、规则、板边、实铜及整板 DRC。

### 在焊盘旁比较倒角退距

板上有 PAD 时必须另外给出正数 `pad_gap_mil`，取自该走线与焊盘的实际规则。独立外层焊盘支持圆形、矩形、圆角矩形和长圆形。非圆形只接受 90° 的整数倍旋转。遇到钻孔、分层定义、偏移或不能确认的形状时停止。另一外层的贴片焊盘只计入 `off_layer_pads`。焊盘净距最小显示 0，`contact` 表示接触或重叠，不能由此推算重叠深度。

```sh
python -B scripts/native.py chamfer-options assets/selftest/corner-pad.epcb2 assets/selftest/cut-pad-30.json --alternatives-mil 15 20 25 29
python -B scripts/native.py chamfer assets/selftest/corner-pad.epcb2 assets/selftest/cut-pad-30.json local-pad-30.epcb2
python -B scripts/native.py chamfer assets/selftest/corner-pad.epcb2 assets/selftest/cut-pad-20.json local-pad-20.epcb2
python -B scripts/native.py audit-chamfer assets/selftest/corner-pad.epcb2 assets/selftest/cut-pad-20.json local-pad-20.epcb2
```

1. 首条只读比较原目标与 1 至 15 个较小且互不重复的正整数退距。按 `comparison.options` 查看各档 `closest` 与 `failed_lines`，`passing_mil` 只列本次试算合格的档位。原目标未过时退出 1，即使存在合格备选也不会自动改写修订单。输入无效或碰到同网分支等不支持情况时停止比较。
2. 本例按 8 mil 焊盘净距演示。第二条应拦截 30 mil 方案。第三条使用独立的 20 mil 修订单生成新副本。最后按同一修订单复验。确认线长变化可接受后，再在真实工程复核原理图网络、封装脚号及整板 DRC。

### 离线比较倒角退距

想在选择修订单前比较走线缩短量与各类铜边净距时，在技能目录运行以下命令。使用新文件名。只需 Python 标准库，输入格式与上节相同。

```sh
python -B scripts/preview.py chamfer assets/selftest/corner-pad.epcb2 assets/selftest/cut-pad-30.json local-preview-chamfer.svg --alternatives-mil 15 20 25 29 --json
python -B scripts/preview.py chamfer assets/selftest/corner.epcb2 assets/selftest/cut-50.json local-preview-via-cut.svg --alternatives-mil 20 30 40 --json
```

- 各档都从同一原始直角计算，表中“缩短量”是中心线总长减少量。每类报告该档最接近的异网对象及其源文件行号。先核对项目下限，再看 `options[].nearest` 和 `violations`。多处冲突时请用专业版 `chamfer-options` 检查 `failed_lines` 和完整网名。
- 第一例 29 mil 时，焊盘净距约 8.435 mil，超过示例下限约 0.435 mil。30 mil 时只剩 7.728 mil。第二例没有贴片焊盘，50 mil 时过孔净距不足。未遇到某类异网对象会显示“无比较对象”，三类均无对象时不出图。
- 局部判定在显示舍入前进行，等于下限允许。独立贴片焊盘接触或重叠显示“接触”。净距和线长仅供复查，未核对板厂规则绑定、完整封装、实铜和整板 DRC。导出前核实尺寸和行号可以公开。
- `preview.py` 退出 0 仅表示已生成 SVG。原目标状态看 `target_status`，可用备选看 `passing_mil`。该命令不会选择档位、改写修订单、调用官方 CLI 或写 PCB。做决定前使用上节命令核实。尺寸或下限过长不适合图面时，直接用原生比较命令查数值。

## 整理旧板时怎样取舍

按网络、层和区域列出本次可改对象、锁定对象和基线。先以小范围试改比较同一组指标。修改后核网络身份、规则、邻线与回流，再决定是否扩大范围。若用户要整板整理，给出检查过的网络或区域数与应查总数，抽查不能写成全板。

| 观察到的现象 | 复查与处理 |
|---|---|
| 碎折、绕路、密集换层 | 先查障碍物、调长与层间返回。删无效折返，保留必要补偿和并联孔 |
| 一组总线反复交叉 | 查端点顺序、通道宽度和源同步关系。未获允许不改引脚映射 |
| 线擦过盘边、铜环或同网线端 | 按实际铜形量接触宽度与加工余量。端点相切、尖点接触和窄颈优先修 |
| 粗铜在汇流处突然收细 | 连续追到端子、热焊盘辐条、过孔两端与回线，按最窄有效截面及分流重算 |
| 位号、极性或方向容易认错 | 分正反面看实际阻焊开窗和装配图，对照插拔方向及装上邻件后的可见性 |

保留调长、爬电、开尔文引出等有依据的例外。工整收益不能抵消电气、工艺或结构退化。对继续失败的候选先查布局和规则，回退该候选并保留已验证部分。

## 验收

按层和关键网看最终铜、正反面装配与丝印。位号能唯一对应，方向、极性、测试点可辨，丝印避开开窗。核对板框内外、重叠、孔槽和接插件。更新飞线并读全分页，跑启用规则的原生 DRC，核实际连通和网表差异。整板布完要有未布线为零、无未解错误、告警处置和独立回读证据。部分布线列剩余网及数量。投板另按 [制造](release.md) 核。
