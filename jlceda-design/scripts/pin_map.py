"""Compare independently declared logical pins and numbered pads on paired snapshots."""
import json

import pad_snapshot
import schematic_snapshot
from vendor.check_exports import read, require, table, unique_object


def mapping(path):
    pins, pads = {}, {}
    for row in table(path):
        require(set(row) == {"ref", "pin", "pad", "net", "count", "source"},
                "映射表须有 ref,pin,pad,net,count,source 六列")
        require(all(row[k] for k in ("ref", "pin", "pad", "source")),
                "位号、逻辑脚号、盘号及依据均须明确")
        qty = row["count"]
        require(qty.isascii() and qty.isdigit() and len(qty) <= 6 and int(qty) > 0,
                "count 须为 1 至 999999 的实体盘数")
        logical = row["ref"], row["pin"]
        physical = row["ref"], row["pad"]
        require(physical not in pads, "同一位号的盘号只能映射一次，同号实体盘用 count 表示")
        require(pins.setdefault(logical, row["net"]) == row["net"], "同一逻辑脚的预期网名冲突")
        pads[physical] = dict(row, count=int(qty))
    return pins, pads


def compare(plan, schematic, board):
    pins, pads = mapping(plan)
    snapshot = json.loads(read(board), object_pairs_hook=unique_object)
    groups = pad_snapshot.group(snapshot)
    sch, pairing = schematic_snapshot.handoff(schematic, snapshot, True)
    selected = {ref for ref, _ in pins}
    actual_pins = {k: v for k, v in sch.items() if k[0] in selected}
    actual_pads = {k: v for k, v in groups.items() if k[0] in selected}
    issues = []
    for key in sorted(pins.keys() | actual_pins.keys()):
        expected, observed = pins.get(key), actual_pins.get(key)
        if expected != observed:
            kind = "extra_pin" if expected is None else "missing_pin" if observed is None else "pin_net"
            issues.append(dict(type=kind, ref=key[0], pin=key[1], expected=expected, schematic=observed))
    pin_errors = len(issues)
    checks = []
    for key in sorted(pads.keys() | actual_pads.keys()):
        row = pads.get(key)
        found = actual_pads.get(key, [])
        names = sorted({p["net"] for p in found})
        flags = []
        if row is None:
            flags.append("extra_pad")
        elif not found:
            flags.append("missing_pad")
        else:
            if len(found) != row["count"]:
                flags.append("pad_count")
            if len(names) > 1:
                flags.append("pad_net_conflict")
            elif names[0] != row["net"]:
                flags.append("pad_net")
        pin = row["pin"] if row else None
        detail = dict(ref=key[0], pin=pin, pad=key[1], source=row["source"] if row else None,
                      expected=row["net"] if row else None, schematic=actual_pins.get((key[0], pin)),
                      expected_count=row["count"] if row else 0, actual_count=len(found),
                      pad_issues=flags)
        checks.append(dict(detail, pads=found))
        if flags:
            issues.append(dict(detail, type=flags[0], pad_sample=found[:3]))
    return dict(pairing=pairing, selected_refs=len(selected), expected_pins=len(pins),
                actual_pins=len(actual_pins), expected_pad_numbers=len(pads),
                actual_pad_numbers=len(actual_pads), expected_pads=sum(p["count"] for p in pads.values()),
                actual_pads=sum(map(len, actual_pads.values())), outside_pins=len(sch)-len(actual_pins),
                outside_pads=snapshot["padCount"]-sum(map(len, actual_pads.values())),
                expected_blank_pins=sum(net == "" for net in pins.values()),
                pin_errors=pin_errors, pad_number_errors=len(issues)-pin_errors,
                differences=issues, mapped_pads=checks)
