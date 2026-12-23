"""只读核对嘉立创导出文件，使用 Python 3.9 及以上版本的标准库。"""
import argparse
import csv
import io
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    data = path.read_bytes()
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    result = data.decode(encoding)
    require("\x00" not in result, f"{path.name}: 文件应为 UTF-8 或带字节序标记的 UTF-16")
    return result


def table(path):
    text = read(path)
    delim = "\t" if "\t" in text.partition("\n")[0] else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delim, strict=True)
    fields = [key.strip() for key in next(reader, [])]
    require(fields and all(fields) and len(fields) == len(set(fields)),
            f"{path.name}: 表头缺失或存在重名列")
    rows = []
    for row in reader:
        if not row or (len(row) == 1 and not row[0].strip()):
            continue
        require(len(row) == len(fields), f"{path.name}:{reader.line_num}: 字段数与表头不符")
        rows.append(dict(zip(fields, (value.strip() for value in row))))
    require(rows, f"{path.name}: 表内没有记录")
    return rows


def column(row, *names, optional=False):
    found = [key for key in names if key in row]
    require(len(found) == 1 or (not found and optional),
            f"应从 {names} 中识别出一列，实际识别到 {found}")
    return found[0] if found else None


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"JSON 键重复： {key}")
        obj[key] = value
    return obj


def enet_rows(path):
    root = json.loads(read(path), object_pairs_hook=unique_object)
    require(isinstance(root, dict) and isinstance(root.get("components"), dict),
            "未找到嘉立创网表的 components 对象")
    for uid, component in root["components"].items():
        require(isinstance(component, dict) and isinstance(component.get("props"), dict),
                f"{uid}: 缺少器件属性 props")
        ref = component["props"].get("Designator")
        pins = component.get("pinInfoMap")
        require(isinstance(pins, dict) and pins, f"{uid}: 引脚表 pinInfoMap 缺失或为空")
        for key, pin in pins.items():
            require(isinstance(pin, dict) and "net" in pin, f"{uid}.{key}: 缺少网络字段 net")
            number = pin.get("number", key)
            require(isinstance(number, (str, int)) and not isinstance(number, bool),
                    f"{uid}.{key}: 引脚编号无效")
            yield ref, str(number), pin["net"]


def csv_pins(path):
    rows = table(path)
    first = rows[0]
    net = column(first, "net", "网络")
    if "焊盘" in first and "焊盘数" in first:
        for row in rows:
            pads = [p.strip() for p in row["焊盘"].split(",")]
            require(row[net] and len(pads) == int(row["焊盘数"]),
                    f"{row[net]}: 网络名为空或焊盘数不符")
            for pad in pads:
                require(pad.count(".") == 1, f"无法解析焊盘 {pad}，请使用 ref,pin,net 三列")
                ref, pin = pad.split(".")
                yield ref, pin, row[net]
    else:
        ref = column(first, "ref", "位号")
        pin = column(first, "pin", "引脚")
        for row in rows:
            yield row[ref], row[pin], row[net]


def pins(path, physical):
    result, counts = {}, defaultdict(int)
    if physical:
        require(path.suffix.lower() in {".csv", ".tsv"}, "实体焊盘比较需要两份焊盘表")
    source = enet_rows if path.suffix.lower() in {".enet", ".json"} else csv_pins
    for ref, number, net in source(path):
        require(all(isinstance(x, str) and x.strip() for x in (ref, number))
                and isinstance(net, str), f"位号、引脚或网络无效： {ref!r}, {number!r}, {net!r}")
        key = (ref.strip(), number.strip())
        if key in result:
            require(physical, f"{path.name}: 引脚 {key} 重复，请核对多单元器件和焊盘映射")
            require(result[key] == net.strip(), f"{path.name}: 焊盘 {key} 的网络不一致")
        result[key] = net.strip()
        counts[key] += 1
    require(any(result.values()), f"{path.name}: 未发现已分配网络的引脚")
    return result, counts


def groups(source, other):
    links = defaultdict(set)
    for key, net in source.items():
        if net and other.get(key):
            links[net].add(other[key])
    return {n: sorted(links[n]) for n in sorted(links) if len(links[n]) > 1}


def check_nets(args):
    before, n1 = pins(args.expected, args.physical)
    after, n2 = pins(args.actual, args.physical)
    changes = []
    for ref, number in sorted(before.keys() | after.keys()):
        key = (ref, number)
        if before.get(key) != after.get(key) or n1.get(key) != n2.get(key):
            change = dict(ref=ref, pin=number, expected=before.get(key), actual=after.get(key))
            if args.physical:
                change.update(expected_pads=n1.get(key, 0), actual_pads=n2.get(key, 0))
            changes.append(change)
    metrics = {}
    if args.physical:
        metrics.update(expected_pads=sum(n1.values()), actual_pads=sum(n2.values()),
                       repeated_actual=[dict(ref=r, pin=p, count=count)
                                        for (r, p), count in sorted(n2.items()) if count > 1])
    return dict(**metrics, expected_pins=len(before), actual_pins=len(after),
                expected_nets=len(set(before.values()) - {""}),
                actual_nets=len(set(after.values()) - {""}),
                blank_actual_pins=sorted(k for k, v in after.items() if not v),
                split_candidates=groups(before, after), merge_candidates=groups(after, before),
                differences=changes)


def designator(ref):
    require(re.fullmatch(r"[^\s,;，、；=]+", ref) and not re.search(r"\d[-~…:–—]", ref),
            f"位号无效或位号范围未展开： {ref!r}")
    return ref.upper()


def number(value, ref):
    n = float(value)
    require(math.isfinite(n), f"{ref}: 数值 {value} 无效")
    return n


def parts(path, placement, unit=None):
    rows = table(path)
    head = rows[0]
    ref_col = column(head, "Designator", "位号", "ref")
    footprint = column(head, "Footprint", "封装", "footprint")
    part = column(head, "Supplier Part", "立创编号", "商城编号", "LCSC", optional=True)
    if placement:
        x = column(head, "Mid X", "原点X_mm", "X_mm", "x")
        y = column(head, "Mid Y", "原点Y_mm", "Y_mm", "y")
        side = column(head, "Layer", "正反面", "面别", "side")
        angle = column(head, "Rotation", "EDA角度", "角度", "rotation")
        units = set()
    else:
        qty = column(head, "Quantity", "数量", "装用数", "qty")
    result = {}
    for i, row in enumerate(rows, 2):
        refs = [row[ref_col]] if placement else re.split(r"[\s,;，、；]+", row[ref_col])
        require(row[footprint], f"{path.name}:{i}: 封装为空")
        if placement:
            ref = refs[0]
            require(row[side].lower() in {"t", "b", "top", "bottom", "顶面", "底面", "正面", "背面"},
                    f"{ref}: 无法识别面别 {row[side]}")
            number(row[angle], ref)
            for field in (x, y):
                value = row[field].lower()
                suffix = re.search(r"(mm|mil)$", value)
                if field.endswith("_mm"):
                    units.add("mm")
                if suffix:
                    units.add(suffix.group())
                    value = value[:suffix.start()]
                elif not field.endswith("_mm"):
                    require(unit, f"{ref}: 无单位坐标须指定 --unit mm 或 --unit mil")
                number(value, ref)
        else:
            require(int(row[qty]) == len(refs), f"{path.name}:{i}: 数量与位号列表 {refs} 不符")
        for ref in refs:
            key = designator(ref)
            require(key not in result, f"{path.name}: 重复位号 {ref}")
            result[key] = (row[footprint], row.get(part, ""))
    if placement:
        if unit:
            units.add(unit)
        require(len(units) == 1, f"坐标单位不一致： {sorted(units)}")
        return result, units.pop()
    return result


def check_assembly(args):
    bom = parts(args.bom, False)
    cpl, unit = parts(args.placement, True, args.unit)
    differences, exclusions = [], []
    for label, allowed, extras in (("bom_only", args.bom_only, bom.keys() - cpl.keys()),
                                   ("placement_only", args.placement_only, cpl.keys() - bom.keys())):
        remaining = set(extras)
        for item in allowed:
            raw, _, reason = item.partition("=")
            ref = designator(raw)
            require(ref in remaining and reason.strip(), f"无效或已过期的 {label} 例外： {item}")
            exclusions.append(dict(type=label, ref=ref, reason=reason.strip()))
            remaining.remove(ref)
        differences.extend(dict(type=label, ref=ref) for ref in sorted(remaining))
    common = sorted(bom.keys() & cpl.keys())
    require(common, "两表没有相同位号")
    checked = 0
    for ref in common:
        for i, field in enumerate(("footprint", "supplier_part")):
            left, right = bom[ref][i], cpl[ref][i]
            if field == "supplier_part":
                if not (left and right):
                    continue
                checked += 1
            if left != right:
                differences.append(dict(type=field, ref=ref, bom=left, placement=right))
    return dict(bom_refs=len(bom), placement_refs=len(cpl), shared_refs=len(common),
                supplier_parts_compared=checked, coordinate_unit=unit,
                exclusions=exclusions, differences=differences)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    net = sub.add_parser("nets", help="比较 .enet 网表或含位号、引脚、网络的 CSV 文件")
    net.add_argument("expected", type=Path)
    net.add_argument("actual", type=Path)
    net.add_argument("--physical", action="store_true",
                     help="按引脚对比两份 CSV 或 TSV 中的实体焊盘数")
    assembly = sub.add_parser("assembly", help="核对装配物料清单与贴片坐标表")
    assembly.add_argument("bom", type=Path)
    assembly.add_argument("placement", type=Path)
    assembly.add_argument("--unit", choices=["mm", "mil"], help="未注明单位的坐标所用单位")
    for option in ("--bom-only", "--placement-only"):
        assembly.add_argument(option, metavar="REF=REASON", action="append", default=[])
    args = parser.parse_args()
    try:
        a, b = (args.expected, args.actual) if args.mode == "nets" else (args.bom, args.placement)
        require(not a.samefile(b), "需要两个不同的输入文件")
        report = check_nets(args) if args.mode == "nets" else check_assembly(args)
        status = int(bool(report["differences"]))
        report.update(mode=args.mode, inputs=[str(a), str(b)], match=(status == 0))
    except (OSError, ValueError, csv.Error) as exc:
        report = dict(mode=args.mode, match=False, error=str(exc))
        status = 2
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return status


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
