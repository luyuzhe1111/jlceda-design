# FPGA 示例 · I/O 数量相同，差分对却换了脚

本例使用合成的 `U1`、虚构球位和教学标签 `DEMO_DIFF`。没有对应的可采购器件或合法性声明。脚本只读取表格。命令从本项目首页目录执行。

| 文件 | 模拟来源 |
|---|---|
| [plan.csv](plan.csv) | 设计阶段独立规划的时钟、一对差分输入及两位 LED 输出 |
| [fitted.csv](fitted.csv) | 从实现工具最终 I/O 报告整理出的端口、球位、Bank 和标准 |
| [changed.csv](changed.csv) | 一次改版后的异常报告，P/N 对调，总数不变 |
| [rails.csv](rails.csv) | Bank 12、13 的标称供电与三个电源球 |
| [board.csv](board.csv) | 板上实际位号、球号和完整网名，含核心电源与地 |

## 先跑规划版本

```sh
python jlceda-design/scripts/fpga.py examples/fpga/plan.csv examples/fpga/fitted.csv examples/fpga/rails.csv examples/fpga/board.csv --ref U1
```

预期退出 0。规划与报告各 5 个端口，另核 3 个供电球。`U1` 的 10 个板上脚中仍有 2 个未覆盖，分别是 E1 地和 E2 核心电源，应走专用引脚与电源审查。脚本不会把它们算成通过。

## 重现 P/N 对调

```sh
python jlceda-design/scripts/fpga.py examples/fpga/plan.csv examples/fpga/changed.csv examples/fpga/rails.csv examples/fpga/board.csv --ref U1
```

预期退出 **1**，得到两条 `PIN` 差异。

| 端口 | 规划与原理图 | 修改后的有效报告 |
|---|---|---|
| rx_p | B1 → LINK_P | B2 → 板上 LINK_N |
| rx_n | B2 → LINK_N | B1 → 板上 LINK_P |

先核是工程选错封装、约束覆盖，还是 PCB 有意换脚。只有对应原语和协议明确支持时才考虑极性反转，同时确认硬件配对、IP 和接收端行为。不能只改网名消除差异。

## 再检查 Bank 电源

将 `rails.csv` 另存到自己的工作区，把 Bank 12 两行的 `mv` 都从 1800 改为 3300，保留其他字段，以新文件替换第一条命令的第三个输入。此时三个规划端口分别报告 `BANK_MV`。若只改一个电源球，电源表内部自相矛盾，脚本以 2 退出。脚本按数值比较，网名中的“18”并不是电压证据。

正式设计还需查具体器件的 Bank 共享电源、VREF、配置期状态、时钟能力、I/O 合法性及板端实测。请看 [核对输入与限制](../../jlceda-design/references/fpga-check.md) 和 [FPGA 板级设计流程](../../jlceda-design/references/fpga.md)。
