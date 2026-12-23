"""Compact offline checks. Preserve raw results with --report NEW_FILE."""
import argparse
import csv
import json
import sys
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True
import bounds
from vendor import check_exports as exports, check_wires as wires


def compare_fitted(args, report):
    # The native fitted list includes hand-loaded parts, just as the BOM does.
    expected = exports.parts(args.fitted, False)
    actual = exports.parts(args.bom, False)
    placed, _ = exports.parts(args.placement, True, args.unit)
    report["fitted_refs"] = len(expected)
    report["fitted_part_checked"] = 0
    for ref in sorted(expected.keys() | actual.keys()):
        a, b = expected.get(ref), actual.get(ref)
        if not a or not b or a[0] != b[0] or (a[1] and b[1] and a[1] != b[1]):
            report["differences"].append(dict(type="fitted_vs_bom", ref=ref, fitted=a, bom=b))
        if a and b and a[1]:
            c = placed.get(ref)
            if b[1] or (c and c[1]):
                report["fitted_part_checked"] += 1
            if not b[1] and c and c[1] and c[1] != a[1]:
                report["differences"].append(dict(type="fitted_vs_placement", ref=ref,
                                                  fitted=a[1], placement=c[1]))


def compare_handoff(paths):
    """Compare logical pins. A missing key (None) differs from a blank net ("")."""
    target, sch, pcb = (exports.pins(path, False)[0] for path in paths)
    keys = target.keys() | sch.keys() | pcb.keys()
    changes = []
    counts = dict(pcb_only=0, schematic_only=0, shared_deviation=0, all_different=0)
    for key in sorted(keys):
        expected, schematic, board = target.get(key), sch.get(key), pcb.get(key)
        if expected == schematic == board:
            continue
        if expected == schematic:
            kind = "pcb_only"
        elif expected == board:
            kind = "schematic_only"
        elif schematic == board:
            kind = "shared_deviation"
        else:
            kind = "all_different"
        counts[kind] += 1
        changes.append(dict(ref=key[0], pin=key[1], expected=expected,
                            schematic=schematic, pcb=board, type=kind))
    return dict(expected_pins=len(target), schematic_pins=len(sch), pcb_pins=len(pcb),
                union_pins=len(keys), matching_pins=len(keys) - len(changes),
                blank_pins=sorted(k for k in keys if "" in (target.get(k), sch.get(k), pcb.get(k))),
                differences=changes, **counts)


def run(args):
    if args.mode in ("wires", "bounds"):
        paths = [args.plan]
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"),
                          object_pairs_hook=wires.unique, parse_float=Decimal,
                          parse_int=Decimal, parse_constant=Decimal)
        report = bounds.analyze(plan) if args.mode == "bounds" else wires.analyze(plan)
        failed = not report["geometry_ok"]
    else:
        if args.mode == "handoff":
            paths = [args.expected, args.schematic, args.pcb]
        elif args.mode == "nets":
            paths = [args.expected, args.actual]
        else:
            paths = [args.bom, args.placement] + ([args.fitted] if args.fitted else [])
        for i, f in enumerate(paths):
            for other in paths[:i]:
                exports.require(not f.samefile(other), "需要独立输入，不能重复使用同一文件")
        if args.mode == "nets":
            report = exports.check_nets(args)
        elif args.mode == "handoff":
            report = compare_handoff(paths)
        else:
            report = exports.check_assembly(args)
            if args.fitted:
                compare_fitted(args, report)
        failed = bool(report["differences"])
        report["match"] = not failed
    report.update(mode=args.mode, inputs=[str(p) for p in paths])
    return report, int(failed)


def brief(report, limit):
    result = {}
    for key, value in report.items():
        if key == "inputs":
            continue
        if isinstance(value, (list, dict)):
            result[key + "_count"] = len(value)
            if value and limit:
                sample = list(value)[:limit] if isinstance(value, dict) else value[:limit]
                result[key + "_sample"] = sample
        else:
            result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("--report", type=Path, help="完整 JSON，必须为新文件")
    options.add_argument("--limit", type=int, default=3, help="每类示例数，默认 3")
    sub = parser.add_subparsers(dest="mode", required=True)
    wire = sub.add_parser("wires", parents=[options])
    wire.add_argument("plan", type=Path)
    boxes = sub.add_parser("bounds", parents=[options], help="原理图或 PCB 外框、越界与禁布预检")
    boxes.add_argument("plan", type=Path)
    net = sub.add_parser("nets", parents=[options])
    net.add_argument("expected", type=Path)
    net.add_argument("actual", type=Path)
    net.add_argument("--physical", action="store_true")
    handoff = sub.add_parser("handoff", parents=[options], help="转板时逐脚核对预期、原理图和 PCB")
    handoff.add_argument("expected", type=Path, help="独立预期表")
    handoff.add_argument("schematic", type=Path, help="原理图网表")
    handoff.add_argument("pcb", type=Path, help="PCB 逻辑针网表")
    asm = sub.add_parser("assembly", parents=[options])
    asm.add_argument("bom", type=Path)
    asm.add_argument("placement", type=Path)
    asm.add_argument("--unit", choices=("mm", "mil"))
    asm.add_argument("--fitted", type=Path, help="独立的原生应装集合，表头同 BOM")
    for flag in ("--bom-only", "--placement-only"):
        asm.add_argument(flag, action="append", default=[], metavar="REF=REASON")
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("--limit must be nonnegative")
    try:
        full, code = run(args)
        result = brief(full, args.limit)
        if args.report:
            with args.report.open("x", encoding="utf-8") as f:
                json.dump(full, f, ensure_ascii=False, indent=2, allow_nan=False)
                f.write("\n")
            result["report"] = str(args.report)
    except (OSError, ValueError, csv.Error, ArithmeticError) as exc:
        result, code = {"mode": args.mode, "error": str(exc)}, 2
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
