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

## 6. 网名变化与接线变化

接收 PCB 改版时，先比较同一批逻辑脚在两份网表中的分组。保持 [原理图回读](readback.enet) 不变，依次换入正常、[整网改名](renamed.csv)和[错接](pcb-wrong.csv)的 PCB 表。

```sh
python jlceda-design/scripts/check.py topology examples/led/readback.enet examples/led/pcb.csv
python jlceda-design/scripts/check.py topology examples/led/readback.enet examples/led/renamed.csv
python jlceda-design/scripts/check.py topology examples/led/readback.enet examples/led/pcb-wrong.csv
```

| PCB 表 | 网名变化的脚 | 丢失同网引脚对 | 新增同网引脚对 | 退出码 |
|---|---|---|---|---|
| pcb.csv | 0 | 0 | 0 | 0 |
| renamed.csv | 2 | 0 | 0 | 1 |
| pcb-wrong.csv | 1 | 1 | 2 | 1 |

改名版中 R1.2 和 D1.2 一起从 LED_A 变成 INDICATOR_A。整组成员不变，但需要核查改名是否获准，以及关联网络类、测试点和约束是否仍生效。

错接版中，D1.2 与 R1.2 分离，转而与 D1.1、J1.2 同网。D1 两脚现在都落在 GND。先按原理图意图核对极性、封装脚号和转板变更，再查 PCB 实际走线。报告里的 `witness` 仅列一对例子。计数描述逻辑关系变化，不能推算板上有几处断铜或短路。

## 7. 绕过保留区连接两个引脚

给第 3 步的 LED_A 增加一道假设的限制。R1.2 向右出线，D1.2 向左出线，正中间要给注释留空间。只替这两个引脚规划一根线，原文件保持不变。

![左图在保留区上方通过，右图保留区贯穿窗口，停止规划](../../docs/images/route-led.svg)

```sh
python -B jlceda-design/scripts/route.py examples/led/route.json local-route.json
python -B jlceda-design/scripts/check.py wires local-route.json
python -B jlceda-design/scripts/route.py examples/led/blocked.json local-route-blocked.json
```

1. [可通行窗口](route.json) 中，栅格为 2，保留区上沿为 43，外扩 1 后连边界 44 也不能碰。因此走到 y=46 再横穿。总长为 32 个图页坐标单位，含 4 个拐点。
2. 第二条检查生成的两个端点与 5 段正交线。应见 `geometry_ok=true`。它只检查候选内部的几何关系，周围对象由第一条命令的 `avoid` 指定。
3. [封闭窗口](blocked.json) 把保留区延伸到上下边界。预期 `no_path`，退出码 1。先核对范围与障碍，必要时调整布局或扩大窗口。不要为求有解而删掉障碍。

每次运行用新文件名，前两条命令共用同一份输出。真实图页须另查引脚方向、画面、网表和原生检查。输入整理方法见[两脚避障](../../jlceda-design/references/checks.md#两脚避障)。

## 8 一个逻辑脚对应两个焊盘

![J1.2 两个同号盘在缺盘和错网时的区别](../../docs/images/pad-handoff.svg)

这里假设连接器换成一个同号分盘的教学封装。J1 的 2 脚在[原理图](readback.enet)中仍只出现一次，按封装图应有两个接地焊盘，所以[独立预期表](expected-pads.csv)中有两行 `J1,2,GND`。本节用三份模拟的器件焊盘摘要演示，未调用活动编辑器。

```sh
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/readback.enet examples/led/pads-missing.json --physical
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/readback.enet examples/led/pads-conflict.json --physical
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/readback.enet examples/led/pads.json --physical
```

| 模拟 PCB 快照 | 网名一致的逻辑脚 | 焊盘总数 | 退出码 | 结论 |
|---|---|---|---|---|
| [缺盘](pads-missing.json) | 6/6 | 6 | 1 | J1.2 应有 2 个盘，实际只有 1 个 |
| [同号异网](pads-conflict.json) | 5/6 | 7 | 1 | J1-pad-2 接 GND，J1-pad-3 接 LED_A |
| [正常](pads.json) | 6/6 | 7 | 0 | 同号盘都接地，网名和数量符合预期 |

第一例先查封装版本、分盘是否合并或遗漏以及 API 返回范围。第二例先查封装脚号映射与转板差异，再看实际铜连接。同号盘数相同也可能有位置偏差或漏接。真实 PCB 的采集命令、限制和核对字段见[器件焊盘快照](../../jlceda-design/references/cli.md#导出器件焊盘快照)和[实体盘三方核对](../../jlceda-design/references/checks.md#同号分盘的三方核对)。

## 9 生成可筛选的离线报告

把[错误图表](wrong.csv)与[混合故障快照](pads-mixed.json)一起和[独立焊盘预期](expected-pads.csv)比较。预期与实际都是 7 个实体焊盘。命令返回 1 并生成 HTML。每次复验请指定新的文件名。

```sh
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/wrong.csv examples/led/pads-mixed.json --physical --html local-review.html --limit 1
```

![三处转板差异的离线核对报告](../../docs/images/handoff-report.png)

用浏览器直接打开 `local-review.html`。终端只列一个样例，报告里可以搜索全部 3 个问题。

| 搜索 | 证据 | 建议先查 |
|---|---|---|
| `D1.2` | 预期 LED_A，原理图和 PCB 都接 GND | 二极管极性、独立预期与原理图接线 |
| `J1.2` | 网名为 GND，应有两盘，只读到一盘 | 库版本、分盘与回读范围 |
| `R1.2` | 应有一个盘，实际两盘分别接 LED_A、GND | 额外焊盘的编号与网络，查实际铜连接 |

J1 少一个盘，R1 多一个盘，两个数量错误正好抵消。按“同号异网”筛选后只显示 R1.2。打印时仍保留全部差异，便于整体复查。示例文件均为合成数据，未反映真实板卡状态。

## 10 引脚全对也可能选错板

同一个工程里有两块板，器件和网络完全相同。比较[关联 PCB](pads.json) 和[另一块 PCB](pads-other.json)，唯一不同的是文档标识。用[示意原理图快照](schematic.json)中的 `jlcedaDesign.pcb` 和 PCB 快照的 `document` 检查目标。这里使用合成数据，不启动编辑器。

```sh
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/schematic.json examples/led/pads-other.json --physical --require-pair
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/readback.enet examples/led/pads.json --physical --require-pair
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/schematic.json examples/led/pads.json --physical --require-pair
```

| 输入 | 退出码 | 结论 |
|---|---|---|
| 另一块 PCB | 2 | PCB 标识不符，停止。不能用焊盘数量相同来确认目标 |
| [普通网表](readback.enet) | 2 | 没有图板关联字段，无法完成严格核对 |
| 配对快照 | 0 | `pairing=matched`，6 个逻辑脚、7 个焊盘符合独立预期 |

普通网表仍可按第 8 节检查，结果会注明 `pairing=unverified`。对于明确冲突的快照，省略 `--require-pair` 仍会停止。身份一致无法证明两份快照取自相同修订。真实项目先核对版本和装配变体，再参照[采集步骤](../../jlceda-design/references/cli.md#按关联板采集原理图网表)复查。

## 11 三方空网也要有依据

**LED 教学接口定义 Rev B**　教学连接器 J1 改为三个触点。1 脚接 VCC_3V3，2 脚接 GND 且保留两个同号接地盘，3 脚作为预留触点，要求保持悬空。本段是独立设定的教学条件，未引用实际器件规格。前面各节仍用旧版两触点连接器。

[预期表](expected-nc.csv)、[原理图快照](schematic-nc.json)和[PCB 快照](pads-nc.json)的 J1.3 都有记录，网名都为空。先用[空清单](nc-none.json)检查这份变体，再使用[按接口定义填写的清单](nc-list.json)，最后把同一份清单放回旧版图板。

```sh
python -B jlceda-design/scripts/check.py handoff examples/led/expected-nc.csv examples/led/schematic-nc.json examples/led/pads-nc.json --physical --require-pair --nc-list examples/led/nc-none.json --html local-nc.html
python -B jlceda-design/scripts/check.py handoff examples/led/expected-nc.csv examples/led/schematic-nc.json examples/led/pads-nc.json --physical --require-pair --nc-list examples/led/nc-list.json
python -B jlceda-design/scripts/check.py handoff examples/led/expected-pads.csv examples/led/schematic.json examples/led/pads.json --physical --require-pair --nc-list examples/led/nc-list.json
```

| 用例 | 预期结果 | 如何判断 |
|---|---|---|
| 新版配空清单 | 退出 1，`nc_undocumented` | 七脚网名一致、八个焊盘齐全，但 J1.3 的空网缺少说明。打开 local-nc.html 搜索 J1.3 |
| 新版配新版清单 | 退出 0，`nc_matched=1` | J1.3 在三方均为空网，清单给出原因与来源。真实工程仍需核实引用内容 |
| 旧版配新版清单 | 退出 1，`nc_missing` | 三份输入里都没有 J1.3。核对板卡修订、装配变体和清单版本，不能直接删掉记录 |

不带 `--nc-list` 时，三份表共同留空仍会计入一致。核对真实器件时先读手册里的引脚处理要求，勿根据回读空网反向生成清单。清单只用于检查，工具不会写入未连接标记。见[字段和范围](../../jlceda-design/references/checks.md#按清单核实悬空脚)。

## 12 为 LED 增加测试点

[三脚教学输入](../../jlceda-design/assets/selftest/tee.json)在原来的 R1.2 和 D1.2 之间加一个同网测试点 TP1.1，额外留出文字空间。这是独立的接线方案，前面六脚的 LED 基准表保持原样。在仓库根目录运行，文件名须未占用。第一条成功后再运行第二条。

```sh
python -B jlceda-design/scripts/route.py --tee jlceda-design/assets/selftest/tee.json local-tee.json
python -B jlceda-design/scripts/check.py wires local-tee.json
```

![LED_A 主线绕开保留区，测试点支线绕开文字，三条折线在同一坐标接合](../../docs/images/route-tee.svg)

主线从 (50, 40) 到 (70, 40)，支线从 (60, 60) 向下引出。查看输出中的 `source_lines`。第一条和第三条以 [56, 46] 结尾，第二条以此开始。主线长 32，支线长 18，合计 6 弯、9 个直段。第二条命令应报告 `terminal_count=3`、`geometry_ok=true`、交叉与分离组计数均为 0。

图按规划结果绘制，未写入原生工程。若抹去主线上的拆分点，即使看起来相接，也会报 `UNSPLIT_T`。[反例测试](../../tests/test_tee.py)展示了这一差异。实际转板时请为新增的 TP1 更新独立预期、封装映射和焊盘计划。详见[适用范围](../../jlceda-design/references/checks.md#三脚同网-t-接)。

## 结果与预期不同时

| 现象 | 先查什么 |
|---|---|
| 找不到 `check.py` | 终端当前目录应同时包含 `jlceda-design`、`examples` 和 `tests` |
| 第 2 步退出码为 0 | 确认第二份输入是 `wrong.csv`，末行应为 `D1,2,GND` |
| 脚本退出码为 2 | 检查路径、编码、表头、重复位号或重复引脚，确认坐标单位一致 |
| 大工程只显示几条差异 | `--limit` 控制示例条数，`--report` 可把明细写入一个尚不存在的文件 |

完整字段、实体焊盘模式与适用范围见[离线检查说明](../../jlceda-design/references/checks.md)。
