"""Small, read-only JLCEDA Pro CLI queries. Never starts an editing session."""
import argparse
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys


def query(exe, *parts):
    result = subprocess.run([exe, *parts], capture_output=True, timeout=80,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    data = json.loads(result.stdout.decode("utf-8-sig").strip())
    if result.returncode or not isinstance(data, dict) or data.get("ok") is not True:
        raise ValueError(str(data.get("error", "CLI 失败") if isinstance(data, dict) else "无效响应")[:600])
    if not isinstance(data.get("value"), dict):
        raise ValueError("CLI 缺少对象型 value")
    if data.get("logs"):
        print("CLI logs:", str(data["logs"])[:500], file=sys.stderr)
    return data["value"]


def api(exe, name):
    if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?", name):
        raise ValueError("使用 Class 或 Class.method")
    cls, _, method = name.partition(".")
    args = ["doc", "api", "--class-name", cls]
    if method:
        args.extend(["--method-name", method])
    return query(exe, *args)


def compact(v):
    out = {k: v[k] for k in ("callPath", "title", "isAsync", "visibility") if k in v}
    if "methods" in v:
        out["methods"] = [m["name"] for m in v["methods"]]
    if "values" in v:
        out["values"] = {m["name"]: m["value"] for m in v["values"]}
    for group in ("fields", "params"):
        if group in v:
            out[group] = [x["name"] + ("" if x.get("required") else "?") + ":" + x["type"]
                          for x in v[group]]
    if "returns" in v:
        out["returns"] = v["returns"]["type"]
    if v.get("remarks"):
        out["hasRemarks"] = True
    return out or v


def read_target(exe, args):
    types = compact(api(exe, "EDMT_EditorDocumentType"))["values"]
    params = {"kind": args.kind, "project": args.project, "document": args.document,
              "docType": types["SCHEMATIC_PAGE" if args.kind in ("sch", "enet") else "PCB"]}
    if args.kind == "enet":
        params["pcb"] = args.pcb
    js = Path(__file__).resolve().with_name("probe.js")
    value = query(exe, "invoke", "--session", args.session, "--code-file", js.as_posix(),
                  "--args", json.dumps(params, ensure_ascii=False), "--timeout", "70000")
    if any(value.get(k) != params[k] for k in ("kind", "project", "document")):
        raise ValueError("回读身份不符")
    return value


def enet(exe, args):
    """Export logical nets for the active schematic and its paired PCB, without saving."""
    import schematic_snapshot

    if args.report.suffix.lower() != ".json":
        raise ValueError("请指定新的 .json 原理图快照")
    if args.report.exists():
        raise FileExistsError("原理图快照已存在")
    value = read_target(exe, args)
    if value.get("pcb") != args.pcb:
        raise ValueError("关联 PCB 回读身份不符")
    snapshot, pins = schematic_snapshot.project(value)
    payload = json.dumps(snapshot, ensure_ascii=False, indent=2).encode("utf-8")+b"\n"
    with args.report.open("xb") as fp:
        fp.write(payload)
    return dict(designators=len(snapshot["components"]), logical_pins=len(pins),
                nets=len(set(pins.values()) - {""}), blank_pins=sum(not v for v in pins.values()),
                report=str(args.report)), 0


def pads(exe, args):
    """Capture PCB component pads only. Keep identifiers and full nets in a local file."""
    import pad_snapshot

    if args.report.suffix.lower() != ".json":
        raise ValueError("请指定新的 .json 快照文件")
    value = read_target(exe, args)
    groups = pad_snapshot.group(value)
    blank = sum(not p["net"] for rows in groups.values() for p in rows)
    conflicts = sum(len({p["net"] for p in rows}) > 1 for rows in groups.values())
    with args.report.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    return dict(components=len(value["components"]), physical_pads=value["padCount"],
                logical_pins=len(groups), repeated_pins=sum(len(g) > 1 for g in groups.values()),
                blank_pads=blank, conflicting_pins=conflicts, report=str(args.report)), int(conflicts > 0)


def probe(exe, args):
    value = read_target(exe, args)
    if type(value.get("strictDrc")) is not bool:
        raise ValueError("没有取得 DRC 布尔结果")
    if args.kind == "pcb" and (type(value.get("ratlines")) is not int or value["ratlines"] < 0):
        raise ValueError("飞线数据缺失")
    return value, int(not value["strictDrc"] or value.get("ratlines", 0) != 0)


def stack(exe, args):
    """Report actual dimensions in the API's own unit. Only compare copper count."""
    value = read_target(exe, args)
    data = value.get("stackup")

    def finite(x):
        return type(x) in (int, float) and math.isfinite(x)

    if not isinstance(data, dict) or not isinstance(data.get("layers"), list):
        raise ValueError("缺少物理叠层")
    unit, total = data.get("unit"), data.get("totalThickness")
    if not isinstance(unit, str) or not unit.strip() or not finite(total) or total <= 0:
        raise ValueError("板厚或单位无效")
    copper, gaps, pending = [], [], []
    previous = -math.inf
    for row in data["layers"]:
        if not isinstance(row, dict):
            raise ValueError("叠层行无效")
        kind, z, t = row.get("kind"), row.get("zIndex"), row.get("thickness")
        if not finite(z) or z <= previous or kind not in ("copper", "dielectric", "other"):
            raise ValueError("层序或层类型无效")
        previous = z
        if kind == "other":
            if copper:
                pending.append(None)
            continue
        if not finite(t) or t <= 0:
            raise ValueError("铜或介质厚度无效")
        if kind == "dielectric":
            if copper:
                pending.append(t)
            continue
        if copper:
            if not pending or None in pending:
                raise ValueError("相邻铜层间存在未知层或缺少介质")
            gaps.append(math.fsum(pending))
        pending = []
        name = row.get("layerName")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("缺少铜层名称")
        copper.append([name, t])
    if len(copper) < 2:
        raise ValueError("铜层不足，无法确认叠层")
    summary = dict(project=args.project, document=args.document, unit=unit,
                   totalThickness=total, copperCount=len(copper), copperNameThickness=copper,
                   dielectricBetweenCopper=gaps)
    if args.expect is not None:
        summary.update(expectedCopper=args.expect, countMatch=len(copper) == args.expect)
    if args.report:
        with args.report.open("x", encoding="utf-8") as out:
            json.dump(dict(summary=summary, stackup=data), out, ensure_ascii=False, indent=2)
            out.write("\n")
        summary["report"] = str(args.report)
    return summary, int(summary.get("countMatch") is False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exe", help="指定可信的嘉立创专业版可执行文件")
    cmds = p.add_subparsers(dest="cmd", required=True)
    cmds.add_parser("doctor")
    doc = cmds.add_parser("api")
    doc.add_argument("names", nargs="+", help="Class、Class.method、接口或枚举名")
    doc.add_argument("--full", action="store_true", help="包括备注和示例")
    pr = cmds.add_parser("probe", help="读取当前文档严格 DRC，PCB 加飞线统计")
    pr.add_argument("session")
    pr.add_argument("project", help="工程 UUID")
    pr.add_argument("document", help="图页或 PCB 的 UUID")
    pr.add_argument("kind", choices=("sch", "pcb"))
    st = cmds.add_parser("stack", help="只读 PCB 物理叠层，按相邻铜层合计介厚")
    st.set_defaults(kind="stack")
    st.add_argument("session")
    st.add_argument("project", help="工程 UUID")
    st.add_argument("document", help="PCB 文档 UUID")
    st.add_argument("--expect", type=int, choices=range(2, 33, 2), help="预期铜层数")
    st.add_argument("--report", type=Path, help="另存完整叠层 JSON 到新文件")
    pa = cmds.add_parser("pads", help="只读获取 PCB 器件焊盘编号与网络，保留同号分盘")
    pa.set_defaults(kind="pads")
    pa.add_argument("session")
    pa.add_argument("project", help="工程 UUID")
    pa.add_argument("document", help="PCB 文档 UUID")
    pa.add_argument("report", type=Path, help="新的本地 JSON 快照")
    net = cmds.add_parser("enet", help="只读导出原理图逻辑脚，并核对关联 PCB")
    net.set_defaults(kind="enet")
    net.add_argument("session")
    net.add_argument("project", help="工程 UUID")
    net.add_argument("document", help="当前激活的原理图图页 UUID")
    net.add_argument("pcb", help="当前板关联的 PCB 文档 UUID")
    net.add_argument("report", type=Path, help="新的本地 JSON 原理图快照")
    args = p.parse_args()
    try:
        exe = args.exe or shutil.which("lceda-pro") or shutil.which("easyeda-pro")
        if not exe:
            raise ValueError("未找到桌面 CLI，使用 --exe 指定路径")
        if args.cmd == "doctor":
            v = query(exe, "doctor")
            result = {k: v.get(k) for k in ("connected", "versionMatch", "bridgeVersion", "resultChannel")}
            code = int(any(v.get(k) is not True for k in ("connected", "versionMatch", "resultChannel")))
        elif args.cmd == "api":
            result, code = {}, 0
            for name in dict.fromkeys(args.names):
                value = api(exe, name)
                result[name] = value if args.full else compact(value)
        elif args.cmd == "enet":
            result, code = enet(exe, args)
        elif args.cmd == "pads":
            result, code = pads(exe, args)
        elif args.cmd == "stack":
            result, code = stack(exe, args)
        else:
            result, code = probe(exe, args)
    except (OSError, subprocess.SubprocessError, LookupError, ValueError, TypeError, OverflowError) as exc:
        result, code = {"error": str(exc)[:640]}, 2
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
