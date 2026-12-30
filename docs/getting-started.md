# 安装、第一次运行与故障排查

本指南以 Codex 为例。除标明在技能目录执行的命令外，终端示例从同时包含 `README.md`、`jlceda-design`、`examples` 和 `tests` 的目录运行。若整个项目存放在仓库的 `skills/` 下，先进入该目录。下文用 `python` 表示 Python 3.9 或更新版本，按环境可替换为 `python3` 或 `py -3`。

## 解压后先试跑

在含 `SKILL.md` 的 `jlceda-design` 目录打开终端。这一步只需要 Python 3.9+，无需完整仓库、第三方 Python 包或嘉立创客户端。

```sh
python -B scripts/selftest.py
```

预期 **PASS 3/3**。脚本检查随包必需文件、入口名称、描述和 Python 语法，随后读取 `assets/selftest/` 的独立教学样例。它不会扫描工作工程、联网、调用 CLI 或写入设计文件。加 `--json` 可获取结构化结果。

| 阶段 | 已知结果 | 失败时先查 |
|---|---|---|
| package | 找到必需文件并通过基础检查 | 重新解压整个目录，检查丢失文件、入口和解压层级 |
| schematic | LED_A 从下方绕开 GND，长 36、4 个折点、0 处交叉 | neighbor.esch2、reroute.json 是否原样保留 LF 换行 |
| handoff | 只有 D1.2 在图板上共同误接 GND | 三份 CSV 是否完整，别把预设错误改成正常值 |
| pcb | 示例条件下 12、13、14 mil 可选，16 mil 净距不足 | widths.epcb2、change.json、budget.json 是否来自同一版 |

出现 FAIL 时，脚本给出失败阶段，退出 1。三个样例是独立测试，不构成同一块板。自检通过仅说明这套脚本能复现教学结果。Codex 是否发现技能、官方 CLI 兼容性、真实图板连通和 DRC 仍需另验。

想看第一项的路径，可在含 `SKILL.md` 的目录运行下面的命令。它只创建一个新的 `local-preview-route.svg` 文件，用浏览器打开即可对比原始直线与拟改路线。再次生成时请换用新的文件名。如果技能目录只读，请将输出改为可写目录下的新路径。

```sh
python -B scripts/preview.py route assets/selftest/neighbor.esch2 assets/selftest/reroute.json local-preview-route.svg --json
```

要给原线新增一个测试点支路，可在同一目录先看[三图对照](images/preview-tee.svg)。第 8 行邻线与参考支路重合，避障后接点向右移动 8 个原理图坐标单位。该命令只创建预览图，不需要客户端。

```sh
python -B scripts/preview.py tee assets/selftest/tee-neighbor.esch2 assets/selftest/tee-order.json local-preview-tee.svg --json
```

同一个目录下也可生成独立贴片焊盘的净距预览。教学样例给定 8 mil 下限，图上会看到加宽后只剩 7 mil。`below=true` 表示净距不足，退出 0 只表示 SVG 已生成。

```sh
python -B scripts/preview.py smd assets/selftest/pads.epcb2 assets/selftest/change.json local-preview-smd.svg --minimum-mil 8 --json
```

要比较多档 PCB 倒角，执行下列命令生成[退距对照图](images/preview-chamfer.svg)。原目标 30 mil 时第 10 行焊盘净距不足，命令仍可出图。判读时看 `target_status` 及各档 `nearest`，不要只看退出码。

```sh
python -B scripts/preview.py chamfer assets/selftest/corner-pad.epcb2 assets/selftest/cut-pad-30.json local-preview-chamfer.svg --alternatives-mil 15 20 25 29 --json
```

只有一份图板导出时，可先检查同一网络是否还涉及其他器件。下例预期退出 1，提示 USB_DP 只涉及 J1 的两个脚。查看[图解](images/usb-peers.svg)和[后续复验](../jlceda-design/references/checks.md#查找只涉及一个位号的多脚网)。

```sh
python -B scripts/check.py endpoints assets/selftest/usb-pads.json --physical --device-peers
```

只想核实部分接口时，在同一目录运行下列命令。[图中](images/spi-links.svg)三组引脚修正后均匹配，输出 `matched_groups_count=3`，另有 4 脚未参与检查。[准备自己的分组表](../jlceda-design/references/checks.md#按指定引脚分组核对接口)

```sh
python -B scripts/check.py links assets/selftest/spi-links.csv assets/selftest/spi-fixed-pads.json --physical
```

在同一目录下可用以下命令生成[接口分组报告](images/links-report.png)。这是预设错接样例，退出 1。打开新生成的 `local-spi-map.html`，搜索 SCK 可查看时钟和数据线之间的错接。已有同名输出时请选新文件名。

```sh
python -B scripts/check.py links assets/selftest/spi-links.csv assets/selftest/spi-pads.json --physical --limit 0 --html local-spi-map.html
```

下面的仓库示例请回到包含 `jlceda-design` 文件夹的上一级目录运行。

## 1. 选择需要的能力

| 使用方式 | 最小准备 | 不需要的部分 |
|---|---|---|
| 读设计规则、跟着教程学习 | Markdown 阅读器或 GitHub 网页 | 无需安装技能 |
| 本地比网表、检查接线、算压降和时延 | Python 3.9+ 标准库及完整脚本目录 | 无需打开 EDA 或提供账号 |
| 在 Codex 中按任务调用技能 | 让 Codex 能发现完整 `jlceda-design` 目录 | 不强制安装其他 PCB 技能 |
| 校验 .esch2 / .epcb2、审查单线改版 | Python 3.9+ 和带 `format validate` 的专业版 CLI | 无需运行编辑器会话，见[原生样例](../examples/native/README.md) |
| 通过客户端操作工程 | 桌面专业版、官方 CLI、可用会话、可访问的目标工程 | 官方 CLI 路线无需另起旧扩展桥 |
| 维护与测试 | Python，另备 Node.js 18+ 运行 JS 测试 | 单元测试不连接真实编辑器 |

可先验证 Python 和示例输入。第一条应显示 Python 版本，第二条应报告 `differences_count` 为 0。

```sh
python --version
python jlceda-design/scripts/check.py nets examples/led/expected.csv examples/led/readback.enet
```

在完整仓库运行 `python -B verify.py --offline` 可一次检查 108 个离线用例，预期 PASS 108/108。单独安装包自带上述自检用例，完整验收器和其余教学工程在仓库中。要试用可筛选的本地报告，见[LED 教程](../examples/led/README.md#9-生成可筛选的离线报告)。

## 2. 安装到 Codex

只复制 `jlceda-design` 这一层及其全部内容。保留来源与许可。`docs`、`examples` 和 `tests` 供读者与维护者使用，日常调用无需安装。下面示例使用个人目录，已存在同名文件夹时停止复制，方便先核对自己的修改。

**Windows PowerShell**

```powershell
$root = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skills = Join-Path $root 'skills'
$target = Join-Path $skills 'jlceda-design'
if (Test-Path -LiteralPath $target) { throw "已有同名技能，请先核对版本和自定义文件" }
New-Item -ItemType Directory -Path $skills -Force | Out-Null
Copy-Item -LiteralPath './jlceda-design' -Destination $target -Recurse
Test-Path -LiteralPath (Join-Path $target 'SKILL.md')
```

**macOS 或 Linux 的 Bash**

```bash
(
  set -eu
  base="${CODEX_HOME:-$HOME/.codex}/skills"
  target="$base/jlceda-design"
  if test -e "$target" || test -L "$target"; then
    echo "已有同名技能，请先核对版本和自定义文件"
    exit 1
  fi
  mkdir -p "$base"
  cp -R ./jlceda-design "$target"
  test -f "$target/SKILL.md" && echo "安装完成"
)
```

也可选择项目级安装，将整个技能放到目标工程的 `.agents/skills/jlceda-design/`。同一作用域尽量只保留一份，避免不同版本混用。安装后开新会话，用下面这句话确认调用是否正确。

> $jlceda-design 仅离线估算。两段串联铜线各长 50 mm，宽 1 mm，成品铜厚 35 µm。3 A、铜温 60 ℃ 时的回路压降是多少？说明模型不包括哪些部分。

预期结果约 **171.01 mV**，仅含给定串联铜段。若技能无法发现，确认 `SKILL.md` 上方只有一层 `jlceda-design`，目录不是压缩包，且使用了当前 Codex 的技能根目录。

更新时保留自己的项目规则、对比同名技能版本，备份自定义改动后再替换。项目规则放在设计项目中，避免升级时丢失。

## 3. 连接桌面 EDA

官方中文指南说明桌面客户端从 4.1.70 起内置 CLI，部分新接口需要更新版本。此项目在嘉立创 4.1.128 上核过命令和接口文档。以实际安装版的 `--help`、`doc api` 与运行结果为准。网页编辑器不提供同一种桌面会话。

```sh
python jlceda-design/scripts/eda.py doctor
python jlceda-design/scripts/eda.py api SCH_SourcePin.getGeometry PCB_PrimitiveVia.create
python jlceda-design/scripts/eda.py api PCB_Document.importChanges --full
```

`doctor` 读取连接、桥版本、版本匹配和结果通道。`api` 只查文档。脚本先找 `lceda-pro`，再找 `easyeda-pro`。若同时安装多个版本，在子命令前加 `--exe` 并传入实际可执行文件路径。例如在 PowerShell 中可查询 `Get-Command lceda-pro -ErrorAction SilentlyContinue`。

### 先检查一个可恢复的样本

1. 从已保存的教学工程副本开始，打开需要检查的图页或 PCB。确认没有其他任务正在改它。
2. 用 `lceda-pro session list` 找到匹配路径的会话。海外版使用实际的 `easyeda-pro`。多个窗口时不要按排序猜测目标。
3. 由 AI 经 `invoke` 查询当前工程和文档。以下为可另存为 `identify.js` 的只读异步函数体，命令中的 `SID` 要替换为刚核实的会话 ID。

```js
const p = await eda.dmt_Project.getCurrentProjectInfo()
const d = await eda.dmt_SelectControl.getCurrentDocumentInfo()
if (!p?.uuid || !d?.uuid || d.parentProjectUuid !== p.uuid) {
  throw Error("当前文档不属于目标工程")
}
return {project: p.uuid, document: d.uuid, documentType: d.documentType}
```

```sh
lceda-pro invoke --session SID --code-file identify.js
```

4. 确认当前文档类型与目标一致，替换下列三个占位符。原理图末项用 `sch`，PCB 末项用 `pcb`。一次只运行当前目标对应的命令。

```sh
python jlceda-design/scripts/eda.py probe SID PROJECT_UUID DOCUMENT_UUID pcb
```

`probe` 再次核身份后运行当前文档的严格 DRC。PCB 还要检查飞线计算是否开启，读完全部分页，返回总数和最多三条样例。它不会重铺、保存、切换页或完成自动修复。只能看见当前会话已提供的状态。`strictDrc=true` 且 `ratlines=0` 仍需核规则范围、实铜和制造要求。

### 只核对 PCB 层数和厚度

在已核实的 PCB 会话中，代入上一步的三个身份标识。以下示例以 8 层为目标，`--report` 可省略。报告可能含工程标识和板厂数据，应留在工程目录。

```sh
python jlceda-design/scripts/eda.py stack SID PROJECT_UUID DOCUMENT_UUID --expect 8 --report stack-readback.json
```

`copperNameThickness` 为按层序排列的名称和铜厚。`dielectricBetweenCopper` 为相邻铜层间的介质厚度之和。8 个铜层应有 7 个间隔，单位按 `unit` 读取。`countMatch` 只判断层数。将读回的实际材料、层序和厚度与[板厂工艺](../jlceda-design/references/layers.md)逐层对照。此查询不会调整铜层数量或修改布线。

## 4. 读懂失败

| 现象 | 判断与处理 |
|---|---|
| `doctor` 退出 1 | 查看 `connected`、`versionMatch` 和 `resultChannel`。未连接时先确认桌面客户端与窗口，版本不一致则指定同一套二进制 |
| `api` 查不到方法 | 用实际客户端 `doc api --search 关键字` 逐步定位。旧版缺少接口时标明未覆盖，不编造替代结果 |
| PowerShell 直接捕获 CLI 无内容 | 用本包 Python 包装器运行诊断，或按官方文档捕获进程输出。核退出码和返回的 JSON |
| `probe` 退出 1 | 已读到严格检查失败或存在飞线。原理图严格模式可能包含警告。按原生明细分类，PCB 顶层条目可能是分组 |
| `probe` 退出 2 | 查项目和文档 UUID、文档类型、画布等待、飞线计算状态、游标及完整性。不要把读取失败写成零飞线 |
| `stack` 退出 1 或 2 | 1 表示实际铜层数不同于预期。2 先核本机 `PCB_Layer.getStackup` 支持、目标身份、单位、缺失介质、层序和报告路径 |
| `nets` 输出 `pinInfoMap` 缺失 | 查实际导出格式和字段。用经核实的转换生成 `ref,pin,net` CSV，对账转换前后脚数 |
| `assembly` 提示单位或数量异常 | 确认坐标后缀、表头、同一位号没有重复、分组数量准确，核 DNP 与手装清单 |
| 报告文件已存在 | `--report` 保护旧文件。给本次结果使用新文件名，保留旧结果供对比 |
| 写入超时或图面没有刷新 | 代码可能仍在执行。复查作业状态、目标身份和已生效差异，等待正确的状态后再补缺项 |

进一步查 [CLI 执行细节](../jlceda-design/references/cli.md)、[离线文件格式](../jlceda-design/references/checks.md) 与 [嘉立创官方指南](https://prodocs.lceda.cn/cn/api/guide/cli.html)。
