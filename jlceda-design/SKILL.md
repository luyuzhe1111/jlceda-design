---
name: jlceda-design
description: 嘉立创 EDA 专业版（EasyEDA Pro）原理图与 PCB 设计、改版、审查，含 .esch2 / .epcb2 原生校验、导线遮字检查、外框间距与边距、逐脚直出、T 接备用主线与图页副本、直连与串联差分对极性、同层走线长度差与时延偏斜、网名隐藏字符与拆网复查、两脚器件同网排查、异号焊盘映射、双板线束逐芯核对、连接器屏蔽脚与固定脚检查、I²C 上拉、ADC 混叠与首样误差、调试器反灌、复位时序、孔边间距与孔环宽度、走线到过孔外环净距和单线加宽复核。含 FPGA、RK3566/RK3588、6/8/10 层、HDI、DDR、电源、高速与制造核对。
---

# 嘉立创电路设计

按用户要求止于方案、原理图、PCB 或生产资料。审查只读，续画从现状开始，要求实作就写入可编辑工程并核验。保留原网名、位号和单位，默认中文。

**只读当前步骤需要的文件**。组合板按区域追加专题，切换阶段再读下一份。路径相对本技能。随附脚本直接运行，排错时再看源码。

| 遇到的任务 | 选读 |
|---|---|
| 安装排错、离线试用 | 在技能目录执行 `python -B scripts/selftest.py`，预期 PASS 3/3。只验证随包样例 |
| 新板、需求变更、选型 | [需求与规则](references/intent.md) |
| 增量改版、保护锁定对象、原生文件校验 | [改版与复验](references/revision.md) |
| 操作客户端、保存、恢复 | [官方 CLI](references/cli.md) |
| 差分对经过串阻、AC 耦合电容，检查分段反接或旁路 | [分段核对](references/checks.md#差分对经过串联器件) |
| 差分对 P/N 反接、收发极性、查图板一致但接错的直连对 | [直连差分对极性](references/checks.md#直连差分对极性) |
| 标签看起来相同却断网、零宽空格、全角符号 | [特殊字符与拆网复查](references/checks.md#检查网名中的特殊字符) |
| 串联电阻疑似被旁路、两脚器件同网 | [按位号查两端网名](references/checks.md#两脚器件两端同网) |
| 连接器固定片、同号屏蔽焊盘、仅封装有脚 | [固定脚与屏蔽脚](references/checks.md#连接器固定脚与屏蔽脚) |
| 主板与面板串口不通、线束线序、图板与导通表比对 | [双板线束逐芯核对](references/checks.md#双板线束逐芯核对) |
| I²C 上拉、调试器反灌、复位误触发、去耦回流、双板线束 | [接口与上电复核](references/electrical.md) |
| 画图、改图、三脚 T 接、密脚走线与逐脚审查 | [原理图](references/schematic.md) · [预留直出距离](references/checks.md#按引脚预留直出距离) · [比较备用主线](references/checks.md#比较三脚接线的备用主线) |
| 同网过孔、地孔阵列、钻孔到钻孔、孔环太窄 | [孔边间距和孔环宽度](references/layout.md#检查过孔的孔边间距和孔环宽度) |
| 转板、摆件、布线、转角检查、同层异网交叉、T 接与铜边净距、PCB 倒角、覆铜 | [PCB](references/layout.md) · [线到过孔外环](references/layout.md#检查外层走线到过孔外环的净距) |
| 高层板、BGA、HDI | [叠层与逃逸](references/stackup.md) |
| 6/8/10 层选型 | [层分配](references/layers.md) |
| FPGA、Bank、约束 | [FPGA](references/fpga.md) · [四表核对](references/fpga-check.md) |
| 瑞芯微、核心板、底板 | [RK 系列](references/rockchip.md) |
| 变换器、大电流、PDN、隔离 | [电源](references/power.md) |
| 从 .epcb2 量取差分走线、核对等长与时延预算 | [线长差](references/speed.md#从原生走线核对差分线长差) · [最坏偏斜](references/speed.md#线长差与时延偏斜一起检查) |
| 差分、高速、内存 | [高速](references/speed.md) · [DDR](references/ddr.md) |
| ADC 分压与采集时间、通道切换、开关纹波、晶振、精密模拟、射频 | [敏感电路](references/sensitive.md) |
| 导线压住网名、位号或注释，改线后核对留白 | [导线与文字](references/checks.md#检查导线与文字的留白) |
| 标注离符号太近、器件间距、工具禁区和板边余量 | [测量外框间距与边距](references/checks.md#测量外框间距与边距) |
| 查外框碰撞、接线、单脚网、缺少对端、接口分组、网表、转板三方核对、逻辑脚与异号焊盘映射、逐盘离线报告、引脚互换或多脚轮换、BOM、坐标 | [离线检查](references/checks.md) |
| 投板、贴装、制造包 | [制造](references/release.md) |
| 空片首烧、首板上电、软硬件联查、返修 | [首板与回归](references/bringup.md) |

- 从项目约定或已有 `pcb-rules.md` 提取适用条件。区分硬约束、偏好、明确不限和未知。只追问会改变关键决策的缺项。安全、器件和工艺条件须同时满足，冲突只暂停相关动作。
- 写前核版本、对象和范围，留恢复点。先验证一个功能块，按差异修改。超时先回读，未核实不重放。不得靠删网、放宽规则或批量 NC 消错。
- 只把摘要与少量反例送回模型，明细存项目。长任务只维护一份短记录，含版本、约束、改动、证据、待查与下一步。依赖改变才重验，发布核最终同版。
- 交付说明实际改动、位置、检查覆盖与剩余风险。区分计算、仿真、保存重开、DRC、制造和实测。按授权范围处理外发、下单。
