# 目标验收表

本轮选题为 AI 辅助工程改版，作品形式为 Agent Skill。目标用户是需要审查原理图、调整布线并保护已验证区域的硬件工程师。可复现范围以本页逐项记录为准。

| 编号 | 需求 | 通过标准 | 测试输入 | 本次实测（见下方日志） |
|---|---|---|---|---|
| A1 | 原理图导线没有挂到有效导线组时能定位 | 用嘉立创官方校验器检出具体行与字段，换回完整导线组后复验 | 原生图页源码，正常与悬空两版 | A1.bad 识别第 5 行 lineGroup，A1.fixed 复验无错误和警告 |
| A2 | 只加宽指定电源线 | 指定的 VCC_3V3 顶层直线从 10 增至 16 mil，保留锁定地线和其余记录，原文件不变 | 原生 PCB 源码与明确改动要求 | A2.write 和 A2.read 均 exact=true，基线字节不变 |
| A3 | 拦截额外改动 | 即使原生格式合格，也能点出被误改的锁定 GND 线段 | 电源和地线同时被改的副本 | A3 第 7 行 GND 锁定，18 → 12 mil，拒绝 |
| A4 | 发现原理图与 PCB 共同错接 | 指出 D1.2 的预期与实际网名及修正位置 | [LED 对照](../examples/led/README.md) | A4 唯一共同偏差为 D1.2，应接 LED_A，图板均接 GND |
| A5 | 定位双面机械冲突 | 仅报 R1 与 H1_TOOL，保留 U1 和 C1 异面投影 | [外框对照](../examples/placement/README.md) | A5 仅 R1 与 H1_TOOL 相交 |
| A6 | 交叉核对应装清单、BOM 和坐标 | 三个位号与三项可比料号均匹配 | [装配输入](../examples/led/fitted.csv) | A6 比较 3 组，0 差异 |
| A7 | 估算加宽的收益 | 同长度、铜厚、电流和铜温下，压降从 22.80 降到 14.25 mV | [改版计算](../examples/native/README.md) | A7.before 和 A7.after 下降 37.5% |

验收聚焦设计源文件及改版差异。格式正确无法证明电路功能、载流安全、DRC 或可制造性。所有样例均为独立构造的教学数据，不提供投产结论。

## 如何复查

在仓库根目录执行 `python -B verify.py --cli`。7 个目标拆成 10 次调用，A1、A2、A7 各运行两次。A1.bad、A3、A4 和 A5 是故障样例，必须以退出码 1 报出指定对象。少报、误报、工具不可用均不能算通过。没有 CLI 时，`python -B verify.py` 仅检查 A4–A7 的 5 次调用。要运行所有无需客户端的案例，执行 `python -B verify.py --offline`，覆盖 A4–A7、A11、A13、A16–A18、A22、A24–A28、A30、A34–A39、A42–A51、A54 和 A55 的离线部分，以及 A57–A59、A61，共 108 次调用。见[离线实测](offline.json)。

逐条命令见[复验清单](commands.md)，原始字段与退出码见 [实测记录](run.json)，模型如何做出取舍见 [Codex 开发自测](model-run.md)。A1–A3 使用最小原生文件，A4–A6 为独立对照案例，A7 使用 A2 的几何参数。它们没有组成一块经过整板 DRC 的实物板。

## 扩展验收

`python -B verify.py --extended` 会启用官方 CLI，包含基础 10 次和扩展 164 次调用。[扩展实测 JSON](extended.json) 保存各次调用、退出码和结果，临时输出仅记录文件名。本次检查使用教学源文件，不涉及活动编辑器。下面的命令结果和[分步教程](../examples/native/README.md)可相互核对。

| 编号 | 验收目标 | 故障或边界输入 | 对照与实测结果 |
|---|---|---|---|
| A8 | 识别同组导线端点分离 | gap.esch2 的第 5、6 行相差 1 个原理图坐标单位 | 官方格式检查通过，组内检查报 2 块。base.esch2 的 3 段连成一块 |
| A9 | 拦截新增的异网线间距不足 | tight.epcb2 由 8 降至 5 mil，低于 6 mil | 拦截写入。base.epcb2 由 86 降至 83 mil，副本只有线宽变化 |
| A10 | 区分过孔层对与铜外缘 | vias.epcb2 的 GND 通孔由 9 降至 6 mil，排除 1 个内层埋孔 | 7 mil 规格拦截写入，6 mil 规格刚好达界，副本只有线宽变化 |
| A11 | 区分整网改名与拆并网 | [LED 网表对照](../examples/led/README.md) 中整网改名和 D1.2 误接地 | 改名候选 1 个，同网关系未变。错接时 LED_A 拆分、GND 合并，丢失 1 对、新增 2 对。两次均退出 1 |
| A12 | 精确延长一处导线端点并独立复核 | [修订单](../examples/native/repair.json) 指定 gap.esch2 第 5 行 endX 从 139 改到 140 | A12.write 与 A12.audit 均退出 0。组内问题从 1 处降到 0，原文件不变，副本与基准图页逐字节一致 |
| A13 | 在两个同网引脚间规划正交线，封路时停止 | [局部保留区](../examples/led/route.json) 与[封闭通道](../examples/led/blocked.json) | A13.route 退出 0，长度 32，4 弯。A13.check 确认 5 段、2 端点、0 错误。A13.blocked 退出 1，未写文件 |
| A14 | 重排原生单段导线并拦截错网 | [直线图页](../examples/native/straight.esch2) 与[修订单](../examples/native/reroute.json)，再将候选的 NET 属性改为 GND | A14.write 与 A14.audit 均退出 0。A14.wrong 格式有效且组内相连，逐字节复核退出 1，报告第 6 行 LED_A 变为 GND |
| A15 | 计算有限线端到独立贴片焊盘的净距 | [原生样例](../examples/native/pads.epcb2) 第 11 行顶层方盘，第 12 行底层圆盘 | A15.corner 按 8 mil 拦截，净距由 10 降至 7 mil。A15.equal 按 7 mil 生成副本，A15.audit 按 8 mil 拒绝该副本。底层盘排除 |
| A16 | 核对逻辑网络和每脚实体盘数 | [独立预期](../examples/led/expected-pads.csv)、原理图和三份模拟 PCB 器件快照 | A16.missing 六脚网名一致，J1.2 少一盘。A16.conflict 总数为 7，同号盘却接到 GND 和 LED_A。两者退出 1。A16.correct 六脚七盘均符合预期，退出 0 |
| A17 | 生成可复核的离线转板报告 | [混合问题快照](../examples/led/pads-mixed.json) 与错误原理图，终端只显示一条 | A17.report 退出 1。预期和实际各 7 个盘，D1.2、J1.2、R1.2 三处差异全部写入网页 |
| A18 | 跨工程或错板时拒绝给出匹配结论 | [原理图快照](../examples/led/schematic.json)及[另一块板](../examples/led/pads-other.json)，与正常快照的 7 条焊盘记录相同 | A18.foreign 和 A18.unknown 在严格模式下分别因 PCB 不符、来源未提供退出 2。A18.paired 确认关联并核对 6 脚 7 盘，退出 0。采集仅用模拟编辑器测试 |
| A19 | 根据供电与回流总压降决定能否生成副本 | [串联铜线](../examples/native/series.epcb2)、[对照板](../examples/native/series-wide.epcb2)和[同一份预算](../examples/native/budget.json) | A19.block 拦截 56.05 mV 的写入，A19.audit 只读拒绝相同改动，均退出 1。A19.allow 估算 44.65 mV，退出 0。均满足 6 mil 邻线要求 |
| A20 | 区分未拆段 T 形接触与两线中部交叉 | [端点接触](../examples/native/touch.esch2)与[中部交叉](../examples/native/cross.esch2)，组内均连通 | A20.touch 在 (60, 40) 报第 5、8 行 UNSPLIT_T，退出 1。A20.cross 仅记录同坐标的 CROSSING，退出 0。均只读 |
| A21 | 比较离散线宽，保留原目标的失败结论 | [电源线与 SENSE 过孔](../examples/native/widths.epcb2)和[原修订单](../examples/native/change.json) | A21.options 退出 1，11 mil 压降超限，15、16 mil 过孔净距不足，12、13、14 mil 满足输入条件。A21.boundary 使用独立的 14 mil 修订单生成副本，过孔净距恰为 7 mil，估算压降与比较结果一致 |
| A22 | 复核有意悬空及过期记录 | [LED 教学变体](../examples/led/README.md#11-三方空网也要有依据)的 J1.3 在三表都为空，旧版则完全没有该脚 | A22.blank 无依据退出 1，A22.declared 清单与空网相符退出 0，A22.missing 清单指向三表皆无的脚退出 1。均不修改输入 |
| A23 | 重排时绕开原图邻线，保持另一导线组不变 | [已有 GND 的图页](../examples/native/neighbor.esch2)与[原修订单](../examples/native/reroute.json) | A23.intercept 报第 8 行冲突，退出 2 且无写入。A23.write 和 A23.audit 经下方通道，长 36、4 弯。A23.contacts 检查 2 组 6 段，待复核接触和中部交叉均为 0。后三条退出 0 |
| A24 | 解压后仅用 Skill 目录复现三个离线样例 | [自检脚本](../jlceda-design/scripts/selftest.py)与[随包数据](../jlceda-design/assets/selftest/) | A24.install 退出 0。原理图绕线长 36、4 弯，转板核对定位 D1.2 共同错接，PCB 备选 12、13、14 mil。另由[隔离测试](../tests/test_selftest.py)验证缺件和异常数据会报错 |
| A25 | 从 .esch2 和修订单离线生成同尺度预览 | [已有 GND 的图页](../examples/native/neighbor.esch2)与[修订单](../examples/native/reroute.json) | A25.route-view 退出 0。原始长 20，拟改长 36，4 个折点、1 段可见邻线。与[仓库 SVG](images/preview-route.svg)逐字节一致，输入不变 |
| A26 | 离线标出走线圆头到矩形焊盘拐角的最短净距 | [独立贴片焊盘](../examples/native/pads.epcb2)与[加宽修订单](../examples/native/change.json) | A26.pad-view 退出 0，比较第 5、11 行，排除 1 个异层盘。净距从 10 降到 7 mil，低于 8 mil，尚未接触。与[仓库 SVG](images/preview-smd.svg)逐字节一致 |
| A27 | 识别图板共同存在的串口脚位互换 | [独立接口表](../jlceda-design/assets/selftest/uart-expected.csv)、[原理图](../jlceda-design/assets/selftest/uart-sch.json)和[焊盘](../jlceda-design/assets/selftest/uart-pads.json)教学快照 | A27.uart 退出 1，图板标识相符，6 脚中 4 脚符合预期。J2.2、J2.3 共两处偏差，[报告](images/uart-swap.png)提示一组互换 |
| A28 | 用单份导出区分单脚网、空网及大小写变体 | [LED 错接](../jlceda-design/assets/selftest/wrong.csv)、[串口分盘](../jlceda-design/assets/selftest/uart-case.json)及[正常网表](../examples/led/readback.enet) | A28.logical 定位 R1.2 独占 LED_A。A28.physical 将 7 盘归为 6 脚，识别两条单脚网及一组大小写变体。两次均退出 1，空网数为 0。A28.enet 为 3 网 6 脚，退出 0 |
| A29 | 分层复查 PCB 外层走线转角，分支另列 | [原始走线](../examples/native/bends.epcb2)和[对照走线](../examples/native/eased.epcb2) | 两份文件均通过格式校验。A29.bends 退出 1，分别定位顶层 5、6 行直角和底层 8、9 行锐角。A29.eased 退出 0，4 处内角均为 135°。两次均识别 1 处三路锁定分支，输入保持不变 |
| A30 | 规划同网测试点支线并复核 T 接 | [三脚输入](../jlceda-design/assets/selftest/tee.json)及[接线图](images/route-tee.svg) | A30.tee 在 (56, 46) 拆开主线，主线长 32、支线长 18。A30.check 查 3 脚、9 段，不存在中部交叉或断开的同名组。均退出 0，输入不变 |
| A31 | 让三脚支线避开图页已有地线，核实接点与末端 | [图页](../examples/native/tee-neighbor.esch2)和[修订单](../examples/native/tee-order.json) | A31.write、A31.audit 和 A31.contacts 均退出 0。第 11、12、17 行共用 (64, 46)，第 8 行 GND 不变。将支线端头移动一个单位后，A31.shift 退出 1，定位第 15 行 startY |
| A32 | 改一个 PCB 直角并复算过孔外环净距 | [局部 PCB](../examples/native/corner.epcb2)、[50 mil](../examples/native/cut-50.json)和[30 mil](../examples/native/cut-30.json)修订单 | A32.block 退出 1，第 9 行过孔净距 6.213203 mil，未写文件。A32.write 和 A32.audit 核实 30 mil 方案净距 20.355339 mil，锁定线和过孔保持不变。A32.bends 回读两处 135°，后三项均退出 0 |
| A33 | 比较倒角退距与独立贴片焊盘的净距 | [教学板](../examples/native/corner-pad.epcb2)、[对比图](images/corner-pad.svg) | A33.options 列出 15、20、25、29 mil 四档合格项。原目标 30 mil 距第 10 行焊盘仅 7.727922 mil，A33.options 与 A33.block 均退出 1。A33.write 与 A33.audit 核对 20 mil 方案净距 14.798990 mil、底层焊盘计数 1 和副本字节，均退出 0 |
| A34 | 识别 SPI 三个信号脚轮换并复核修正结果 | [接口表](../jlceda-design/assets/selftest/spi-expected.csv)、[报告截图](images/spi-cycle.png) | A34.endpoints 退出 0，10 脚构成 5 个网。A34.cycle 退出 1，图板共同偏差涉及 J3 的 2、3、4 脚，归入 1 组。A34.fixed 退出 0，同一接口表下 10 脚全部匹配，五份输入不变 |
| A35 | 预览同页邻线对 T 接的影响 | [同一份修订单](../examples/native/tee-order.json)、[三图对照](images/preview-tee.svg) | A35.tee-view 识别第 8 行冲突，接点由 (56, 46) 改至 (64, 46)，生成的 SVG 与发布图逐字节一致。A35.clear 换用无邻线的教学图页，接点不变。两项均退出 0，输入保持不变 |
| A36 | 在离线图中区分倒角后的焊盘与过孔净距问题 | [五档试算](images/preview-chamfer.svg)、[两块教学板](../examples/native/README.md#17-焊盘旁的倒角退多少) | A36.pad 定位第 10 行焊盘，30 mil 目标下净距 7.727922 mil。A36.via 定位第 9 行过孔，50 mil 目标下净距 6.213203 mil。两张图均成功生成，命令退出 0，目标均为 target_blocked，输入保持不变 |
| A37 | 检查多个脚只属于同一器件的网络 | [独立接口表](../jlceda-design/assets/selftest/usb-expected.csv)、[网表分组图](images/usb-peers.svg) | A37.basic 未发现单脚网，退出 0。A37.sch、A37.pcb 均只提示 J1 的 A6、B6。A37.trace 定位 ESD1.1 和 U1.05 共同偏差，以上三项退出 1。A37.fixed 复验 8 脚全部匹配，退出 0。五份输入不变 |
| A38 | 以完整逻辑脚分组核对指定接口 | [SPI 分组](../jlceda-design/assets/selftest/spi-links.csv)、[USB 分组](../jlceda-design/assets/selftest/usb-links.csv)、[图解](images/spi-links.svg) | A38.sch 与 A38.pcb 均退出 1，SPI 六脚损失 3 对、新增 3 对，另有 4 脚不在范围内。A38.pcb-fixed 复验 3 组匹配。A38.split 识别 D+ 拆分，损失 4 对，退出 1。A38.sch-fixed 复验 2 组匹配。两次修正样例均退出 0 |
| A39 | 生成接口分组报告 | [报告截图](images/links-report.png)及[复验步骤](../jlceda-design/references/checks.md#按接口分组生成离线报告) | A39.pcb 退出 1，终端不列样本时报告仍保留三组拆分和跨组同网记录。A39.fixed 退出 0，三组匹配。A39.sch 退出 1，USB-C 的 D+ 拆分，D− 完整。三个报告均由原样输入生成 |
| A40 | 转角正常时检查同层直线接触 | [教学 PCB](../examples/native/contacts.epcb2)、[对照](../examples/native/eased.epcb2)与[局部放大图](images/trace-contacts.svg) | A40.contacts 退出 1。转角无提示，顶层第 5、14 行异网交叉，另有同网 T 接和重叠各一对。A40.eased 退出 0，显式分支单列，跨层投影不计入接触 |
| A41 | 按实际线宽筛查铜边净距 | [平行线](../examples/native/spacing.epcb2)、[对照](../examples/native/spacing-ok.epcb2)与[图解](images/trace-spacing.svg) | A41.spacing 退出 1。第 5 行与第 7 至 10 行净距依次为 −1、0、5、6 mil。A41.spacing-ok 退出 0，4 对恰好达标，输入逐字节不变 |
| A42 | 逐线核对 I²C 并联上拉及容差 | [算例与限制](../jlceda-design/references/electrical.md) | SDA 两只上拉并联，低电平需灌 3.743 mA。SCL 的 4.7 kΩ 上升约 418 ns。二者退出 1。SCL 换为 2.2 kΩ 后两项都有余量，退出 0 |
| A43 | 干扰频率有范围时检查混叠 | [ADC 教学算例](../jlceda-design/references/sensitive.md#adc-读数里为什么有低频纹波) | A43.dc 的前两阶均可能落在目标频带。A43.outside 更换采样率后前两阶避开目标频带。A43.third 检出三次谐波落入 0–1000 Hz 的可能性 |
| A44 | ADC 通道切换与首样建立 | [参数与手算](../jlceda-design/references/sensitive.md#adc-切换通道后的首样误差) | A44.short 的 47.5 周期超出 0.5 LSB，虽有可行备选仍退出 1。A44.long 延长至 59.5 周期，A44.small 仅把阶跃缩至 1/8，两者均退出 0 |
| A45 | 一个逻辑脚对应多个不同盘号 | [独立映射](../jlceda-design/assets/selftest/usb-map.csv)、[图解](images/usb-pin-map.svg) | A45.swap 的两个原理图脚均正确，四个实体盘中 B6 和 B7 接反，退出 1。A45.ok 退出 0。两次均标明范围外各四个脚和盘 |
| A46 | 生成逐盘离线报告 | [报告截图](images/pin-map-report.png)、[复验说明](../jlceda-design/references/checks.md#逐盘离线报告) | A46.swap 退出 1，A46.ok 退出 0。两次均不显示终端差异样本，HTML 保留四个盘号。故障样例有两行焊盘错网，对照四行一致 |
| A47 | 区分线束接反与板端错网 | [线束定义](../jlceda-design/assets/selftest/harness.json)、[线序图](images/harness.svg) | A47.cross 仅线序异常，涉及 2 芯。A47.pcb 仅面板 2 个焊盘错网。两次均退出 1。A47.ok 四芯匹配，退出 0 |
| A48 | 复核固定片和同号屏蔽焊盘 | [声明](../jlceda-design/assets/selftest/harness-mounts.json)、[示意图](images/mounts.svg) | A48.unlisted 提示 MP 与 SH 未声明。A48.wrong 仅 shell-right 错网。两次均退出 1。A48.ok 退出 0。三次均为四芯匹配 |
| A49 | 串联电阻两端同网 | [独立预期](../jlceda-design/assets/selftest/clock-expected.csv)、[示意图](images/two-pin.svg) | A49.base 退出 0。A49.sch 和 A49.pcb 均定位 R7，A49.shared 定位 R7.2 和 U2.5，三次退出 1。A49.fixed 和 A49.paired 退出 0 |
| A50 | 直连差分对极性 | [脚序表](../jlceda-design/assets/selftest/pair.csv)、[图解](images/polarity.svg) | A50.both 图板同时反接、A50.pcb 仅 PCB 反接，两次均退出 1。A50.ok 四个端点匹配，退出 0 |
| A51 | 经串联器件的差分对 | [器件脚号表](../jlceda-design/assets/selftest/series.csv)、[图解](images/series.svg) | A51.cross 后段反接，A51.double 前后各反接一次，A51.bypass 两段共用 TX_P，三次均退出 1。A51.ok 八个端点符合定义，退出 0 |
| A52 | 同层差分走线长度差 | [端点与预算](../jlceda-design/assets/selftest/length.json)、[对照图](images/pair-length.svg) | A52.detour 的 P 线比 N 线长约 16.5685 mil，超过样例上限 10 mil，退出 1。A52.ok 两路均为 400 mil，退出 0。需要专业版 CLI |
| A53 | 差分对线长差与时延偏斜 | [范围和上限](../jlceda-design/assets/selftest/skew.json)、[三组对照](images/pair-skew.svg) | A53.equal 等长但偏斜超限，A53.long 偏斜合格但长度差超限，均退出 1。A53.both 长度差约 8.28 mil，最坏偏斜约 2.78 ps，退出 0。需要专业版 CLI |
| A54 | 逐脚约束直出距离 | [规划输入](../jlceda-design/assets/selftest/lead.json)、[原生修订单](../jlceda-design/assets/selftest/lead-order.json)、[图解](images/pin-lead.svg) | 离线规划与几何检查退出 0，直出受阻退出 1，不生成新文件。原生图页副本保留 GND，LED_A 两端各直出 4，写入、复审和接触检查均退出 0 |
| A55 | 比较测试点接线的备用主线 | [原始窗口](../jlceda-design/assets/selftest/tee-corner.json)、[允许重试](../jlceda-design/assets/selftest/tee-retry.json)、[修订单](../jlceda-design/assets/selftest/tee-retry-order.json)、[图解](images/tee-retry.svg) | 默认方案碰到拐角，退出 1 且不写文件。重试后在 (54, 44) 拆分直段，主线长 28、支线长 2，几何检查通过。副本保留 GND，回读 3 个叶端和 1 个三向接点，无组间接触。后五次退出 0 |
| A56 | 线到过孔外环的净距 | [不足](../jlceda-design/assets/selftest/via-near.epcb2)、[临界](../jlceda-design/assets/selftest/via-limit.epcb2)、[图解](images/via-spacing.svg) | 线对线检查退出 0。线对过孔检查发现第 5 行到第 8 行仅 8 mil，退出 1。临界样例 9 mil，退出 0。两份样例各排除 1 个内层埋孔，均不改输入 |
| A57 | 定位网名中的特殊字符并确认拆网 | [网表](../jlceda-design/assets/selftest/label-sch.json)、[焊盘](../jlceda-design/assets/selftest/label-pads.json)、[引脚表](../jlceda-design/assets/selftest/label-links.csv)、[修正网表](../jlceda-design/assets/selftest/label-fixed.json)、[图解](images/label-audit.svg) | 默认检查退出 0。原理图和 PCB 各有两组近似拼写，分组核对发现 2 个拆分和 8 对失去连接的逻辑脚，三次均退出 1。修正网表字符检查及分组复核均退出 0。四份输入保持不变 |
| A58 | 原理图与 PCB 外框间距 | [原理图](../jlceda-design/assets/selftest/gap-sheet.json)、[PCB](../jlceda-design/assets/selftest/gap-board.json)、[调整后](../jlceda-design/assets/selftest/gap-fixed.json)、[图解](images/placement-gaps.svg) | 默认无碰撞。图页最近距离 5 个坐标单位，分别用 6 和 5 验证不足与临界值。PCB 的 J1 左边距仅 1 mm，调整后物体间距、禁区间距与边距恰好达到 2、3、2 mm。五次依次退出 0、1、0、1、0，输入不变 |
| A59 | 导线与文字框留白 | [直连](../jlceda-design/assets/selftest/text-direct.json)、[文字框](../jlceda-design/assets/selftest/text-boxes.json)、[绕线输入](../jlceda-design/assets/selftest/lead.json)、[对照图](images/wire-text.svg) | 直连的接线几何通过。加入文字检查后定位 LED_NOTE 与第 1 段相交。保留两端，生成 5 段折线并复查，笔画边缘到文字框的最小距离恰好 25 mil。四次依次退出 0、1、0、0 |
| A60 | 同网过孔孔边间距与孔环 | [不足](../jlceda-design/assets/selftest/drill-near.epcb2)、[临界](../jlceda-design/assets/selftest/drill-limit.epcb2)、[含埋孔](../jlceda-design/assets/selftest/via-limit.epcb2)、[图解](images/via-drills.svg) | 线到孔环筛查通过。第 8、9 行同网孔边仅隔 7 mil，第 9 行孔环宽 4 mil。临界样例达到 8 和 5 mil。含埋孔时单列第 10 行并提示复查。依次退出 0、1、0、1，输入不变 |
| A61 | 两脚与三脚接线主动避让文字 | [两脚](../jlceda-design/assets/selftest/text-path.json)、[T 接](../jlceda-design/assets/selftest/text-path-tee.json)、[共用文字框](../jlceda-design/assets/selftest/text-path-boxes.json)、[图解](images/text-path.svg) | 直线穿过 LED_NOTE。加入文字框后，两脚方案 5 段，T 接 9 段，分支接入 (66, 46)。分别复查 10、18 个线段与文字框组合，最小留白均为 25 mil。依次退出 0、1、0、0、0、0 |

扩展样例独立于早期的模型自测和视频。工具通过不代表新增目标已在所有模型或实际工程上验证。
