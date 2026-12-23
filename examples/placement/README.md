# 摆放后先检查外框

下面两份合成数据分别模拟原理图排版与 PCB 摆件。图中的蓝框表示原理图对象或顶面器件，绿框表示底面器件，黄框表示保留区域。红色是需要回到图面复查的交集。

![原理图有两处交叠，PCB 底面的 R1 进入双面工具禁布区](../../docs/images/placement.png)

在[仓库首页目录](../../)执行。两条命令都应返回 **退出码 1**。修改练习请另存副本。

## 原理图上的两处冲突

```sh
python jlceda-design/scripts/check.py bounds examples/placement/sheet.json
```

[sheet.json](sheet.json) 用 10 mil 为一格。4 个对象中，网标 `OUT_LABEL` 与 U1 的外框重叠了 8 格，备注 `NOTE` 侵入了标题栏 `TITLE`。按下表修改两个框，重新检查副本，预期 `errors_count=0`。

| 对象 | 原外框 | 试移后的外框 |
|---|---|---|
| OUT_LABEL | `[178,94,236,108]` | `[198,94,256,108]` |
| NOTE | `[160,22,245,38]` | `[90,22,175,38]` |

真实图纸移动网标时还要处理引线，回读绑定端点和网络。单纯移动文字可能让标签看起来连上了，实际却未连接。

## PCB 上哪一处需要挪动

```sh
python jlceda-design/scripts/check.py bounds examples/placement/pcb.json
```

[pcb.json](pcb.json) 采用毫米。U1 在顶面，C1 在底面，两者的投影相交，脚本不报同面冲突。安装孔周边的工具空间 `H1_TOOL` 同时约束两面，底面 R1 进入其中。终端的 `errors_sample` 应只含这一项。

```json
{"code":"KEEPOUT","objects":["R1","H1_TOOL"],"touch":false,"box":["42","23","43","25"]}
```

将副本中 R1 的外框从 `[39,23,43,25]` 改为 `[35,23,39,25]`，向左移 4 mm 后应返回 **退出码 0**。这只表明所列外框没有冲突。实板仍需复核安装孔尺寸、工具路径、两面器件高度、过孔和走线。

[完整输入约定与判断范围](../../jlceda-design/references/checks.md#外框预检)
