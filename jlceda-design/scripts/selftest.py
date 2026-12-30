"""Exercise the installed skill on bundled examples without the desktop CLI or project writes."""
import argparse
import csv
import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "assets" / "selftest"
SAMPLES = ("neighbor.esch2 reroute.json expected.csv wrong.csv pcb-wrong.csv "
           "widths.epcb2 change.json budget.json pads.epcb2 bends.epcb2 eased.epcb2 contacts.epcb2 spacing.epcb2 spacing-ok.epcb2 tee-neighbor.esch2 tee-order.json "
           "corner.epcb2 cut-30.json cut-50.json corner-pad.epcb2 cut-pad-20.json cut-pad-30.json").split()
UART = ["uart-expected.csv", "uart-sch.json", "uart-pads.json"]
SPI = ["spi-expected.csv", "spi-sch.json", "spi-pads.json", "spi-fixed-sch.json", "spi-fixed-pads.json"]
USB = ["usb-expected.csv", "usb-sch.json", "usb-pads.json", "usb-fixed-sch.json", "usb-fixed-pads.json"]
SERIES = "series.csv series-sch.json series-ok.json series-cross.json series-double.json series-bypass.json".split()
PAIRS = "pair.csv pair-sch.json pair-pads.json pair-cross-sch.json pair-cross-pads.json".split()
CLOCK = "clock-expected.csv clock-sch.json clock-pads.json clock-fixed-sch.json clock-fixed-pads.json".split()
HARNESS = ("harness.json harness-cross.csv harness-ok.csv main-sch.json main-pads.json "
           "panel-sch.json panel-pads.json panel-pads-bad.json "
           "harness-mounts.json mounts-sch.json mounts-pads.json mounts-bad.json").split()
MODULES = ("bounds calc check dc_path design_fields eda fpga harness handoff_html mux native pad_snapshot pcb_corner pair_length pin_map polarity "
           "preview route schematic_snapshot selftest trace_bends trace_spacing via_drills via_spacing wire_contacts wire_groups wire_text vendor/__init__ "
           "vendor/check_exports vendor/check_wires").split()
TOPICS = ("bringup electrical checks cli ddr fpga-check fpga intent layers layout power release revision "
          "rockchip schematic sensitive speed stackup").split()


def resources():
    return (["SKILL.md", "SOURCES.md", "agents/openai.yaml", "assets/pcb-rules.md", "assets/review.md",
             "scripts/probe.js", "scripts/vendor/LICENSE"]
            + ["scripts/" + name + ".py" for name in MODULES]
            + ["references/" + name + ".md" for name in TOPICS]
            + ["assets/selftest/" + name for name in SAMPLES + UART + SPI + USB + HARNESS + CLOCK + PAIRS + SERIES + [
                "drill-near.epcb2", "drill-limit.epcb2",
                "text-path.json", "text-path-tee.json", "text-path-boxes.json",
                "text-direct.json", "text-boxes.json",
                "gap-sheet.json", "gap-board.json", "gap-fixed.json",
                "label-sch.json", "label-pads.json", "label-fixed.json", "label-links.csv",
                "via-near.epcb2", "via-limit.epcb2",
                "tee-corner.json", "tee-retry.json", "tee-retry-order.json",
                "lead.json", "lead-blocked.json", "lead-order.json",
                "length.epcb2", "length-ok.epcb2", "length.json", "skew.json", "skew.epcb2",
                "uart-case.json", "tee.json", "usb-links.csv", "spi-links.csv",
                "usb-map.csv", "usb-map-sch.json", "usb-map-swap.json"]])


def inspect_package():
    missing = []
    for item in resources():
        path = ROOT / item
        if not path.is_file() or path.stat().st_size == 0:
            missing.append(item)
        elif path.suffix == ".py":
            compile(path.read_bytes(), item, "exec")
    if missing:
        raise ValueError("文件缺失或为空，请重新解压完整目录 " + "、".join(missing))
    header = (ROOT / "SKILL.md").read_text(encoding="utf-8-sig").splitlines()
    if (header[:1] != ["---"] or "---" not in header[1:]
            or "name: jlceda-design" not in header[1:header.index("---", 1)]
            or not any(s.startswith("description: ") and s[13:].strip()
                       for s in header[1:header.index("---", 1)])):
        raise ValueError("SKILL.md 入口需要 jlceda-design 名称和非空描述")
    return {"files": len(resources())}


def sample(name):
    import native
    return native.decoder.decode((DATA / name).read_text(encoding="utf-8-sig"))


def schematic():
    import native
    import wire_contacts
    src = (DATA / "neighbor.esch2").read_bytes()
    copy, info = native.reroute_plan(src, sample("reroute.json"), avoid_lines=True)
    rows = dict(native.records(copy))
    groups = native.wire_groups.inspect(rows.items())
    contacts = wire_contacts.inspect(rows)
    if not (info["net"] == "LED_A" and info["length"] == 36 and info["bends"] == 4
            and groups["status"] == "connected" and groups["groups"] == 2
            and contacts["status"] == "clear" and contacts["crossing_count"] == 0
            and copy.splitlines()[5:9] == src.splitlines()[5:9]):
        raise ValueError("绕线未复现，请检查 neighbor.esch2、reroute.json 与规划脚本")
    return {"length": info["length"], "bends": info["bends"], "crossings": contacts["crossing_count"]}


def handoff():
    import check
    report = check.compare_handoff([DATA / name for name in ("expected.csv", "wrong.csv", "pcb-wrong.csv")])
    expected = dict(ref="D1", pin="2", expected="LED_A", schematic="GND", pcb="GND", type="shared_deviation")
    if report["differences"] != [expected] or report["matching_pins"] != 5:
        raise ValueError("应且只应发现 D1.2 共同错接 GND，请核对三份 CSV 与 check.py")
    return report["differences"][0]


def pcb():
    import native
    args = SimpleNamespace(alternatives_mil=["11", "12", "13", "14", "15"],
                           min_clearance_mil="6", min_via_clearance_mil="7")
    result = native.width_options((DATA / "widths.epcb2").read_bytes(), sample("change.json"),
                                  args, sample("budget.json"))
    choices = result["options"]
    if not (result["status"] == "alternatives_only" and result["passing_mil"] == ["12", "13", "14"]
            and choices[0]["failed"] == ["dc_budget"] and choices[-1]["failed"] == ["via_clearance"]
            and choices[-1]["nearest"]["via_clearance"]["after_mil"] == 6):
        raise ValueError("线宽比较未复现，请核对 widths.epcb2、change.json、budget.json 和净距计算")
    return {"passing_mil": result["passing_mil"], "target_gap_mil": choices[-1]["nearest"]["via_clearance"]["after_mil"]}


def main():
    parser = argparse.ArgumentParser(description="检查安装文件并离线试跑三个教学案例")
    parser.add_argument("--json", action="store_true", help="输出机器可读结果")
    args = parser.parse_args()
    results = {}
    tasks = [("package", inspect_package), ("schematic", schematic), ("handoff", handoff), ("pcb", pcb)]
    for key, task in tasks:
        try:
            results[key] = task()
        except (OSError, csv.Error, ValueError, TypeError, LookupError, ArithmeticError, ImportError, SyntaxError) as exc:
            detail = str(exc).replace(str(ROOT), ".")[:600]
            if args.json:
                print(json.dumps(dict(status="failed", stage=key, error=detail), ensure_ascii=False))
            else:
                print(f"FAIL  {key}  {detail}")
            return 1
    if args.json:
        print(json.dumps(dict(status="passed", scope="offline_samples_only", **results), ensure_ascii=False))
    else:
        print(f"安装文件  {results['package']['files']} 项齐全，Python 语法检查通过")
        line, pin, board = (results[k] for k in ("schematic", "handoff", "pcb"))
        print(f"原理图    LED_A 绕开 GND，路径长 {line['length']}，{line['bends']} 个折点，{line['crossings']} 处交叉")
        print(f"转板核对  识别出预设错误，{pin['ref']}.{pin['pin']} 在原理图和 PCB 均误接 {pin['pcb']}")
        print(f"PCB       {'、'.join(board['passing_mil'])} mil 满足样例条件，16 mil 过孔净距不足")
        print("PASS 3/3  仅限离线教学样例，未调用客户端、检查真实工程或运行 DRC")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
