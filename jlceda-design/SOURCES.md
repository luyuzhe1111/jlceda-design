# 资料来源与许可说明

此页供维护和发布核对。正常设计任务无需通读。命令按实际客户端版本复查，工程数值按实际器件、适用标准与板厂工艺复查。

另参考了提供给本项目的中文设计流程资料 `pcb-revision-release`（版本 `2026.11.21.1`），独立整理了需求边界、成本、图面、实铜连接、交接与首板回归等方法。未收录原始附件、内嵌代码、设备路径或历史工程。从仓库的 `docs/coverage.md` 可查章节对应关系。

## 随包代码

[guo87g9 / jlceda-project-design](https://github.com/guo87g9/jlceda-project-design/tree/4ce8e4fec83b0ed6c32d623d2462d0313a78b2a8/zh-CN/jlceda-project-design) 提供原理图接线、网表与装配检查方法。`scripts/vendor/check_wires.py` 与 `scripts/vendor/check_exports.py` 从该提交原样保留。© 2026 guo87g9，随包附 [MIT 许可全文](scripts/vendor/LICENSE)。`scripts/check.py` 调用这两份模块，增加简短摘要、保护现有报告、三方应装核对与覆盖统计。

## 客户端和工程资料

- [嘉立创专业版 CLI 指南](https://prodocs.lceda.cn/cn/api/guide/cli.html) 与 [官方 AI 指南](https://prodocs.lceda.cn/docs/cli-for-ai.md) 用于会话、调用、Source API 与异步状态。对照桌面版 4.1.128 的 `--help`、`doc api`。
- [嘉立创制造能力](https://jlcpcb.com/capabilities/pcb-capabilities) 与 [阻抗叠层](https://jlcpcb.com/impedance) 用于定位当前工艺。项目下单条件及工程确认单优先。
- [ADI AN-136](https://www.analog.com/en/resources/app-notes/an-136.html)、[TI SLVA773](https://www.ti.com/lit/an/slva773/slva773.pdf) 用于开关电流路径、布局与回路。[TI SLVA477C](https://www.ti.com/lit/an/slva477c/slva477c.pdf) 限对应降压拓扑和工况。
- [TI SPRAAR7J](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf) 讨论高速参考面、差分、过孔、残桩与分层实例。[TI SPRAA99D](https://www.ti.com/lit/an/spraa99d/spraa99d.pdf) 与 [TI SPRAAV1B](https://www.ti.com/lit/an/spraav1b/spraav1b.pdf) 讨论 BGA 扇出、微孔及盘中孔制造。示例尺寸限原文场景。

## FPGA、内存与多层板资料

| 来源 | 适用范围 |
|---|---|
| AMD 7 Series [UG471](https://docs.amd.com/v/u/en-US/ug471_7Series_SelectIO)、[UG470](https://docs.amd.com/v/u/en-US/ug470_7Series_Config)、[UG483](https://docs.amd.com/v/u/en-US/ug483_7Series_PCB) | 分别核 SelectIO 及 Bank、电源与配置管脚、具体器件和封装的 PCB 与去耦建议。其他系列另取指南 |
| [Cyclone V Handbook, Volume 1](https://docs.altera.com/r/docs/683375/current/cyclone-v-device-handbook-volume-1-device-interfaces-and-integration) | 查 I/O 结构、电源分组、参考电压与配置。实际管脚赋值用对应 Quartus 和目标器件核验 |
| 高云 [UG289](https://cdn.gowinsemi.com.cn/UG289.pdf)、[UG290](https://cdn.gowinsemi.com.cn/UG290.pdf) 与 [Lattice iCE40 UltraPlus](https://www.latticesemi.com/view_document?document_id=51968) | 对照各自配置、上电监测、复用与复位要求。不可跨器件套用电压和时序数字 |
| [JLCPCB 阻抗计算器](https://jlcpcb.com/pcb-impedance-calculator)、[板厂叠层页](https://jlcpcb.com/impedance) | [层分配专题](references/layers.md) 列出 6、8、10 层的编号、逐段介厚与模板链接。候选信号和电源分配由本项目举例。实际工艺取项目最终确认单 |

## 瑞芯微和公开板卡

| 来源 | 本项目核对的内容 |
|---|---|
| [RK3566](https://www.rock-chips.com/a/en/products/RK35_Series/2021/0113/1274.html) 与 [RK3568](https://www.rock-chips.com/a/en/products/RK35_Series/2021/0113/1276.html) 产品页 | 用于区分型号。RK3566 的接口复用和混合球距另参照 RK3566 Datasheet Rev 1.0 第 16、18、20 页，原文件不随包分发。实际项目从供应商取得对应修订与硬件指南 |
| [ROCK 3C v1.4](https://dl.radxa.com/rock3/docs/hw/3c/v1400/radxa_rock_3c_v1400_schematic.pdf) | 第 12 页 U1U 对照 USB3 Host 与 SATA1、PCIe 与 SATA2 的复用脚。选件、时序和启动配置只适用于对应板卡修订 |
| [Radxa CM3 下载页](https://docs.radxa.com/en/som/cm/cm3/download)、[模块手册](https://dl.radxa.com/cm3/docs/radxa_cm3_datasheet.pdf)、[模块 v1.321](https://dl.radxa.com/cm3/docs/v1.321/radxa_cm3_v1.321_schematic.pdf)、[底板 v1.35](https://dl.radxa.com/cm3/io_board/SCH_CM3_IO_V1.35_20240119.pdf) | 按模块手册 Rev 1.2 追供电互斥和 GPIO 参考，图纸版本分别标注。不要假定模块和载板任意版本均可搭配 |
| [RK3588 Rev 1.7](https://wiki.friendlyelec.com/wiki/images/9/95/Rockchip_RK3588_Datasheet_V1.7-20231117.pdf) 与 [RK3588S Rev 1.5](https://wiki.friendlyelec.com/wiki/images/8/8b/Rockchip_RK3588S_Datasheet_V1.5-20231110.pdf) | 第 7 页查启动和内存，第 13–15 页查 USB、Combo PIPE 和 PCIe。封装信息分别见第 16、15 页。模式清单只覆盖所声明的资源 |
| [CM3588 核心板](https://wiki.friendlyelec.com/wiki/images/0/00/CM3588_2309_SCH.PDF)、[引脚延迟表](https://wiki.friendlyelec.com/wiki/images/8/81/CM3588_Net_PinDelay.pdf)、[NAS 底板](https://wiki.friendlyelec.com/wiki/images/1/15/CM3588_NAS_SDK_2309_SCH.PDF) | 延迟表第 1 页 CON3.22 与 CON3.24 的两项数据用于演示分段计算。示例载板长度和传播速率为假设 |
| [Rockchip Boot option](https://opensource.rock-chips.com/wiki_Boot_option)、[Rockusb](https://opensource.rock-chips.com/wiki_Rockusb)、[rkbin 配置示例](https://github.com/rockchip-linux/rkbin/blob/master/RKBOOT/RK3566MINIALL.ini) | 区分启动介质、下载模式和早期初始化文件。不同芯片和 BSP 支持范围不同，需查本板版本 |

DDR 拓扑和长度窗口须补齐具体控制器或 IP 的 PCB 指南、对应颗粒数据表、封装时延和训练固件。这里只总结如何核查，并未给出适用于所有板的匹配限值。

## 交叉查阅的公开技能

仅提炼适用的工程思路。下列项目的程序、商标、图像及整份技能未随包分发。

| 主题 | 资料和取舍 |
|---|---|
| EDA 操作与核查 | [easyeda-cli](https://github.com/easyeda/easyeda-cli-skill/blob/main/SKILL.md)、[easyeda-schematic-review](https://github.com/easyeda/easyeda-schematic-review-skill/blob/main/SKILL.md)、[schematic-net-fanout](https://github.com/easyeda/easyeda-enhanced-schematic-skill/blob/main/SKILL.md) 提供按方法查 API、先筛异常网再局部复核、按引脚方向引出的思路 |
| 图面与 PCB 外框 | 2026-12-23 查阅 [easyeda-professional-layout](https://skills.sh/oaslananka/easyeda-mcp-pro/easyeda-professional-layout) 的渲染外框与标题栏检查、[easyeda-pcb-layout](https://skills.sh/full-aigc-skills/easyeda-skills/easyeda-pcb-layout) 的机械禁区与坐标回读。通过本机 `doc api` 核对 `SYS_Math.getBBox` 的多边形输入。矩形筛查、双面规则、图解及测试独立编写，无需安装这两个技能 |
| 转板与网表 | 2026-12-22 查阅 [easyeda-sch-to-pcb](https://skills.sh/hyuhang822-blip/easyeda-sch-to-pcb/easyeda-sch-to-pcb) 和 [easyeda-netlist-review](https://skills.sh/full-aigc-skills/easyeda-skills/easyeda-netlist-review) 的公开页面，参考独立基准与跨页网络作用域的处理。三方分类和样例由本项目编写，沿用随包 MIT 解析器，未引入外部桥接程序或服务 |
| 图面与可布性 | [BackplaneWorks / KiStack](https://github.com/BackplaneWorks/kistack/tree/61250cec3e9960cb5e439fd897392b4f2352758a/skills) 的 schematic 与 layout-placement，以及 [aklofas / kicad-happy](https://github.com/aklofas/kicad-happy/tree/84dd153ff6bb4f9489d8d2d1876bdc94b338bda1/skills) 的 datasheets、kicad、emc，参考功能分区、器件证据、联合逃逸和 EMC 复核 |
| 嘉立创规则与视觉检查 | [jackwang988](https://github.com/jackwang988/jlceda-pcb-ai-workflow/blob/4d7068f242749087e3c1ace6b6d3469946756026/references/pcb-rules.md) 与 [LuweiLiao](https://github.com/LuweiLiao/jlceda-skill/blob/7c3bf1b428ad28224d98bc971328ec8eb66d39a4/skills/jlceda-pcb/SKILL.md) 用于区分工艺边界与常规目标、按层和单网复核 |
| 多层与工艺 | [DrAndyHaas / KiCadRoutingTools](https://github.com/DrAndyHaas/KiCadRoutingTools/tree/9416327d75ce38db55dbdab3df2047f2511fc4e7/.claude/skills) 的 recommend-stackup、plan-pcb-routing、review-routed-board 及 [donoherb / PCB 工艺](https://github.com/donoherb/pcb_industry_knowledge/blob/91a9544cca921c6d429f641e9e0cd5614fd8d54f/SKILL.md) 用于层对、孔型、通道与制造可靠性，盘间算式独立复算 |
| 高速链路 | [kicad-highspeed](https://github.com/ixtechcrypto/kicad-skills/blob/f187be5cc48ae8f5fcb48d21591500f1bf2a4046/skills/kicad-highspeed/SKILL.md) 与 [signal-integrity-review](https://github.com/wedsamuel1230/embedded-engineering-skills/blob/02744ef4682b97ec3d2f55c6d91d744b3563e08a/skills/signal-integrity-review/SKILL.md) 用于端点、时延和回流评审，舍去无项目依据的固定阈值 |
| 电源与 PDN | [pcb-power-supply](https://github.com/jvanderberg/kicad-skills/blob/7837f97c91f2444a5dc067e3811e9762ac91b7db/skills/pcb-power-supply/SKILL.md) 用于供电预算与器件复核。[MathWorks PDN 技能](https://github.com/matlab/matlab-agentic-toolkit/blob/e718df05f59da5d0ce4bf375d9c4b883ecdad2fa/skills-catalog/rf-and-mixed-signal/matlab-analyze-pcb-pdn/SKILL.md) 仅作直流分析范围对照，未引入其工具代码或依赖 |
| FPGA 功耗、约束与收发器 | [Xilinx / ross-ai-assistant](https://github.com/Xilinx/ross-ai-assistant/tree/5d5e4f1b6df9d7b931b215e4577c3dda21595095/skills) 的功耗输入、Vivado 方法检查、GT 与 DDRMC 故障分类，结合 [oh-my-fpga](https://github.com/lnc0831/oh-my-fpga/tree/df95c73aa3cb268a2a53d2271f24153c38581f94/skills) 的工具约束和下载核对。具体 IP、家族和调试命令不能跨平台通用 |
| FPGA 板卡与首启 | [sipeed-tang-mega-138k-skill](https://github.com/fluxscale/sipeed-tang-mega-138k-skill/tree/0b7d569ae67ae4e1db358d43c619351922ee4f28/skills/sipeed-tang-mega-138k) 的板号与 CST 核对，[fpga-bringup](https://github.com/lilithsemi/claude-for-hardware/blob/a4c4a006d43cb364a65fb24e812fa8f9af6a0930/skills/fpga-bringup/SKILL.md) 的分阶段上电和配置。示例未使用这些板卡的固定脚号 |
| 高速与 RK 排错 | [pcb-high-speed-layout](https://github.com/makoshan/vibehw-stack/blob/b2f0ce5c50ba4dbc0512afaaa1dec3e953986420/skills/pcb-high-speed-layout/SKILL.md) 仅用于梳理问题。[RK 资料定位](https://skills.sh/yceachan/neo-embedded-linux/rk) 和 [RK3566 调试](https://skills.sh/jlckfb/openkits-skills/rk3566-debug) 用于资料查找、板号和启动日志复核，电气判断另按原厂资料 |

电源专题另参考 Chengmin Li、Xiao Yang 的 [power-pcb-design](https://github.com/ChengminLi/AI-PCB-layout/blob/e1b9a64ac9ac306647fa30094932fb792d17e373/power-pcb-design/SKILL.md)，原作采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本包将换流路径、敏感节点和绝缘核对方法重新组织为中文专题，移除逐步人工审核流程，补充计算边界与嘉立创工作流。原作者未对本项目作背书。

第三方许可仅适用于各自材料。公开仓库若要为新增内容授予开源许可，由仓库维护者另行指定。
