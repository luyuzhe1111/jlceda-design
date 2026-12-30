# 嘉立创 EDA 专业版 · 原理图与 PCB 设计技能

**`$jlceda-design`** 帮助 AI 在嘉立创 EDA 专业版（EasyEDA Pro）中设计、续画和审查电路。从原理图、供电和布局布线到 FPGA、RK3566、RK3588 系列与多层高速板，按任务读取专题。多数示例仅依赖 Python 标准库。原生改版实测另需嘉立创专业版 CLI。

[安装与排错](docs/getting-started.md) · [使用示例](docs/working-with-ai.md) · [技能入口](jlceda-design/SKILL.md) · [资料章节对照](docs/coverage.md) · [来源与许可](jlceda-design/SOURCES.md)

## 一条命令离线试用

下载完整仓库或解压 Skill 安装包。在能看到 `jlceda-design` 文件夹的目录运行，需 Python 3.9+。

```sh
python -B jlceda-design/scripts/selftest.py
```

预期 **PASS 3/3**。自检重排一根原理图导线，找出图板共同错接的 D1.2，再比较六档 PCB 线宽。它只读随包教学数据，无需登录或打开工程。[安装到 Codex 与失败排查](docs/getting-started.md#解压后先试跑)

## 参赛项目 · AI 辅助工程改版

**#嘉立创EDA AI生态热身赛**　AI Agent 赛道 · Agent Skill

硬件工程师要求加宽一条电源线。如何确认锁定的地线保持原样，附近过孔仍有足够净距？这个 Skill 让模型按修订单定位对象，用嘉立创官方 CLI 校验源文件，再核对实际改动与邻近铜的间距。

[目标验收表](docs/acceptance.md) · [原生文件与计算过程](examples/native/README.md) · [模型运行记录](docs/model-run.md) · [基础日志](docs/run.json) · [扩展日志](docs/extended.json)

![电源线拟从 10 mil 加宽到 16 mil，到过孔外环的净距从 9 mil 降至 6 mil，低于本例要求的 7 mil](docs/images/preview-via.svg)

示例中，电源线从 10 加宽到 16 mil 后，压降降低了，离 GND 过孔却只剩 6 mil，低于本例要求的 7 mil。以下命令能离线生成这张对照图。绘图成功仅表示预览已生成。

```sh
python jlceda-design/scripts/preview.py via examples/native/vias.epcb2 examples/native/change.json local-preview-via.svg --minimum-mil 7
```

[原理图端点对照](docs/images/preview-wire.svg) · [异网邻线对照](docs/images/preview-line.svg) · [生成命令与范围](examples/native/README.md)

### 按工程问题选择演示

| 工程问题 | 观察结果 | 复现 |
|---|---|---|
| 能让接线主动绕开标注吗？ | 给出同页文字框，两脚接线和三脚 T 接都能避让。用同一份外框复测笔画到文字的距离 | [两种接法](docs/images/text-path.svg) · [复验步骤](jlceda-design/references/checks.md#规划时直接避让文字框) |
| 同网过孔靠得很近，怎样检查钻孔余量？ | 走线到过孔外环的净距合格，两个 GND 孔的孔边间距和右侧孔环仍各差 1 mil | [孔距对照](docs/images/via-drills.svg) · [复验步骤](jlceda-design/references/layout.md#检查过孔的孔边间距和孔环宽度) |
| 导线两头接对了，为什么注释还看不清？ | 找出穿过文字框的线段。保留两个端点重新规划，按笔画边缘复核 25 mil 留白 | [改线对照](docs/images/wire-text.svg) · [复验步骤](jlceda-design/references/checks.md#检查导线与文字的留白) |
| 原理图和 PCB 外框没有重叠，空间就够了吗？ | 算出符号到标签的最近距离，核对连接器到板边、器件和工具禁区的间距 | [两组示意](docs/images/placement-gaps.svg) · [复验步骤](jlceda-design/references/checks.md#测量外框间距与边距) |
| 网名看起来一样，为什么还是断网？ | 每个网都有两个脚。定位零宽空格和全角下划线，再按独立引脚表复核两组拆网 | [对照图](docs/images/label-audit.svg) · [网名复查](jlceda-design/references/checks.md#检查网名中的特殊字符) |
| 走线之间合格，过孔外环还差多少？ | 线对线检查通过后，另查顶层电源线到地过孔的净距。比较 8 和 9 mil，并排除只连内层的埋孔 | [同尺度对照](docs/images/via-spacing.svg) · [复验步骤](jlceda-design/references/layout.md#检查外层走线到过孔外环的净距) |
| 测试点正对主线拐角，怎么接？ | 保持三个引脚和出线方向不变，比较备用主线，把拐角前移一格，留出垂直接入的直段 | [接线对照](docs/images/tee-retry.svg) · [复验步骤](jlceda-design/references/checks.md#比较三脚接线的备用主线) |
| 密集引脚旁怎样留出一段直线再拐弯？ | 给 R1.2 和 D1.2 各留两个栅格，保留原端点并绕开已有地线，另存 .esch2 副本 | [直出距离对照](docs/images/pin-lead.svg) · [复验步骤](jlceda-design/references/checks.md#按引脚预留直出距离) |
| 规划的原理图导线碰到地线怎么办？ | 从下方绕行，保留两个端点和原有 GND | [原线与新路线](docs/images/preview-route.svg) · [离线生成](examples/native/README.md#13-改线前预览规划窗口) · [生成副本](examples/native/README.md#12-绕开图页上的已有导线) |
| 测试点支线被地线挡住怎么办？ | 读入图页后改从右侧接入，另存 .esch2 副本，复验会定位偏移的支线末端 | [离线对照](docs/images/preview-tee.svg) · [副本回读](docs/images/native-tee.svg) · [生成与复验](examples/native/README.md#15-把三脚-t-接写入图页副本) |
| 加一个测试点，怎样保证支线接到主线？ | 避开文字与保留区，主线在 (56, 46) 拆段，三条折线共端点 | [接线图](docs/images/route-tee.svg) · [离线复现](examples/led/README.md#12-为-led-增加测试点) |
| 如何区分 T 形接触与十字交叉？ | 端点停在线段中部时提示复核，两线中部相交只记位置 | [对照图](docs/images/wire-contacts.svg) · [命令](examples/native/README.md#10-端点接触与中部交叉) |
| 工程改了网名，还能单独核对 SPI 的三组引脚吗？ | 按连接关系核对 6 脚，发现 3 对应同网却分开、3 对应分开却同网。修正后 3 组均匹配 | [连接对照图](docs/images/spi-links.svg) · [报告截图](docs/images/links-report.png) · [离线生成](jlceda-design/references/checks.md#按接口分组生成离线报告) |
| 两路走线等长，为什么还可能超过偏斜预算？ | 同时核对长度差与附加延迟，三份 PCB 中只有第三份满足两项教学预算 | [三组对照](docs/images/pair-skew.svg) · [复验命令](jlceda-design/references/speed.md#线长差与时延偏斜一起检查) |
| 两路线的端点间距一样，实际走线就等长吗？ | 从 .epcb2 逐段量取，找出 D0_P 绕行多出的 16.57 mil，再用相同端点复核 | [走线对照](docs/images/pair-length.svg) · [复验命令](jlceda-design/references/speed.md#从原生走线核对差分线长差) |
| 差分对经过耦合电容，收发端极性一致就够了吗？ | 分段核对 C7、C8，找出前后各反接一次或电容两端同网的情况 | [分段图解](docs/images/series.svg) · [复验步骤](jlceda-design/references/checks.md#差分对经过串联器件) |
| 差分对 P 和 N 都有网名，收发脚就接对了吗？ | 按独立脚序检查 D0，区分图板同时反接、仅 PCB 反接和两端同极性直连 | [极性图解](docs/images/polarity.svg) · [复验步骤](jlceda-design/references/checks.md#直连差分对极性) |
| 原理图和 PCB 一致，串联电阻为什么仍可能被旁路？ | 按位号查出 R7 两脚都接 SPI_CLK，再用独立定义定位 R7.2 和 U2.5 | [时钟网络图](docs/images/two-pin.svg) · [离线复验](jlceda-design/references/checks.md#两脚器件两端同网) |
| 四芯都接对了，屏蔽壳还有风险吗？ | J2 两个同号屏蔽焊盘中，右侧被分配到 GND，设计要求是 CHASSIS。另一个仅在封装上的固定片按空网核对 | [逐盘图解](docs/images/mounts.svg) · [离线复验](jlceda-design/references/checks.md#连接器固定脚与屏蔽脚) |
| 主板和面板各自接线正确，串口为何不通？ | 用独立导通记录查出 TX 接到 TX，再用同一份接口定义区分面板 PCB 错网 | [线序对照](docs/images/harness.svg) · [双板线束逐芯核对](jlceda-design/references/checks.md#双板线束逐芯核对) |
| 原理图两个数据脚，封装四个触点，怎么查接反？ | 用独立映射表核对 J1，四个焊盘都在，B6 和 B7 的网名却互换了 | [逐盘对照](docs/images/usb-pin-map.svg) · [报告截图](docs/images/pin-map-report.png) · [离线复验](jlceda-design/references/checks.md#逐盘离线报告) |
| USB-C 的 D+ 有两个脚，为什么还没接到控制器？ | A6、B6 只在 J1 上同网。独立接口表指出 ESD1.1 和 U1.05 的网名多了一个下划线 | [前后对照](docs/images/usb-peers.svg) · [离线复验](jlceda-design/references/checks.md#查找只涉及一个位号的多脚网) |
| 手上只有一份网表，能先查什么？ | J2.2 有两个实体盘，却只有一个逻辑脚。U1.5 的网名与它相差一个字母的大小写 | [单脚网与网名复查](jlceda-design/references/checks.md#用单份网表查找缺少对端的网络) |
| SPI 每个网都有两个端点，线序就一定对吗？ | 三方核对发现 J3 的时钟和两根数据线轮换。修正快照中 10 脚全部匹配 | [报告截图](docs/images/spi-cycle.png) · [三步复验](jlceda-design/references/checks.md#排查-spi-接口的多脚轮换) |
| 图板一致，串口为什么还可能收不到数据？ | J2 的 2、3 脚与独立接口定义相反。两处偏差归为一组，保留每脚的焊盘证据 | [报告截图](docs/images/uart-swap.png) · [离线复现](jlceda-design/references/checks.md#排查同一器件上的两脚互换) |
| 原理图和 PCB 都把同一脚留空，算合格吗？ | 核对独立悬空清单，识别缺少依据和旧版缺脚 | [教学变体](examples/led/README.md#11-三方空网也要有依据) |
| 邻线净距合格后，供电压降够低吗？ | 两块板的邻线净距都是 83 mil，回路压降分别为 56.05 和 44.65 mV，只有后者符合 50 mV 预算 | [对照实验](examples/native/README.md#9-把回流也算进压降) |
| 过孔净距够了，焊盘也安全吗？ | 先比较五档退距。30 mil 时距地焊盘只有 7.73 mil，20 mil 时为 14.80 mil | [五档试算](docs/images/preview-chamfer.svg) · [几何图](docs/images/corner-pad.svg) · [试算并复验](examples/native/README.md#17-焊盘旁的倒角退多少) |
| 直角改为两次 45° 转向，退多少合适？ | 同一过孔旁各退 50 mil 时净距不足，各退 30 mil 时生成可复验的 PCB 副本 | [同尺度图](docs/images/corner.svg) · [生成与复验](examples/native/README.md#16-倒角后还能避开过孔吗) |
| ADC 切换通道后，第一个读数为什么偏高？ | 同一分压器，采集时间从 47.5 增到 59.5 周期，估算残余从 2.025 降到 0.296 LSB | [原理图与误差对照](docs/images/adc-settle.svg) · [复验](jlceda-design/references/sensitive.md#adc-切换通道后的首样误差) |
| Buck 在 400 kHz 附近开关，ADC 为什么看到低频？ | 比较两档采样率，定位三次谐波折入 0–1 kHz 的可能性 | [计算和板端排查](jlceda-design/references/sensitive.md#adc-读数里为什么有低频纹波) |
| 加了扩展板，I²C 为什么反而读不到？ | SDA 并联上拉过强，SCL 上升过慢。分开计算并定位板端测点 | [上拉阻值图](docs/images/i2c.svg) · [实例和命令](jlceda-design/references/electrical.md) |
| 两条平行走线为什么会短路？ | 把线宽算进去，区分铜边相叠、相切、间隙不足和恰好达标 | [四种间距](docs/images/trace-spacing.svg) · [复验](examples/native/README.md#19-中心线分离时检查铜边净距) |
| 转角都正常，还可能短路吗？ | 顶层电源与地相交，按网名、行号和坐标定位，单独列出同网 T 接和重叠 | [局部放大图](docs/images/trace-contacts.svg) · [复验](examples/native/README.md#18-转角正常时检查异网交叉) |
| 同一位置的顶层和底层转角会混在一起吗？ | 按层和网名独立识别直角、锐角。三条线共端点的分支单列 | [转角图解](docs/images/trace-bends.svg) · [原生文件复验](examples/native/README.md#14-分层检查走线转角) |
| 线端离焊盘拐角还有多远？ | 加宽后 10 mil 净距降到 7 mil，低于本例的 8 mil 要求 | [同尺度预览](docs/images/preview-smd.svg) · [生成与核算](examples/native/README.md#8-线端和焊盘拐角) |
| 原目标 16 mil 太宽，还能选哪几档？ | 12、13、14 mil 同时满足示例压降和净距要求，原修订单不变 | [六档对照图](docs/images/width-options.svg) · [命令](examples/native/README.md#11-线宽选择与余量) |

### 完整仓库验收

下载完整仓库后，在本 README 所在目录打开终端。准备 Python 3.9+ 即可体验原理图接线、图板核对、PCB 禁布区和压降计算。

```sh
python -B verify.py --offline
```

预期 **PASS 108/108**。验收器会核对每次退出码及关键字段。故障案例要准确报出预置问题才算通过。打开[离线日志](docs/offline.json)或[逐项复验命令](docs/commands.md)查看证据。

| 想验证什么 | 运行命令 | 预期结果 |
|---|---|---|
| 快速检查 4 个基础目标 | `python -B verify.py` | PASS 5/5 |
| 复现原演示视频，含官方校验 | `python -B verify.py --cli` | PASS 10/10 |
| 运行全部 61 个目标，含官方校验 | `python -B verify.py --extended` | PASS 174/174 |

后两项需安装[嘉立创 EDA 专业版](https://pro.lceda.cn/)，将 `lceda-pro` 或 `easyeda-pro` 所在目录加入 PATH。用 `lceda-pro format validate --help` 检查支持情况。验收只用教学输入，无需打开私人项目。可追加 `--report local-review.json` 另存日志。

安装到 Codex 时，复制整个 [jlceda-design](jlceda-design/) 至项目的 `.agents/skills/`，在新会话中调用 `$jlceda-design`。[查看安装步骤](docs/getting-started.md) · [试用模型任务](docs/model-run.md)

### 生成第一份审查报告

```sh
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/wrong.csv examples/led/pads-mixed.json --physical --html local-review.html
```

本例故意放入 3 处差异，因此命令返回 1。用浏览器打开 `local-review.html`，搜索 `J1.2`，看看为什么焊盘总数相同仍会漏盘。报告可离线筛选、打印，无需模型账号。重复运行请换新文件名。[复现三处问题](examples/led/README.md#9-生成可筛选的离线报告) · [报告截图](docs/images/handoff-report.png)

## 用两条命令试出一个错接

![逐脚比对示例。3.3 V 指示灯两份网表的脚数和网络总数相同，D1 的 2 脚却被误接地](docs/images/led-check.png)

在包含本 README 和 `jlceda-design/` 的目录打开终端。使用 Python 3.9 或更新版本，无需安装 EDA、联网或提供工程。

```sh
python jlceda-design/scripts/check.py nets examples/led/expected.csv examples/led/readback.enet
python jlceda-design/scripts/check.py nets examples/led/expected.csv examples/led/wrong.csv
```

两份输入都有 6 个引脚、3 个网络。第一次返回 `match=true`，第二次应以 **退出码 1** 报出一个差异。

```json
{"ref":"D1","pin":"2","expected":"LED_A","actual":"GND"}
```

第二份数据故意把发光二极管阳极接到了地。只比较总数会漏掉这个问题。[完整 LED 教程](examples/led/README.md) 还会核对正交接线、BOM、贴片坐标与工程应装清单。

**转板时，图板一致也可能接错。** [三方核对示例](examples/led/README.md#5-检查原理图和-pcb-共同接错的脚) 用独立预期检查原理图和 PCB，可区分哪一侧偏离预期，也能发现双方都漏掉的预期引脚。若三份输入都把同一脚留空，可用 [NC 清单对照](examples/led/README.md#11-三方空网也要有依据) 检查是否有悬空依据，以及旧版声明是否仍然适用。

## 可以用它做什么

| 任务 | 重点 | 可得到的结果 |
|---|---|---|
| 新设计与改版 | 输入、负载、接口、成本与机械要求，确认哪些条件不限 | [项目规则](jlceda-design/assets/pcb-rules.md)、选型依据、改动范围 |
| 原理图 | 功能分区、真实引脚端点、封装映射、供电和复位、可读性 | 逐针预期表、网表差异、图面与原生检查记录 |
| PCB 布局布线 | 固定件、关键闭环、同时出线能力、走线工整、重铺与回流 | 局部试排和修改、实铜核查、剩余飞线和 DRC |
| 多层与 HDI | 板厂叠层、BGA 逃逸、盲埋孔层对、反焊盘、背钻 | 候选层表、通道计算、孔结构与制造待核项 |
| FPGA | 配置、时钟、供电、Bank、存储器 IP、收发器和约束 | 对比规划、工具生效的 I/O、Bank 供电和板网，定位换脚与漏项 |
| RK3566 / RK3588 / RK3588S | 裸芯片或核心板、PMIC、启动、I/O 电压域、PHY 并发 | 资源分配、互斥冲突、恢复路径与设备树核查清单 |
| DDR 与 LPDDR | 控制器、颗粒、通道、字节组、时钟和训练 | 逐位映射、读写两方向时序预算与上板排错顺序 |
| 电源与大电流 | 输入极值、同时负载、开关回路、铜颈、热与绝缘 | 损耗和压降预算、测点及待验证工况 |
| 高速与敏感电路 | USB、DDR、PCIe、时钟、射频与精密模拟 | 分段时延、参考面与回流检查、待仿真项目 |
| 制板、贴装与首板 | 同版制造文件、焊膏和孔、方向、空片启动、替料回归 | 制板和贴装复查、首板测试计划、未闭合问题 |

**能力边界**　离线脚本直接执行表格核对、外框与接线几何检查和简化计算。现场绘图由 AI 根据用户授权、客户端版本和项目数据调用官方接口完成。本仓库没有自带通用自动布线器、场求解器或 SPICE 引擎。只读审查不会主动把用户工程改成新版本。

## 在 Codex 里使用

将完整的 [`jlceda-design/`](jlceda-design/) 放入个人技能目录或项目的 `.agents/skills/`，确保最终路径为 `…/skills/jlceda-design/SKILL.md`。不要只复制入口文件。新开一次会话后明确调用 `$jlceda-design`。详细复制命令和客户端连接步骤见 [安装与第一次运行](docs/getting-started.md)。

> $jlceda-design 只检查原理图。重点检查上电、首次烧录、掉电反灌和接口方向。每个问题给出位号、引脚、网络、依据和最小修正，不要修改工程。

> $jlceda-design 继续现有 8 层 PCB，保留连接器位置和已调通的差分对。先验证最密的 BGA 区域能否同时出线，再完成剩余网络。报告实际改动和没验证的部分。

[更多可复制的任务说明](docs/working-with-ai.md) 包括只美化图纸、从零选型、FPGA 换脚、RK 底板、裸芯片板、层数比较和投板前检查。

### 项目里的“规则不限”怎么处理

- **明确不限**　用户允许自行选择尺寸或成本时，由实际器件、外壳配合、散热与加工条件决定。
- **尚未给出**　影响安全、架构、固定接口或制造的未知项需要核实，普通可逆决定可先用标明的假设推进。
- **已有硬约束**　器件、接口、法规和板厂窗口必须同时满足。没有交集时给出冲突对象和可选修改，不通过放松规则消除报错。
- **工整偏好**　短直、少绕折和排列一致可用于选择合格方案。时序补偿、回流孔、载流铜和绝缘优先。

可将 [项目规则模板](jlceda-design/assets/pcb-rules.md) 与 [检查和续做记录](jlceda-design/assets/review.md) 放进自己的工程。模板中的低速板参数只供初排。

## 6、8、10 层板怎么选

![三种层分配候选，图中标明信号层、参考地与电源层](docs/images/stack-options.png)

上图是用途分配示例。配合[三种嘉立创叠层实例](jlceda-design/references/layers.md)看实际层距，先试最密球阵、一个完整内存字节组和最窄电源入口。在图中的 8 层与 10 层方案里，信号层都是四层。增加两层能改善参考面与电源分配，焊盘之间的空间仍由盘径和工艺决定。

例如做 RK3566 底板，先查模块引出了哪些信号。改成裸芯片板后，还要解决混合球距、DDR 和供电。RK3588 与 RK3588S 需分别核球表和共享的高速接口。详见 [RK 板级实例](examples/rockchip/README.md)。

## 七个可以复现的案例

| 案例 | 可动手验证的内容 | 教学重点 |
|---|---|---|
| [原生文件增量改版](examples/native/README.md) | 失效导线组、加宽指定电源线、保护锁定线和复算压降 | 官方格式校验通过后仍能发现误改 |
| [原理图排版与 PCB 摆件](examples/placement/README.md) | 图解标签压字、标题栏冲突与双面禁布区 | 分辨同面碰撞、异面投影和工具空间，试移后复查 |
| [3.3 V 指示灯](examples/led/README.md) | 正常与异常网表、接线方案、装配核对 | 同样是 6 个脚、3 个网，仍能定位一个错接 |
| [十层 BGA 高速板](examples/high-density/README.md) | 9 条命令复算盘间根数、两条路径延迟及 3 A 回路 | 42 mm 等长仍相差 3 ps，改变铜颈会消耗压降余量 |
| [24 V 转 5 V / 3 A 降压板](examples/buck/README.md) | 推算输入电流、电感纹波、压降和器件余量 | 名义电感通过初算，偏置后的有效电感可能不满足目标 |
| [FPGA 差分换脚](examples/fpga/README.md) | 对照两版有效 I/O，复查 Bank 供电和对端 | 两次都是 5 个端口，换脚后能追到相反极性的板网和连接器脚 |
| [RK3566 / RK3588 / RK3588S](examples/rockchip/README.md) | 在混合球距试出线，检查网卡、SSD、USB 能否并用，算模块与底板总时延 | 同一分配在 RK3588 表内无冲突，换成 RK3588S 就缺 PIPE1 |

![两个焊盘之间只有 0.40 mm。按 0.10 mm 线宽和净距布两根线需要 0.50 mm](docs/images/bga-gap.png)

排版与摆件、LED、BGA、电源和 FPGA 案例采用教学数据。RK 案例引用公开芯片资料、板卡图纸及模块延迟表，接口组合、盘径和底板走线均为教学假设。示例结果只覆盖所列输入。

## 工具速查

| 脚本 | 命令 | 实际检查范围 |
|---|---|---|
| [selftest.py](jlceda-design/scripts/selftest.py) | 无参数或 `--json` | 检查安装文件，在内存中复现三个独立教学案例 |
| [preview.py](jlceda-design/scripts/preview.py) | `wire`、`route`、`tee`、`line`、`via`、`smd`、`chamfer` | 离线生成 SVG，比较端点、原线、绕行和 T 接方案，或比较加宽与倒角后的邻线、过孔和独立贴片焊盘净距 |
| [native.py](jlceda-design/scripts/native.py) | `validate`、`wire-groups`、`repair-wire`、`audit-wire`、`reroute-wire`、`audit-route`、`bends`、`spacing`、`via-spacing`、`via-drills`、`pair-length`、`chamfer-options`、`chamfer`、`audit-chamfer`、`audit`、`widen`、`width-options` | 官方 CLI 校验、图页组内端点与同页导线接触检查、端点修复、同页避障与三脚 T 接副本、PCB 转角、差分线长差与时延偏斜、中心线接触与铜边净距复查、局部倒角及单线改版差异、新副本与可选的异网直线、过孔外环、独立贴片焊盘净距预检，供电和回流路径压降估算与线宽比较 |
| [route.py](jlceda-design/scripts/route.py) | `route.json plan.json` | 单页两脚正交避障，可逐脚设置直出距离，另可用 `--tee` 规划三脚 T 接，两种接法均可加 `--text-boxes` 避让文字，输出 JSON 供复核 |
| [check.py](jlceda-design/scripts/check.py) | `bounds`、`wires`、`endpoints`、`links`、`nets`、`topology`、`handoff`、`pin-map`、`polarity`、`harness`、`assembly` | 外框间距、边距与禁区、导线与文字留白、接线端点、单网对端、两脚同网与接口分组、逐脚网名、改名与拆并网分析、图板三方核对、异号焊盘映射、直连与串联差分对极性、双板线束与连接器固定脚、悬空清单、实体盘数量、离线 HTML 报告、BOM 与坐标 |
| [calc.py](jlceda-design/scripts/calc.py) | `escape`、`delay`、`copper`、`i2c`、`alias-band`、`adc-settle` | ADC 首样建立与混叠频带、I²C 并联上拉和上升时间、等径焊盘之间可过线数的几何上界、两路径分段时延、串联铜线直流损耗 |
| [fpga.py](jlceda-design/scripts/fpga.py) | `plan fitted rails board --ref U1` | 按端口核球位、Bank、标准、供电表与板网，列未覆盖球位。输入须从独立来源整理 |
| [mux.py](jlceda-design/scripts/mux.py) | `inventory allocation` | 按同时工作组合核对独占资源、模式及重复占用。可用于 PHY、复用脚或功能互斥 |
| [eda.py](jlceda-design/scripts/eda.py) | `doctor`、`api`、`probe`、`stack`、`enet`、`pads` | 客户端诊断、API 签名、严格 DRC、PCB 全分页飞线。`stack` 核对铜层数，`enet` 和 `pads` 分别只读采集原理图网络与 PCB 焊盘，供[图板身份核对](examples/led/README.md#10-引脚全对也可能选错板) |

```sh
python jlceda-design/scripts/check.py wires examples/led/plan.json
python jlceda-design/scripts/calc.py escape --pitch 0.8 --land 0.4 --width 0.1 --clearance 0.1 --gap 0.1
```

`check.py`、`fpga.py`、`mux.py` 退出码 `0` 表示所比较项目未见差异或冲突，`1` 表示发现问题，`2` 表示输入或运行错误。默认仅显示少量样例。加 `--limit 0` 只看统计，`--report 文件名.json` 可把明细另存为新文件。计算器不自动判定合格。真实板上的铜连通、回流、温升、信号完整性与电气安全仍需相应证据。

## 专题索引与上下文开销

AI 先读取短入口，再按当前工作选择所需专题。阅读教程和样例无需在每次设计时加载。

| 阶段 | 按需阅读 |
|---|---|
| 准备 | [需求和选型](jlceda-design/references/intent.md) · [官方 CLI](jlceda-design/references/cli.md) · [改版与复验](jlceda-design/references/revision.md) |
| 设计 | [原理图](jlceda-design/references/schematic.md) · [PCB](jlceda-design/references/layout.md) · [多层与 HDI](jlceda-design/references/stackup.md) |
| 复杂主板 | [6 / 8 / 10 层](jlceda-design/references/layers.md) · [瑞芯微](jlceda-design/references/rockchip.md) · [DDR / LPDDR](jlceda-design/references/ddr.md) |
| 可编程逻辑 | [FPGA 设计](jlceda-design/references/fpga.md) · [端口与板网四表核对](jlceda-design/references/fpga-check.md) |
| 专项 | [电源](jlceda-design/references/power.md) · [高速](jlceda-design/references/speed.md) · [敏感电路](jlceda-design/references/sensitive.md) |
| 验证 | [离线核查](jlceda-design/references/checks.md) · [制造与贴装](jlceda-design/references/release.md) · [首板与回归](jlceda-design/references/bringup.md) |

按 `o200k_base` 对 UTF-8 文本分别计数再相加，入口约 **868 tokens**。入口加原理图专题约 2,080，入口加 PCB 专题约 2,181。实际调用另计工程数据、工具响应、其他专题及模型输出。只要相关输入没变，可复用原有证据，变动影响全局时扩大复核。

## 验证与贡献

从本页所在目录执行。Python 测试只用标准库，JavaScript 测试使用 Node.js 18+ 内置测试运行器。

```sh
python -B -m unittest discover -s tests -p "test_*.py"
node --test tests/test_probe.cjs
```

离线测试覆盖错网、几何、装配、计算边界、FPGA 换脚、RK 资源冲突、CLI 异常、会话身份和飞线分页。开发时在嘉立创专业版 4.1.128 上验证过连接诊断和接口文档查询。编辑器探针使用模拟对象测试。未用本包完成真实 FPGA 综合实现、RK 实板上电或从空白建图到投产的全流程验证。

欢迎提交可复现的故障、匿名最小样例和带出处的设计规则。详见 [贡献与验证](CONTRIBUTING.md)。

## 来源与许可

本项目为独立整理的中文技能，面向嘉立创专业版用户。设计资料的保留范围见 [2026 年 11 月版章节对照](docs/coverage.md)。外部技能、官方技术资料、代码归属及许可见 [SOURCES.md](jlceda-design/SOURCES.md)。

`scripts/vendor/` 中的两个第三方检查器保留 [MIT 许可](jlceda-design/scripts/vendor/LICENSE)。第三方许可仅覆盖对应材料。当前仓库未对其他新增内容统一授予开源许可。
