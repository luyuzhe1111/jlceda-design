"""Check direct differential lanes against independent polarity assignments."""
from collections import Counter
import json

import pad_snapshot
import schematic_snapshot
from vendor.check_exports import read, require, table, unique_object


ROLES = ("tx_p", "tx_n", "rx_p", "rx_n")


def lanes(path):
    names, pins = set(), set()
    for row in table(path):
        require(set(row) == {"pair", "tx", "rx", "source", *ROLES} and all(row.values()),
                "差分定义需要非空 pair,tx,tx_p,tx_n,rx,rx_p,rx_n,source")
        require(row["pair"] not in names, "差分对名称重复")
        names.add(row["pair"])
        keys = [(row[role[:2]], row[role]) for role in ROLES]
        require(len(set(keys)) == 4 and not pins.intersection(keys), "差分端点重复，请按独立直连段核对")
        pins.update(keys)
        yield row, keys


def classify(nets):
    if any(n is None for n in nets):
        return "missing"
    if any(n == "" for n in nets):
        return "blank"
    p, n, rp, rn = nets
    if p == n or rp == rn:
        return "merged"
    if (p, n) == (rp, rn):
        return "straight"
    if (p, n) == (rn, rp):
        return "crossed"
    return "split"


def extras(values, counts):
    return {net: counts[net] - n for net, n in Counter(values).items() if net and counts[net] > n}


def compare(plan, schematic, pcb):
    board = json.loads(read(pcb), object_pairs_hook=unique_object)
    groups = pad_snapshot.group(board)
    pins, pairing = schematic_snapshot.handoff(schematic, board, True)
    # Count distinct logical contacts, retaining each physical pad in the evidence.
    sch_count = Counter(pins.values())
    pcb_count = Counter(net for pads in groups.values() for net in {p["net"] for p in pads})
    checks, differences = [], []
    for row, keys in lanes(plan):
        ends, sch, physical, issues = [], [], [], []
        for role, key in zip(ROLES, keys):
            pads = groups.get(key, [])
            s = pins.get(key)
            b = pads[0]["net"] if len(pads) == 1 else None
            sch.append(s)
            physical.append(b)
            ends.append(dict(role=role, ref=key[0], pin=key[1], schematic=s, pads=pads))
        a = classify(sch)
        b = "multiple_pads" if any(len(e["pads"]) > 1 for e in ends) else classify(physical)
        for side, status in (("schematic", a), ("pcb", b)):
            if status != "straight":
                issues.append(side + "_" + status)
        if sch != physical:
            issues.append("snapshot_difference")
        # A third pin, test point or another lane on either leg needs explicit review.
        sch_extra = extras(sch, sch_count)
        selected = [net for end in ends for net in {p["net"] for p in end["pads"]}]
        pcb_extra = extras(selected, pcb_count)
        if sch_extra:
            issues.append("schematic_extra_contacts")
        if pcb_extra:
            issues.append("pcb_extra_contacts")
        summary = dict(pair=row["pair"], schematic=a, pcb=b, issues=issues,
                       schematic_extra=sch_extra, pcb_extra=pcb_extra)
        checks.append(dict(summary, source=row["source"], endpoints=ends))
        if issues:
            sample = [dict(role=e["role"], ref=e["ref"], pin=e["pin"], schematic=e["schematic"],
                           pad_count=len(e["pads"]), pad_nets=[p["net"] for p in e["pads"][:4]]) for e in ends]
            differences.append(dict(summary, endpoints=sample))
    return dict(pairing=pairing, project=board["project"], pcb_document=board["document"],
                pairs=len(checks), matching_pairs=len(checks)-len(differences),
                pair_checks=checks, differences=differences)
