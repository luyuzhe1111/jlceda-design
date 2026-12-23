# 嘉立创 EDA 专业版 · 原理图与 PCB 设计技能

**`$jlceda-design`** 帮助 AI 在嘉立创 EDA 专业版（EasyEDA Pro）中设计、续画和审查电路。从原理图、供电和布局布线到 FPGA、RK3566、RK3588 系列与多层高速板，按任务读取专题。离线示例仅依赖 Python 标准库。

[安装与排错](docs/getting-started.md) · [使用示例](docs/working-with-ai.md) · [技能入口](jlceda-design/SKILL.md) · [资料章节对照](docs/coverage.md) · [来源与许可](jlceda-design/SOURCES.md)

![逐脚比对示例。3.3 V 指示灯两份网表的脚数和网络总数相同，D1 的 2 脚却被误接地](docs/images/led-check.png)

## 用两条命令试出一个错接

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

**转板时，图板一致也可能接错。** [三方核对示例](examples/led/README.md#5-检查原理图和-pcb-共同接错的脚) 用独立预期检查原理图和 PCB，可区分哪一侧偏离预期，也能发现双方都漏掉的预期引脚。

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

## 六个可以复现的案例

| 案例 | 可动手验证的内容 | 教学重点 |
|---|---|---|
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
| [check.py](jlceda-design/scripts/check.py) | `bounds`、`wires`、`nets`、`handoff`、`assembly` | 外框与禁区、接线端点、逐脚网名、转板三方核对、实体盘数量、BOM 与坐标，可加入独立应装集合 |
| [calc.py](jlceda-design/scripts/calc.py) | `escape`、`delay`、`copper` | 等径焊盘之间可过线数的几何上界、两路径分段时延、串联铜线直流损耗 |
| [fpga.py](jlceda-design/scripts/fpga.py) | `plan fitted rails board --ref U1` | 按端口核球位、Bank、标准、供电表与板网，列未覆盖球位。输入须从独立来源整理 |
| [mux.py](jlceda-design/scripts/mux.py) | `inventory allocation` | 按同时工作组合核对独占资源、模式及重复占用。可用于 PHY、复用脚或功能互斥 |
| [eda.py](jlceda-design/scripts/eda.py) | `doctor`、`api`、`probe`、`stack` | 客户端诊断、API 签名、严格 DRC、PCB 全分页飞线。`stack` 可单独读物理叠层并比对目标铜层数 |

```sh
python jlceda-design/scripts/check.py wires examples/led/plan.json
python jlceda-design/scripts/calc.py escape --pitch 0.8 --land 0.4 --width 0.1 --clearance 0.1 --gap 0.1
```

`check.py`、`fpga.py`、`mux.py` 退出码 `0` 表示所比较项目未见差异或冲突，`1` 表示发现问题，`2` 表示输入或运行错误。默认仅显示少量样例。加 `--limit 0` 只看统计，`--report 文件名.json` 可把明细另存为新文件。计算器不自动判定合格。真实板上的铜连通、回流、温升、信号完整性与电气安全仍需相应证据。

## 专题索引与上下文开销

AI 先读取短入口，再按当前工作选择所需专题。阅读教程和样例无需在每次设计时加载。

| 阶段 | 按需阅读 |
|---|---|
| 准备 | [需求和选型](jlceda-design/references/intent.md) · [官方 CLI](jlceda-design/references/cli.md) |
| 设计 | [原理图](jlceda-design/references/schematic.md) · [PCB](jlceda-design/references/layout.md) · [多层与 HDI](jlceda-design/references/stackup.md) |
| 复杂主板 | [6 / 8 / 10 层](jlceda-design/references/layers.md) · [瑞芯微](jlceda-design/references/rockchip.md) · [DDR / LPDDR](jlceda-design/references/ddr.md) |
| 可编程逻辑 | [FPGA 设计](jlceda-design/references/fpga.md) · [端口与板网四表核对](jlceda-design/references/fpga-check.md) |
| 专项 | [电源](jlceda-design/references/power.md) · [高速](jlceda-design/references/speed.md) · [敏感电路](jlceda-design/references/sensitive.md) |
| 验证 | [离线核查](jlceda-design/references/checks.md) · [制造与贴装](jlceda-design/references/release.md) · [首板与回归](jlceda-design/references/bringup.md) |

按 `o200k_base` 对 UTF-8 文本分别计数再相加，入口约 **776 tokens**。入口加原理图专题约 1,807，入口加 PCB 专题约 2,089。实际调用另计工程数据、工具响应、其他专题及模型输出。只要相关输入没变，可复用原有证据，变动影响全局时扩大复核。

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
