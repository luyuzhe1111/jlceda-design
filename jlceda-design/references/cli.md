# 嘉立创专业版桌面 CLI

本机 `--help` 和 `doc api` 优先。以下调用基于 4.1.128，别把网页版连接器、桌面 CLI、旧扩展桥的会话或成功字段混用。下列路径相对技能目录，执行时把脚本路径换为绝对路径，工程文件留在项目内。

## 定位与查询

```sh
python scripts/eda.py doctor
python scripts/eda.py api SCH_SourcePin.getGeometry ISCH_SourcePrimitiveWireAddOptions
python scripts/eda.py api PCB_Document.importChanges --full
lceda-pro session list
lceda-pro doc api --search getRatlines
```

`eda.py` 自动找 `lceda-pro` 或 `easyeda-pro`，可在子命令前加 `--exe` 和可信客户端路径。doctor 退出 1 时分辨未启动、版本不匹配、返回通道异常。离线可查 API。签名摘要中 `?` 为可选，按需查参数接口、枚举、`--full` 的副作用和返回约定。Windows 捕获 GUI 程序输出可用 Python `subprocess.run` 参数数组与 UTF-8。不要把命令行中的路径或数据当代码。

## 操作

1. 核 session 来源、路径和目标。优先复用正确窗口，无会话且任务需要时用 `lceda-pro open --path "实际工程路径"`，新工程才开空会话，读取 `value.sessionId`。确认可写位置和所有者，查 `DMT_Project.createProject`、`openProject`。先读工程树，不重复创建默认板。不要切换全局模式、打断用户会话或并发改双向同步的 `.eprj3`。
2. `lceda-pro invoke --session SID --code-file step.js` 执行 async 函数体，`await` 异步调用，显式 `return` 小对象。`--args` 传 JSON 对象，由 `__CLI__.args` 取值。检查退出码、JSON 顶层 `ok`、`value` 内的业务结果与警告。Source 接口再判内部 `ok`，普通保存检查严格布尔值。超时后代码仍可能在跑，先查已生效对象及作业，再决定剩余动作。
3. 核 `eda.dmt_Project.getCurrentProjectInfo()` 和 `eda.dmt_SelectControl.getCurrentDocumentInfo()` 的工程、父工程、文档 UUID、类型与对应 Board。切换后再核。原理图常用单位 10 mil、Y 向上，PCB 常用 mil，1 mil = 0.0254 mm。具体接口、文件、视图原点分别核实。
4. 新原理图优先查 `LIB_Device.search`、`LIB_Symbol.getGeometry`、`SCH_SourcePrimitiveComponent.add`、`SCH_SourcePin.getGeometry`、`SCH_SourcePrimitiveWire.add`。Source 显式传 `projectId, schematicName, pageName`。先验证器件与库版本，再按真实端点写线。`properties` 不回填系统保留键，换件查 `replace`。同窗串行，按块批量提交后等待一次。

| 下一步依赖 | 对应等待或回读 |
|---|---|
| 工程树 | `dmt_Project.waitForReady` |
| 标签页 | `dmt_EditorControl.waitForDocumentReady(tabId)` 后激活并核 UUID |
| 原理图网表、DRC、渲染 | 所有写入返回后激活原理图，再查 `sch_Document.waitForAllDocsConsistent` 的 `ok` |
| 文件夹工程落盘 | `sch_SourceDocument.waitForPersistReady({projectId})`，`notApplicable` 不能证明云端已保存 |

## PCB 与验收

查看 PCB 的实际铜层数和介质时，按 [层分配](layers.md) 运行 `python scripts/eda.py stack SID 工程UUID 文档UUID --expect 8`，替换目标层数。无需运行整板 DRC。

- 转板查 `pcb_Document.importChanges`。交互返回 true 可能只是发起确认。`force` 会跳过确认并全量导入，只在授权范围覆盖整份差异时考虑。查 `pcb_Net.getNetlist` 和实体焊盘。操作图元查 `PCB_PrimitiveComponent.modify`、`PCB_PrimitiveLine.create`、`PCB_PrimitiveVia.create`，核层枚举与孔径、外径顺序。
- 自动布线先核 `existingPrimitiveMode` 保护旧铜。极速引擎按 `engineConfig.classes/skipNets` 选网，常规 `RoutingNets/ignoreNets` 在此模式无效。`startAutoRouting` 取得 jobId 后有界轮询 `getAutoJobStatus`，读终态及日志，回读修改范围。重建铜用 `pcb_PrimitivePour.rebuildAllCopperRegions`，核预期铜区实际存在。
- 检查点显式 `sch_Document.save()` 或 `pcb_Document.save()`，核落盘后独立重开或重新读取持久化版本。比对预期差异。保持用户窗口。仅回读当前画布时注明未验证重开。
- 可运行 `python scripts/eda.py probe SID 工程UUID 文档UUID sch`，PCB 末项换 `pcb`。该查询在当前激活文档跑严格 DRC，PCB 还统计全分页飞线。不切换、不改图、不重铺、不保存。退出 0 表示所查项通过，1 表示严格 DRC 未通过或有飞线，2 表示无法可靠检查。不能证明实铜、规则覆盖或整板投产。需定位时查 `check(true,false,true)`，SCH 严格模式含警告，PCB 明细顶层是分组，按叶项统计。
