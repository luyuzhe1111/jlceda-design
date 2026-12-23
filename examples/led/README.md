# 用一盏 3.3 V 指示灯找出错接的引脚

两份网表都有 **6 个引脚、3 个网络**。其中一份把 LED 的两端都接到了地。这个练习演示如何通过逐脚核对把故障定位到 `D1.2`，再检查接线几何与贴装清单。

只需 Python 3.9+ 标准库。在[项目首页所在目录](../../)打开终端，逐条执行命令，无需安装 EDA 或联网。所有文件均为手工合成的教学数据。`readback.enet` 只模拟检查器读取的网表字段，`DEMO-*` 均为虚构料号。请勿用这些文件下单或投板。

## 先看电路

```text
J1.1 ── VCC_3V3 ── R1.1 [680 Ω] R1.2 ── LED_A ── D1.2 (A)
                                                 │
                                              红色 LED
                                                 │
J1.2 ──────────────────── GND ───────────────── D1.1 (K)
```

本例约定 D1 的 2 脚是阳极，1 脚是阴极。假设输入为 3.3 V，LED 正向压降在工作点约为 2.0 V，则电流约为 `(3.3 − 2.0) / 680 ≈ 1.91 mA`。实板需按具体料号核对引脚与极性，考虑供电范围、正向压降随温度和电流的变化、电阻公差、额定功耗及目标亮度。

## 1. 用预期连接核对正常网表

```sh
python jlceda-design/scripts/check.py nets examples/led/expected.csv examples/led/readback.enet
```

预期退出码为 `0`，结果含 `"match":true`、`"actual_pins":6`、`"actual_nets":3`、`"differences_count":0`。

[expected.csv](expected.csv) 每行描述一个引脚应接的网络。[readback.enet](readback.enet) 用器件位号和 `pinInfoMap` 表示实际连接。迁移至真实工程时，先根据电路要求和器件资料独立建立预期表，再从保存重开的目标工程导出网表。复制同一份回读表来做预期会漏掉原设计中的错误。

## 2. 重现只错一脚的故障

```sh
python jlceda-design/scripts/check.py nets examples/led/expected.csv examples/led/wrong.csv
```

这一步应该返回 **退出码 1**。[wrong.csv](wrong.csv) 只改了最后一行。终端摘要的 `differences_sample` 中会出现以下记录。

```json
{"ref":"D1","pin":"2","expected":"LED_A","actual":"GND"}
```

此时阳极和阴极都在 GND，LED 两端电压为零，电阻的输出端则孤立在 `LED_A` 上。摘要里的拆网候选 `LED_A` 和并网候选 `GND` 都由这一个错接引起。真实排查时先定位 D1 的 2 脚，核对符号、封装、网标作用域和导线端点，再修正设计源并重新导出。保留本例故障文件，重跑第 1 步即可对比正常结果。

## 3. 检查原理图接线几何

```sh
python jlceda-design/scripts/check.py wires examples/led/plan.json
```

预期退出码为 `0`，`geometry_ok` 为真，6 个端点、3 段正交线，错误、无结点交叉和同网分组异常均为 0。

[plan.json](plan.json) 的 `at` 与 `points` 使用同一套示意坐标。几何检查只读这个文件，不会自动将它与第 2 步的错误网表比较。真实项目要从旋转、镜像后的符号取引脚端点，另查网表和图面。图上线段连通也无法证明 PCB 实铜连通。

## 4. 交叉核对装配清单

```sh
python jlceda-design/scripts/check.py assembly examples/led/bom.csv examples/led/cpl.csv --fitted examples/led/fitted.csv
```

预期退出码为 `0`。物料清单 [BOM](bom.csv)、贴片坐标 [CPL](cpl.csv) 和[应装集合](fitted.csv) 各有 3 个位号，`coordinate_unit` 为 `mm`，`supplier_parts_compared` 为 3，差异为 0。

实用时从同一修订、同一装配变体独立取得应装集合，这样即使 BOM 和 CPL 同时漏掉 D1 也能发现。脚本核对位号、封装、可用料号及坐标格式。LED 极性、角度零点、板面镜像和坐标原点还需结合库、贴装预览与实物图纸核实。

## 5. 检查原理图和 PCB 共同接错的脚

把 [wrong.csv](wrong.csv) 当作原理图回读，[pcb-wrong.csv](pcb-wrong.csv) 当作转板后的逻辑针网表。两份表的行序不同，D1 的 2 脚都接地。先只比图板，再加入独立预期，最后换回正常图板。

```sh
python jlceda-design/scripts/check.py nets examples/led/wrong.csv examples/led/pcb-wrong.csv
python jlceda-design/scripts/check.py handoff examples/led/expected.csv examples/led/wrong.csv examples/led/pcb-wrong.csv
python jlceda-design/scripts/check.py handoff examples/led/expected.csv examples/led/readback.enet examples/led/pcb.csv
```

| 操作 | 退出码 | 如何解读 |
|---|---|---|
| 仅比较出错的两份表 | 0 | 两份表逐脚一致，共同错误无法从中看出 |
| 加入独立预期 | 1 | `shared_deviation=1`，6 脚中 5 脚一致，差异见下方 |
| 换回正常原理图和 [PCB 表](pcb.csv) | 0 | `matching_pins=6`，只说明所列逻辑脚的网名相同 |

```json
{"ref":"D1","pin":"2","expected":"LED_A","schematic":"GND","pcb":"GND","type":"shared_deviation"}
```

先确认 LED 极性和预期表版本。若预期成立，在原理图修正阳极连接，核对转板差异后再同步。重新导出图板两份网表，复查 D1 的实铜、飞线和 DRC。只在 PCB 上改网会留下下次同步时被覆盖的风险。

## 结果与预期不同时

| 现象 | 先查什么 |
|---|---|
| 找不到 `check.py` | 终端当前目录应同时包含 `jlceda-design`、`examples` 和 `tests` |
| 第 2 步退出码为 0 | 确认第二份输入是 `wrong.csv`，末行应为 `D1,2,GND` |
| 脚本退出码为 2 | 检查路径、编码、表头、重复位号或重复引脚，确认坐标单位一致 |
| 大工程只显示几条差异 | `--limit` 控制示例条数，`--report` 可把明细写入一个尚不存在的文件 |

完整字段、实体焊盘模式与适用范围见[离线检查说明](../../jlceda-design/references/checks.md)。
