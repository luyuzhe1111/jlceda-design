"""Compact offline checks. Preserve raw results with --report NEW_FILE."""
import argparse
from collections import Counter, defaultdict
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


def read_nc(path):
    """Read independent, pin-specific design declarations. No wildcard exceptions."""
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=wires.unique)
    exports.require(isinstance(data, dict) and set(data) == {"version", "pins"}
                    and type(data["version"]) is int and data["version"] == 1
                    and isinstance(data["pins"], list), "NC 清单需要 version 1 和 pins 数组")
    declarations = {}
    for row in data["pins"]:
        exports.require(isinstance(row, dict) and set(row) == {"ref", "pin", "reason", "source"}
                        and all(isinstance(v, str) and v.strip() and v.strip() == v for v in row.values()),
                        "NC 清单每条须有非空字符串 ref、pin、reason 和 source，不能带首尾空白")
        key = (row["ref"], row["pin"])
        exports.require(key not in declarations, "NC 清单中位号与脚号重复")
        declarations[key] = row
    return declarations


def pin_permutations(changes, target, sch, pcb):
    """Find closed label permutations per device and deviation side, without guessing signal roles."""
    # Count logical pins, including unchanged pins and every net on a conflicting pad group.
    occurrences = [Counter((ref, net) for (ref, _), value in table.items()
                           for net in (value if isinstance(value, list) else [value]) if net)
                   for table in (target, sch, pcb)]
    by_net = {}
    for row in changes:
        kind = row["type"]
        if (kind not in ("schematic_only", "pcb_only", "shared_deviation")
                or row.get("nc_issue") or row.get("expected_pads") != row.get("actual_pads")):
            continue
        ref, pin = row["ref"], row["pin"]
        want = row["expected"]
        seen = row["pcb"] if kind == "pcb_only" else row["schematic"]
        if not want or not seen or any(c[ref, n] != 1 for c in occurrences for n in (want, seen)):
            continue
        by_net[ref, kind, want] = pin, seen

    # Unique labels imply in/out degree <= 1. A walk can only close at its own start.
    # Rows arrive sorted by ref and pin, so the first pin anchors each cycle.
    visited = set()
    pairs, cycles = [], []
    for start in by_net:
        if start in visited:
            continue
        ref, kind, _ = start
        current = start
        pins, names = [], []
        while current in by_net and current not in visited:
            visited.add(current)
            pin, seen = by_net[current]
            pins.append(pin)
            names.append(current[2])
            current = ref, kind, seen
        if current == start and len(pins) >= 2:
            group = dict(ref=ref, type=kind, pins=pins, expected=names, observed=names[1:]+names[:1])
            (pairs if len(pins) == 2 else cycles).append(group)
    return pairs, cycles


def compare_handoff(paths, physical=False, require_pair=False, declarations=None):
    """Check each logical pin once, optionally checking the number of physical pads too."""
    target, counts = exports.pins(paths[0], physical)
    exports.require(physical or not require_pair, "--require-pair 需要配合 --physical 使用")
    metrics = dict(pcb_only=0, schematic_only=0, shared_deviation=0, all_different=0)
    if physical:
        import pad_snapshot
        snapshot = json.loads(paths[2].read_text(encoding="utf-8-sig"), object_pairs_hook=wires.unique)
        groups = pad_snapshot.group(snapshot)
        import schematic_snapshot
        sch, metrics["pairing"] = schematic_snapshot.handoff(paths[1], snapshot, require_pair)
        pcb = {}
        for key, pads in groups.items():
            names = sorted({pad["net"] for pad in pads})
            pcb[key] = names[0] if len(names) == 1 else names
        metrics.update(expected_pads=sum(counts.values()), actual_pads=snapshot["padCount"],
                       pad_count_mismatches=0, pad_net_conflicts=0, matching_logical_pins=0,
                       blank_pads=sum(p["net"] == "" for pads in groups.values() for p in pads))
    else:
        sch = exports.pins(paths[1], False)[0]
        pcb = exports.pins(paths[2], False)[0]
    keys = target.keys() | sch.keys() | pcb.keys()
    if declarations is not None:
        keys.update(declarations)
        metrics.update(nc_declared=len(declarations), nc_matched=0, nc_issues=0,
                       nc_records=[declarations[k] for k in sorted(declarations)])
    changes, blanks = [], []
    for key in sorted(keys):
        expected, schematic, board = target.get(key), sch.get(key), pcb.get(key)
        if "" in (expected, schematic, board) or (isinstance(board, list) and "" in board):
            blanks.append(key)
        same = expected is not None and expected == schematic == board
        detail = {}
        nc_issue = None
        if declarations is not None:
            if key in declarations:
                if None in (expected, schematic, board):
                    nc_issue = "nc_missing"
                elif not (expected == schematic == board == ""):
                    nc_issue = "nc_connected"
                else:
                    metrics["nc_matched"] += 1
            elif same and expected == "":
                nc_issue = "nc_undocumented"
            if nc_issue:
                metrics["nc_issues"] += 1
                detail["nc_issue"] = nc_issue
        if physical:
            rows = groups.get(key, [])
            want, have = counts.get(key, 0), len(rows)
            metrics["pad_count_mismatches"] += int(want != have)
            metrics["matching_logical_pins"] += int(same)
            if same and want == have and not nc_issue:
                continue
            detail.update(expected_pads=want, actual_pads=have,
                          pad_sample=[dict(id=p["id"], net=p["net"]) for p in rows[:3]])
        elif same and not nc_issue:
            continue
        if same and physical and want != have:
            kind = "pad_count"
        elif same or (expected is None and schematic is None and board is None):
            kind = nc_issue
        elif isinstance(board, list):
            kind = "pad_net_conflicts"
        elif expected == schematic:
            kind = "pcb_only"
        elif expected == board:
            kind = "schematic_only"
        elif schematic == board:
            kind = "shared_deviation"
        else:
            kind = "all_different"
        if kind != "pad_count" and kind != nc_issue:
            metrics[kind] += 1
        changes.append(dict(ref=key[0], pin=key[1], expected=expected, schematic=schematic,
                            pcb=board, type=kind, **detail))
    pairs, cycles = pin_permutations(changes, target, sch, pcb)
    return dict(expected_pins=len(target), schematic_pins=len(sch), pcb_pins=len(pcb),
                union_pins=len(keys), matching_pins=len(keys) - len(changes),
                blank_pins=blanks, differences=changes,
                swap_candidates=pairs, cycle_candidates=cycles, **metrics)


def partition_delta(source, other, comparable):
    """Count separated unordered pairs by partition sizes, without enumerating pairs."""
    partitions = defaultdict(dict)
    sizes = Counter()
    for key in comparable:
        net, peer = source[key], other[key]
        sizes[net] += 1
        partitions[net].setdefault(peer, key)
    changes = []
    cells = Counter((source[k], other[k]) for k in comparable)

    def pairs(n):
        return n * (n - 1) // 2

    for net, bins in sorted(partitions.items()):
        if len(bins) < 2:
            continue
        names = sorted(bins)
        delta = pairs(sizes[net]) - sum(pairs(cells[net, name]) for name in names)
        witness = [dict(ref=bins[name][0], pin=bins[name][1], other_net=name)
                   for name in names[:2]]
        changes.append(dict(net=net, pins=sizes[net], partitions=len(bins),
                            affected_pairs=delta, witness=witness))
    return changes, cells


def compare_topology(before, after):
    """Compare named logical pin sets. Never promote a rename to a passing result."""
    keys = sorted(before.keys() | after.keys())
    comparable, excluded, differences = [], [], []
    for ref, pin in keys:
        key = ref, pin
        a, b = before.get(key), after.get(key)
        if a and b:
            comparable.append(key)
        else:
            excluded.append(dict(ref=ref, pin=pin, expected=a, actual=b))
        if a != b:
            differences.append(dict(ref=ref, pin=pin, expected=a, actual=b))
    splits, cells = partition_delta(before, after, comparable)
    merges, _ = partition_delta(after, before, comparable)
    old, new = Counter(before.values()), Counter(after.values())
    renames, reused = [], []
    for (a, b), n in sorted(cells.items()):
        if a != b and n == old[a] == new[b]:
            # Every member, including those outside the comparable subset, must agree.
            group = dict(expected=a, actual=b, pins=n)
            (reused if a in new or b in old else renames).append(group)
    return dict(expected_pins=len(before), actual_pins=len(after), comparable_pins=len(comparable),
                excluded=excluded, differences=differences, splits=splits, merges=merges,
                lost_pairs=sum(x["affected_pairs"] for x in splits),
                gained_pairs=sum(x["affected_pairs"] for x in merges),
                rename_candidates=renames, reused_labels=reused)


def read_endpoints(path, physical):
    """Read a logical net per pin and, in physical mode, retain pad multiplicity."""
    counts = None
    if physical and path.suffix.lower() == ".json":
        import pad_snapshot
        data = json.loads(exports.read(path), object_pairs_hook=exports.unique_object)
        pin_nets, counts = {}, {}
        for key, pads in pad_snapshot.group(data).items():
            nets = {pad["net"] for pad in pads}
            exports.require(len(nets) == 1, f"{key[0]}.{key[1]} 同号焊盘异网，请先复核映射")
            pin_nets[key] = nets.pop()
            counts[key] = len(pads)
        exports.require(any(pin_nets.values()), "没有已分配网络的焊盘")
    elif not physical and path.suffix.lower() in (".enet", ".json"):
        import schematic_snapshot
        data = json.loads(exports.read(path), object_pairs_hook=exports.unique_object)
        pin_nets = schematic_snapshot.pins(data)
    else:
        exports.require(path.suffix.lower() in (".csv", ".tsv"),
                        "请用逻辑网表 .enet/.json、焊盘快照 .json 加 --physical，或 CSV/TSV")
        pin_nets, counts = exports.pins(path, physical)

    return pin_nets, counts


def check_links(plan, path, physical):
    """Compare whole selected pin groups without equating group names to net labels."""
    exports.require(plan.suffix.lower() in (".csv", ".tsv"), "引脚分组需要 CSV 或 TSV")
    expected = {}
    for row in exports.table(plan):
        exports.require(set(row) == {"ref", "pin", "group"} and all(row.values()),
                        "分组表需要非空的 ref、pin、group 三列")
        key = row["ref"], row["pin"]
        exports.require(key not in expected, f"分组表重复指定 {key[0]}.{key[1]}")
        expected[key] = row["group"]
    sizes = Counter(expected.values())
    exports.require(all(n >= 2 for n in sizes.values()), "每组至少需要两个不同逻辑脚")
    actual, counts = read_endpoints(path, physical)
    present = sorted(k for k in expected if actual.get(k))
    touched = {actual[k] for k in present}
    extras = {k for k, net in actual.items() if net in touched and k not in expected}
    differences = []
    for key in sorted((expected.keys() - set(present)) | extras):
        kind = "unlisted" if key in extras else "blank" if key in actual else "missing"
        item = dict(type=kind, ref=key[0], pin=key[1], group=expected.get(key), net=actual.get(key))
        if physical:
            item["pads"] = counts.get(key, 0)
        differences.append(item)

    # Compare only declared, named endpoints. Unlisted members on any selected net
    # are counted separately and prevent it from matching a complete group.
    splits, cells = partition_delta(expected, actual, present)
    merges, _ = partition_delta(actual, expected, present)
    for kind, changes in [("split", splits), ("merge", merges)]:
        for change in changes:
            name = "group" if kind == "split" else "net"
            other = "net" if kind == "split" else "group"
            witnesses = []
            for pin in change["witness"]:
                key = pin["ref"], pin["pin"]
                row = dict(ref=key[0], pin=key[1])
                row[other] = pin["other_net"]
                if physical:
                    row["pads"] = counts[key]
                witnesses.append(row)
            differences.append({"type": kind, name: change["net"], "witness": witnesses,
                                "affected_pairs": change["affected_pairs"]})
    members = []
    for key in sorted(expected.keys() | extras):
        item = dict(ref=key[0], pin=key[1], group=expected.get(key), net=actual.get(key))
        if physical:
            item["pads"] = counts.get(key, 0)
        members.append(item)
    totals = Counter(actual.values())
    matched = [dict(group=g, net=n, pins=count) for (g, n), count in sorted(cells.items())
               if count == sizes[g] == totals[n]]
    return dict(scope="selected groups only, exact logical membership, not copper or net names",
                groups=len(sizes), selected_pins=len(expected), comparable_pins=len(present),
                outside_pins=len(actual.keys() - expected.keys() - extras),
                split_groups=len(splits), merged_nets=len(merges), unlisted_pins=len(extras),
                missing_pins=len(expected.keys() - actual.keys()),
                blank_pins=sum(k in actual and not actual[k] for k in expected),
                matched_groups=matched, differences=differences, link_members=members,
                lost_pairs=sum(x["affected_pairs"] for x in splits),
                gained_pairs=sum(x["affected_pairs"] for x in merges))


def review_two_pin(pin_nets, counts, members):
    """Group by designator, independent of the number of other devices on a net."""
    by_ref = defaultdict(list)
    for key in sorted(pin_nets):
        by_ref[key[0]].append(key)
    candidates = []
    total = comparable = 0
    for ref, keys in by_ref.items():
        # Keep blank pins when determining the number of terminals.
        if len(keys) != 2:
            continue
        total += 1
        a, b = (pin_nets[k] for k in keys)
        if not a or not b:
            continue
        comparable += 1
        if a == b:
            item = dict(ref=ref, pins=[pin for _, pin in keys], net=a,
                        external_pins=len(members[a]) - 2)
            if counts is not None:
                item["pad_counts"] = [counts[k] for k in keys]
            candidates.append(item)
    return dict(two_pin_refs=total, two_pin_comparable=comparable, same_net_pairs=candidates)


def label_audit(members, location):
    """Report Unicode lookalikes. These keys must never be used for connectivity."""
    import unicodedata

    flags, groups = [], []
    buckets = defaultdict(list)
    flagged = set()
    lower = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
    for net in sorted(members):
        parts, changes = [], []
        for pos, ch in enumerate(net, 1):
            category = unicodedata.category(ch)
            if category in ("Cc", "Cf", "Zl", "Zp"):
                kind, mapped = "control_or_format", ""
            elif category == "Zs" and ch != " ":
                kind, mapped = "special_space", " "
            elif 0xFF01 <= ord(ch) <= 0xFF5E:
                kind, mapped = "fullwidth", chr(ord(ch)-0xFEE0)
            elif ord(ch) in (0x2010, 0x2011, 0x2212):
                kind, mapped = "dash", "-"
            else:
                parts.append(ch)
                continue
            parts.append(mapped)
            changes.append(dict(position=pos, code=f"U+{ord(ch):04X}", kind=kind,
                                name=unicodedata.name(ch, "CONTROL"), mapped=mapped))
        key = "".join(parts).translate(lower)
        witness = dict(escaped=ascii(net), pins=len(members[net]), **location(members[net][0]))
        if changes:
            flags.append(dict(witness, changes=changes))
            flagged.add(key)
        if key:
            buckets[key].append(witness)
    for key, entries in buckets.items():
        if key in flagged and len(entries) > 1:
            groups.append(dict(spellings=entries))
    return dict(label_flags=flags, label_groups=groups)


def endpoint_review(path, physical, *, device_peers=False, two_pin=False, audit_labels=False):
    """Count logical endpoints by exact net label in one export. Never infer copper continuity."""
    pin_nets, counts = read_endpoints(path, physical)
    members = defaultdict(list)
    for key, net in sorted(pin_nets.items()):
        members[net].append(key)

    def location(key):
        item = dict(ref=key[0], pin=key[1])
        if physical:
            item["pads"] = counts[key]
        return item

    blanks = [location(k) for k in members.pop("", [])]
    singletons, variants, local = [], [], []
    labels = defaultdict(list)
    lower = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
    for net, keys in sorted(members.items()):
        if len(keys) == 1:
            singletons.append(dict(net=net, **location(keys[0])))
        elif device_peers and all(ref == keys[0][0] for ref, _ in keys):
            # A reversible connector may have two distinct pins and still lack a board-side peer.
            item = dict(net=net, ref=keys[0][0], pin_count=len(keys), pins=[pin for _, pin in keys])
            if physical:
                item["pad_counts"] = [counts[key] for key in keys]
            local.append(item)
        if not net.startswith("$"):
            labels[net.translate(lower)].append(net)
    # Keep one witness per exact spelling. Never collapse the electrical groups.
    for names in labels.values():
        if len(names) > 1:
            variants.append([dict(net=n, pins=len(members[n]), **location(members[n][0])) for n in names])
    result = dict(logical_pins=len(pin_nets), named_nets=len(members), singletons=singletons,
                  case_variants=variants, blank_pins=blanks,
                  review_needed=bool(singletons or variants or blanks or local))
    if audit_labels:
        result.update(label_audit(members, location))
        if result["label_flags"]:
            result["review_needed"] = True
    if two_pin:
        result.update(review_two_pin(pin_nets, counts if physical else None, members))
        if result["same_net_pairs"]:
            result["review_needed"] = True
    if device_peers:
        result["single_device_nets"] = local
    if physical:
        result["physical_pads"] = sum(counts.values())
    return result


def run(args):
    if args.mode == "endpoints":
        paths = [args.export]
        report = endpoint_review(args.export, args.physical, device_peers=getattr(args, "device_peers", False),
                                 two_pin=getattr(args, "two_pin", False),
                                 audit_labels=getattr(args, "label_audit", False))
        failed = report["review_needed"]
    elif args.mode in ("wires", "bounds"):
        paths = [args.plan]
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"),
                          object_pairs_hook=wires.unique, parse_float=Decimal,
                          parse_int=Decimal, parse_constant=Decimal)
        if args.mode == "bounds":
            report = bounds.analyze(plan, **{k: getattr(args, k, None)
                                             for k in ("item_gap", "keepout_gap", "edge_gap")})
        else:
            report = wires.analyze(plan)
        failed = not report["geometry_ok"]
        text_boxes = getattr(args, "text_boxes", None)
        if args.mode == "wires" and text_boxes is not None:
            import wire_text
            exports.require(not args.plan.samefile(text_boxes), "请单独提供文字外框文件")
            paths.append(text_boxes)
            spec = json.loads(text_boxes.read_text(encoding="utf-8-sig"), object_pairs_hook=wires.unique,
                              parse_float=Decimal, parse_int=Decimal, parse_constant=Decimal)
            report.update(wire_text.inspect(plan, spec))
            failed = failed or not report["text_ok"]
    else:
        if args.mode == "harness":
            paths = [args.plan, args.continuity, args.sch_a, args.pads_a, args.sch_b, args.pads_b]
        elif args.mode in ("handoff", "pin-map", "polarity"):
            paths = [args.expected, args.schematic, args.pcb]
            if args.mode == "polarity" and getattr(args, "series", None):
                paths.append(args.series)
            nc_list = getattr(args, "nc_list", None)
            if nc_list:
                paths.append(nc_list)
        elif args.mode in ("nets", "topology", "links"):
            paths = [args.expected, args.actual]
        else:
            paths = [args.bom, args.placement] + ([args.fitted] if args.fitted else [])
        for i, f in enumerate(paths):
            for other in paths[:i]:
                exports.require(not f.samefile(other), "需要独立输入，不能重复使用同一文件")
        if args.mode == "nets":
            report = exports.check_nets(args)
        elif args.mode == "harness":
            import harness
            report = harness.compare(*paths)
        elif args.mode == "polarity":
            import polarity
            report = polarity.compare(*paths)
        elif args.mode == "pin-map":
            import pin_map
            report = pin_map.compare(*paths)
        elif args.mode == "links":
            report = check_links(args.expected, args.actual, args.physical)
        elif args.mode == "topology":
            report = compare_topology(*(exports.pins(p, False)[0] for p in paths))
        elif args.mode == "handoff":
            declarations = read_nc(nc_list) if nc_list else None
            report = compare_handoff(paths, args.physical, args.require_pair, declarations)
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
        if key in ("inputs", "link_members", "mapped_pads", "core_checks", "mount_checks", "pair_checks"):
            continue
        if isinstance(value, (list, dict)):
            result[key + "_count"] = len(value)
            if value and limit:
                sample = list(value)[:limit] if isinstance(value, dict) else value[:limit]
                if key == "single_device_nets":
                    sample = [{k: v[:8] if k in ("pins", "pad_counts") else v for k, v in row.items()}
                              for row in sample]
                if key in ("label_flags", "label_groups"):
                    field = "changes" if key == "label_flags" else "spellings"
                    sample = [dict(row, **{field: row[field][:8], field+"_count": len(row[field])})
                              for row in sample]
                if key == "cycle_candidates":
                    sample = [dict(row, pin_count=len(row["pins"]),
                                   **{k: row[k][:8] for k in ("pins", "expected", "observed")})
                              for row in sample]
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
    wire.add_argument("--text-boxes", type=Path, help="按独立图页文字外框、导线笔画宽度和留白复核可读性")
    boxes = sub.add_parser("bounds", parents=[options], help="原理图或 PCB 外框、越界与禁布预检")
    boxes.add_argument("plan", type=Path)
    boxes.add_argument("--item-gap", help="物体之间的最小外框间距，正数，沿用输入单位")
    boxes.add_argument("--keepout-gap", help="物体到禁区的最小外框间距，正数，沿用输入单位")
    boxes.add_argument("--edge-gap", help="物体到允许区域边缘的最小距离，正数，沿用输入单位")
    pair = sub.add_parser("polarity", parents=[options], help="按独立脚序核对直连或串联差分对的图板极性")
    pair.add_argument("--series", type=Path, help="每条腿各一个两脚串联器件的独立脚号表 CSV/TSV")
    pair.add_argument("expected", type=Path, help="差分收发脚号与来源 CSV/TSV")
    pair.add_argument("schematic", type=Path, help="带图板关联的 enet 快照")
    pair.add_argument("pcb", type=Path, help="同版 PCB 焊盘快照")
    harness = sub.add_parser("harness", parents=[options], help="按两端图板快照及独立导通表核对双板线束及固定、屏蔽脚")
    harness.add_argument("plan", type=Path, help="经确认的一对一线束定义 JSON")
    harness.add_argument("continuity", type=Path, help="独立导通记录 a_pin,b_pin")
    for side in ("a", "b"):
        harness.add_argument("sch_"+side, type=Path, help=side.upper()+" 端关联原理图快照")
        harness.add_argument("pads_"+side, type=Path, help=side.upper()+" 端 PCB 焊盘快照")
    endpoints = sub.add_parser("endpoints", parents=[options], help="单份网表排查单脚网、大小写变体及空网")
    endpoints.add_argument("--label-audit", action="store_true",
                           help="标出控制字符、特殊空格、全角 ASCII 和近似连字符，网名保持独立")
    endpoints.add_argument("--two-pin", action="store_true", help="列出恰有两个脚号且两端同网的位号，需人工确认用途")
    endpoints.add_argument("--device-peers", action="store_true", help="另查多个逻辑脚都属于同一位号的网络")
    endpoints.add_argument("export", type=Path, help="原理图网表、逻辑脚表或实体焊盘表")
    endpoints.add_argument("--physical", action="store_true", help="读取 pads 快照或每实体盘一行的 CSV/TSV")
    net = sub.add_parser("nets", parents=[options])
    net.add_argument("expected", type=Path)
    net.add_argument("actual", type=Path)
    net.add_argument("--physical", action="store_true")
    links = sub.add_parser("links", parents=[options], help="按独立引脚分组检查拆分、误并及额外对端")
    links.add_argument("--html", type=Path, help="另存可筛选的离线引脚分组报告")
    links.add_argument("expected", type=Path, help="选定网络的完整逻辑脚分组表 ref,pin,group")
    links.add_argument("actual", type=Path, help="原理图网表或 PCB 引脚、焊盘导出")
    links.add_argument("--physical", action="store_true", help="实际输入为焊盘快照或每盘一行的 CSV/TSV")
    topology = sub.add_parser("topology", parents=[options], help="按逻辑脚区分整网改名、拆网和并网")
    topology.add_argument("expected", type=Path, help="独立连接预期或已核准的旧版网表")
    topology.add_argument("actual", type=Path, help="同范围的原理图或 PCB 逻辑针网表")
    mapping = sub.add_parser("pin-map", parents=[options], help="按独立映射逐项核对逻辑脚和异号焊盘")
    mapping.add_argument("--html", type=Path, help="将全部映射及多余引脚写到新的离线 HTML 报告")
    mapping.add_argument("expected", type=Path, help="所选位号的完整 ref,pin,pad,net,count,source 映射表")
    mapping.add_argument("schematic", type=Path, help="带图板关联标记的原理图快照")
    mapping.add_argument("pcb", type=Path, help="同工程关联 PCB 的实体焊盘快照")
    handoff = sub.add_parser("handoff", parents=[options], help="转板时逐脚核对预期、原理图和 PCB")
    handoff.add_argument("expected", type=Path, help="独立预期表")
    handoff.add_argument("--nc-list", type=Path, help="按独立 JSON 清单核对三方空网及已声明的悬空脚")
    handoff.add_argument("--html", type=Path, help="把全部差异写入本地可筛选报告，需要新 .html 文件")
    handoff.add_argument("schematic", type=Path, help="原理图网表")
    handoff.add_argument("pcb", type=Path, help="PCB 逻辑针网表")
    handoff.add_argument("--physical", action="store_true", help="预期每个实体焊盘一行，PCB 输入为 eda.py pads 快照")
    handoff.add_argument("--require-pair", action="store_true", help="要求核实工程与关联 PCB 的身份，需要 --physical")
    asm = sub.add_parser("assembly", parents=[options])
    asm.add_argument("bom", type=Path)
    asm.add_argument("placement", type=Path)
    asm.add_argument("--unit", choices=("mm", "mil"))
    asm.add_argument("--fitted", type=Path, help="独立的原生应装集合，表头同 BOM")
    for flag in ("--bom-only", "--placement-only"):
        asm.add_argument(flag, action="append", default=[], metavar="REF=REASON")
    args = parser.parse_args()
    escape_labels = getattr(args, "label_audit", False)
    if args.limit < 0:
        parser.error("--limit must be nonnegative")
    try:
        full, code = run(args)
        result = brief(full, args.limit)
        html = getattr(args, "html", None)
        if html:
            import handoff_html
            if html.suffix.lower() != ".html":
                raise ValueError("离线报告需要新的 .html 文件")
            if html.exists() or (args.report and html.resolve() == args.report.resolve()):
                raise ValueError("请选择未占用且与 JSON 不同的 HTML 文件")
            renderer = {"links": handoff_html.render_links, "pin-map": handoff_html.render_pin_map,
                        "handoff": handoff_html.render}
            page = renderer[args.mode](full)
        if args.report:
            with args.report.open("x", encoding="utf-8") as f:
                json.dump(full, f, ensure_ascii=escape_labels, indent=2, allow_nan=False)
                f.write("\n")
            result["report"] = str(args.report)
        if html:
            with html.open("x", encoding="utf-8", newline="\n") as out:
                out.write(page)
            result["html"] = str(html)
    except (OSError, ValueError, csv.Error, ArithmeticError) as exc:
        result, code = {"mode": args.mode, "error": str(exc)}, 2
    print(json.dumps(result, ensure_ascii=escape_labels, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
