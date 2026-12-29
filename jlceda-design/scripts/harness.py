"""Audit one point-to-point harness using a plan, continuity pairs and two paired exports."""
import json
from collections import defaultdict

import pad_snapshot
import schematic_snapshot
from vendor.check_exports import read, require, table, unique_object


def load(path):
    return json.loads(read(path), object_pairs_hook=unique_object)


def strings(row, fields):
    require(isinstance(row, dict) and set(row) == set(fields.split())
            and all(schematic_snapshot.text(v) for v in row.values()),
            "线束字段必须为非空字符串且无首尾空白 " + fields)


def design(path):
    plan = load(path)
    require(isinstance(plan, dict) and set(plan) == {"version", "source", "a", "b", "cores"}
            and type(plan["version"]) is int and plan["version"] == 1
            and schematic_snapshot.text(plan["source"])
            and isinstance(plan["cores"], list) and plan["cores"], "需要版本 1 的非空线束定义及来源")
    for side in ("a", "b"):
        strings(plan[side], "project pcb ref")
    require((plan["a"]["project"], plan["a"]["pcb"]) != (plan["b"]["project"], plan["b"]["pcb"]),
            "两端须为不同的板卡")
    ids, left, right = set(), set(), set()
    for core in plan["cores"]:
        strings(core, "id a_pin a_net b_pin b_net")
        for field, seen in (("id", ids), ("a_pin", left), ("b_pin", right)):
            require(core[field] not in seen, "一对一线束定义重复 " + field)
            seen.add(core[field])
    return plan


def connector(meta, schematic, pads):
    board = load(pads)
    grouped = pad_snapshot.group(board)
    require(board["project"] == meta["project"] and board["document"] == meta["pcb"],
            "PCB 与线束定义的工程或板卡不符")
    pins, _ = schematic_snapshot.handoff(schematic, board, True)
    ref = meta["ref"]
    return ({pin: net for (r, pin), net in pins.items() if r == ref},
            {pin: rows for (r, pin), rows in grouped.items() if r == ref})


def compare(plan_path, continuity, sch_a, pads_a, sch_b, pads_b):
    plan = design(plan_path)
    endpoints = {"a": connector(plan["a"], sch_a, pads_a), "b": connector(plan["b"], sch_b, pads_b)}
    expected = {(c["a_pin"], c["b_pin"]) for c in plan["cores"]}
    seen, from_a, from_b = set(), defaultdict(list), defaultdict(list)
    for row in table(continuity):
        strings(row, "a_pin b_pin")
        pair = row["a_pin"], row["b_pin"]
        require(pair not in seen, "导通表中重复记录了同一对触点")
        seen.add(pair)
        from_a[pair[0]].append(pair[1])
        from_b[pair[1]].append(pair[0])

    checks, issues = [], []
    board_errors = cable_errors = 0
    for core in plan["cores"]:
        a, b = core["a_pin"], core["b_pin"]
        flags = []
        if (a, b) not in seen:
            flags.append("pair_not_recorded")
        if any(x != b for x in from_a[a]) or any(x != a for x in from_b[b]):
            flags.append("unexpected_peer")
        cable_errors += bool(flags)
        faults = {}
        detail = dict(core, observed_b=sorted(from_a[a]), observed_a=sorted(from_b[b]))
        for side, (pins, pads) in endpoints.items():
            pin, net = core[side+"_pin"], core[side+"_net"]
            rows = pads.get(pin, [])
            detail[side+"_schematic"] = pins.get(pin)
            detail[side+"_pads"] = rows
            before = len(flags)
            if pins.get(pin) != net:
                flags.append(side+("_missing_pin" if pin not in pins else "_pin_net"))
            if len(rows) != 1:
                flags.append(side+"_pad_count")
            if any(p["net"] != net for p in rows):
                flags.append(side+"_pad_net")
            if len(flags) > before:
                board_errors += 1
                faults[side] = dict(expected=net, schematic=pins.get(pin), pad_count=len(rows),
                                    pad_nets=[p["net"] for p in rows[:4]])
        checks.append(dict(detail, issues=flags))
        if flags:
            issues.append(dict(type="core", id=core["id"], a_pin=a, b_pin=b, issues=flags,
                               observed_b=sorted(from_a[a])[:4], observed_a=sorted(from_b[b])[:4], **faults))
    outside = 0
    for side, (pins, pads) in endpoints.items():
        listed = {c[side+"_pin"] for c in plan["cores"]}
        for pin in sorted((pins.keys() | pads.keys()) - listed):
            issues.append(dict(type="unlisted_contact", side=side, pin=pin, ref=plan[side]["ref"]))
            outside += 1
    # A pair with neither end on a planned core would otherwise escape the loop above.
    for a, b in sorted(seen-expected):
        issues.append(dict(type="unexpected_pair", a_pin=a, b_pin=b))
    return dict(source=plan["source"], connector_a=plan["a"]["ref"], connector_b=plan["b"]["ref"],
                project_a=plan["a"]["project"], pcb_a=plan["a"]["pcb"],
                project_b=plan["b"]["project"], pcb_b=plan["b"]["pcb"],
                cores=len(expected), observed_pairs=len(seen), missing_pairs=len(expected-seen),
                unexpected_pairs=len(seen-expected), cable_affected_cores=cable_errors,
                board_endpoint_errors=board_errors, unlisted_contacts=outside,
                matching_cores=sum(not c["issues"] for c in checks), core_checks=checks, differences=issues)
