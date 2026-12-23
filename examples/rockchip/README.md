# RK3566 与 RK3588 系列 · 先选边界，再试接口与层数

同一产品想同时接入以太网、SSD 和 USB 外设。先确认购买的是核心板还是裸 SoC，再看每条链路的资源能否同时使用。最后才为实际留在本板上的网络分配层。以下接口组合和布线长度用于教学，未生成量产工程。

## 1. 三种工程从哪里开画

| 对象 | 建议先画的页面 | 第一个可验证的决定 |
|---|---|---|
| RK3566 核心板底板 | 输入保护与模块供电、板对板连接器、调试与恢复、外部接口 | 内存已在模块上。先看模块有没有引出要求的 PHY、GPIO 参考电压及电源控制脚。可先试 6 层 |
| RK3566 裸芯片板 | PMIC 与独立调压、各 VCCIO 域、DDR 通道、启动存储和接口复用 | 把目标封装、内存、电源地过孔和最挤通道放在一起。对比 6 与 8 层，不把核心板底板层数当裸芯片依据 |
| RK3588 / RK3588S 裸芯片板 | 独立核芯片封装与球表，再画电源域、DDR、启动、PHY 与接口 | 可先比较 8 与 10 层。若外排净距已不足，先改扇出与孔工艺。加层不能改变现有球距 |

这只是候选起点。若项目采用经原厂验证的其他叠层，从其实际层表和工艺开始。

![6、8、10 层的信号、参考地与电源分配候选](../../docs/images/stack-options.png)

### RK3566 核心板案例

以 [Radxa CM3 硬件资料](https://docs.radxa.com/en/som/cm/cm3/download) 为例，先核具体版本、eMMC 与无线选装、三组连接器和底板供电。按 [CM3 手册 Rev 1.2](https://dl.radxa.com/cm3/docs/radxa_cm3_datasheet.pdf) 的 `+5V_INPUT` 与 `USB_5V_IN` 互斥要求，检查上游同时插入时能否避免两路并供。按该版要求为 GPIO_VREF 选择模块提供的相应参考。不能将底板 DC 插座的电压直接接到模块电源脚。

电源入口一路追到模块输入，另一路从 GPIO 追到对端上拉。结合 [CM3 v1.321 原理图](https://dl.radxa.com/cm3/docs/v1.321/radxa_cm3_v1.321_schematic.pdf) 和 [IO Board v1.35](https://dl.radxa.com/cm3/io_board/SCH_CM3_IO_V1.35_20240119.pdf) 核实际版本差异。查闪存电压选择、复位、串口和下载口是否会被其他设备占用。按对应芯片与引导程序验证无可启动镜像时的恢复路径。驱动加载后的 USB 功能不能证明空存储器也能恢复。

裸板则从 [ROCK 3C v1.4](https://dl.radxa.com/rock3/docs/hw/3c/v1400/radxa_rock_3c_v1400_schematic.pdf) 等同类资料中核对每颗实装器件和选件。不能只看框图标题推断内存代际，也不能把两个参考板的 PMIC 与电源时序拼在一起。具体设计要固定 DDR 颗粒、宽度、通道、PMIC 后缀和训练代码版本。

### RK3566 裸板能否同时放下三个接口

按 RK3566 Rev 1.0 的封装信息，FCCSP565L 有 0.65 和 0.40 mm 两种球距。先分区核焊盘、阻焊和出线。下面用两组**假设**盘径和同一组 0.075 mm 线宽、线距、线到盘间距做筛选，单位均为 mm。盘径和工艺值仅为推导示例，不可抄入封装库。所有命令从[项目首页目录](../../)运行。

```sh
python jlceda-design/scripts/calc.py escape --pitch 0.65 --land 0.32 --width 0.075 --clearance 0.075 --gap 0.075
python jlceda-design/scripts/calc.py escape --pitch 0.40 --land 0.22 --width 0.075 --clearance 0.075 --gap 0.075
```

一根线至少需 0.225 mm。两区盘间净宽分别为 0.33 和 0.18 mm，理论分别可过 **1 根、0 根**。在密区先看缺球、扇出方向与孔工艺，不能靠加两层解决相同的表层瓶颈。改用盘中孔时还需核填孔、盖镀、深径比与量产报价。

再看 ROCK 3C v1.4 原理图第 12 页的两组复用脚。用[两组 PHY](rk3566.csv) 和[并发需求](three-ports.csv) 模拟 PCIe 网卡、SATA 硬盘和 USB3 Host。

```sh
python jlceda-design/scripts/mux.py examples/rockchip/rk3566.csv examples/rockchip/three-ports.csv
```

预期退出 1。MULTI2 已被 PCIe 网卡占用，不能同时做 SATA2。改用 SATA1 又会与 MULTI1 的 USB3 Host 冲突。若板上有可用 RGMII，可评估外接以太网 PHY，先核 I/O 复用、PHY 供电、参考时钟和收发延迟，再调整资源表。使用核心板时还要先看该组信号是否实际引出。

## 2. 换成 RK3588 或 RK3588S

下面只对照 [RK3588 Rev 1.7](https://wiki.friendlyelec.com/wiki/images/9/95/Rockchip_RK3588_Datasheet_V1.7-20231117.pdf) 和 [RK3588S Rev 1.5](https://wiki.friendlyelec.com/wiki/images/8/8b/Rockchip_RK3588S_Datasheet_V1.5-20231110.pdf) 第 14 页的 **Combo PIPE PHY 子集**。`PIPE0`、`PIPE1`、`PIPE2` 是本例简写，不代表其他 USB PHY、PCIe 3.0 资源或完整控制器清单。

| 资源 | [RK3588 表](rk3588.csv) | [RK3588S 表](rk3588s.csv) |
|---|---|---|
| PIPE0 | PCIe 2.1 或 SATA | PCIe 2.1 或 SATA |
| PIPE1 | PCIe 2.1 或 SATA | 此表没有该资源 |
| PIPE2 | PCIe 2.1、SATA 或 USB 3.1 Gen1 | PCIe 2.1、SATA 或 USB 3.1 Gen1 |

从[项目首页目录](../../)逐条运行。`normal` 表示三个外设要同时工作。

```sh
python jlceda-design/scripts/mux.py examples/rockchip/rk3588.csv examples/rockchip/conflict.csv
```

[初始分配](conflict.csv) 让 SSD 与 USB HOST 同时占用 PIPE2，返回 `RESOURCE_BUSY`，退出 1。该问题改设备树中的节点名称或增加 PCB 层数都不能解决。

```sh
python jlceda-design/scripts/mux.py examples/rockchip/rk3588.csv examples/rockchip/candidate.csv
```

[候选方案](candidate.csv) 把 SSD 放到 PIPE1。表内冲突为 0，退出 0。继续核实际 SATA 控制器、参考钟、电源、设备树、接口引出和回流。此结论仅针对给定清单。USB3OTG_2 只提供 SuperSpeed，若 USB-A 同时要求 USB 2.0 兼容，还要分配 USB2 Host 资源并连接 D+/D−，核 VBUS 开关和过流。

```sh
python jlceda-design/scripts/mux.py examples/rockchip/rk3588s.csv examples/rockchip/candidate.csv
```

用 RK3588S 资源表再跑，返回 `UNKNOWN_RESOURCE`，退出 1。需重新分配接口、改变外设方案或采用不同芯片。不能假设同一 PCB 只改 BOM 就可替代。

复用一条通道时，只有存在受支持的物理复用、时序与软件切换方案，或确实是两个互斥装配版本，才可放进不同 `profile`。每个 profile 都要列全同时启用的占用。脚本不会解析 DTS、自动验证开关电路或补足未声明的资源。

## 3. 把模块内的时延算到载板里

看 [CM3588 核心板框图](https://wiki.friendlyelec.com/wiki/images/0/00/CM3588_2309_SCH.PDF) 与 [NAS 载板](https://wiki.friendlyelec.com/wiki/images/1/15/CM3588_NAS_SDK_2309_SCH.PDF)。DDR 在模块内，PCIe 等链路还要经过模块连接器。[模块延迟表](https://wiki.friendlyelec.com/wiki/images/8/81/CM3588_Net_PinDelay.pdf) 第 1 页中，CON3.22 的 TX0P 为 0.1761 ns，CON3.24 的 TX0N 为 0.1758 ns。换算为 176.1 和 175.8 ps。

假设载板两段分别为 35 和 35.2 mm，同为 6 ps/mm。仅计算已给出的两段路径。

```sh
python jlceda-design/scripts/calc.py delay --a 35,6 --fixed-a 176.1 --b 35.2,6 --fixed-b 175.8
```

P 支为 **386.1 ps**，N 支为 **387.0 ps**，已计路径的相对差值为 **0.9 ps**。模块内 P 比 N 慢 0.3 ps，底板上 P 比 N 快 1.2 ps，两个差值方向相反。不能把绝对值直接相加。

实际采用前核模块修订、参考端点、连接器、过孔、封装和耦合电容所含范围，避免遗漏或重复。此算例未给通道预算，不能判断 PCIe 合规性。

## 4. 6 层升 8 层或 10 层的判据

| 看到的瓶颈 | 先尝试什么 | 怎样验收 |
|---|---|---|
| 6 层内层信号跨电源岛 | 调走层或改层表，比较 8 层中双地夹一层的通道 | 在重铺实铜上逐段检查参考、过孔回流及最大偏斜 |
| 8 层有路可走，但大电流电源分配拥挤 | 比较双电源层的 10 层方案与局部供电位置调整 | 用实际成品铜、过孔和入口铜颈核最坏压降与温升 |
| 扇出卡在顶层焊盘间 | 检查可制造盘形、狗骨、盘中孔、HDI 或换封装 | 连同电源球、回流孔和反焊盘验证，不按层数推断 |
| 已到 10 层仍缺独立信号通道 | 区分参考面与信号层数量，调换接口方向或重分层 | 核全部要求同时成立时的覆盖范围、制造和成本 |

继续查 [层分配](../../jlceda-design/references/layers.md)、[瑞芯微](../../jlceda-design/references/rockchip.md) 与 [DDR](../../jlceda-design/references/ddr.md)。
