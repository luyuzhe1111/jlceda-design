"""Check direct or series-coupled differential lanes against independent polarity assignments."""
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


def series_parts(path, plans):
    """One independent two-terminal component per leg, with explicit pin orientation."""
    definitions = {}
    names = {row["pair"] for row, _ in plans}
    used = {ref for _, keys in plans for ref, _ in keys}
    for item in table(path):
        require(set(item) == {"pair", "p_ref", "p_in", "p_out", "n_ref", "n_in", "n_out", "source"}
                and all(item.values()), "串联定义需要非空 pair,p_ref,p_in,p_out,n_ref,n_in,n_out,source")
        pair = item["pair"]
        require(pair in names and pair not in definitions, "串联定义通道未知或重复")
        for leg in ("p", "n"):
            ref = item[leg+"_ref"]
            require(ref not in used and item[leg+"_in"] != item[leg+"_out"],
                    "串联器件位号不能复用，输入与输出脚号须不同")
            used.add(ref)
        definitions[pair] = item
    return definitions


def series_status(values, ends, physical):
    # TX+/-, part inputs +/-, part outputs +/-, RX+/-. Never union nets across a part.
    def segment(i):
        if physical and any(len(e["pads"]) > 1 for e in ends[i:i+4]):
            return "multiple_pads"
        return classify(values[i:i+4])

    before, after = segment(0), segment(4)
    shared = sorted((set(values[:4]) & set(values[4:])) - {None, ""})
    if shared:
        state = "shared_net"
    elif {before, after} - {"straight", "crossed"}:
        state = "unresolved"
    elif before == after == "crossed":
        state = "double_crossed"
    elif "crossed" in (before, after):
        state = "crossed"
    else:
        state = "straight"
    return state, dict(before=before, after=after, shared_nets=shared)


def compare(plan, schematic, pcb, series=None):
    board = json.loads(read(pcb), object_pairs_hook=unique_object)
    groups = pad_snapshot.group(board)
    pins, pairing = schematic_snapshot.handoff(schematic, board, True)
    # Count distinct logical contacts, retaining each physical pad in the evidence.
    sch_count = Counter(pins.values())
    pcb_count = Counter(net for pads in groups.values() for net in {p["net"] for p in pads})
    checks, differences = [], []
    plans = list(lanes(plan))
    parts = series_parts(series, plans) if series is not None else {}
    sch_sizes = Counter(ref for ref, _ in pins)
    pcb_sizes = Counter(ref for ref, _ in groups)
    for row, keys in plans:
        ends, sch, physical, issues = [], [], [], []
        part = parts.get(row["pair"])
        roles = ROLES
        detail = {}
        if part:
            middle = ("p_in", "n_in", "p_out", "n_out")
            roles = ROLES[:2] + middle + ROLES[2:]
            keys = keys[:2] + [(part[r[0]+"_ref"], part[r]) for r in middle] + keys[2:]
            detail["series_source"] = part["source"]
            for leg in ("p", "n"):
                ref = part[leg+"_ref"]
                if sch_sizes[ref] != 2 or pcb_sizes[ref] != 2:
                    issues.append(leg + "_part_pin_count")
        for role, key in zip(roles, keys):
            pads = groups.get(key, [])
            s = pins.get(key)
            b = pads[0]["net"] if len(pads) == 1 else None
            sch.append(s)
            physical.append(b)
            ends.append(dict(role=role, ref=key[0], pin=key[1], schematic=s, pads=pads))
        if part:
            a, detail["schematic_segments"] = series_status(sch, ends, False)
            b, detail["pcb_segments"] = series_status(physical, ends, True)
        else:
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
                       schematic_extra=sch_extra, pcb_extra=pcb_extra, **detail)
        checks.append(dict(summary, source=row["source"], endpoints=ends))
        if issues:
            sample = [dict(role=e["role"], ref=e["ref"], pin=e["pin"], schematic=e["schematic"],
                           pad_count=len(e["pads"]), pad_nets=[p["net"] for p in e["pads"][:4]]) for e in ends]
            differences.append(dict(summary, endpoints=sample))
    stats = dict(series_pairs=len(parts)) if parts else {}
    return dict(**stats, pairing=pairing, project=board["project"], pcb_document=board["document"],
                pairs=len(checks), matching_pairs=len(checks)-len(differences),
                pair_checks=checks, differences=differences)
