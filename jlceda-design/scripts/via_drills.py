"""Nominal hole-to-hole gap and annular ring for circular NORMAL vias only."""
from collections import defaultdict

from trace_spacing import gap_class, signed_gap
from vendor.check_exports import require


def inspect(rows, number, minimum, ring_minimum, limit=500000):
    require(minimum > 0 and ring_minimum > 0, "孔边间距与孔环宽度下限均须为正数")
    docs = {doc for (doc, item), (_, _, body) in rows.items()
            if item is None and body["docType"] == "PCB"}
    require(docs, "未找到 PCB 文档")
    groups, axes = defaultdict(list), {}
    unsupported = []
    skipped = rings_below = rings_equal = 0
    worst_ring = None
    ring_samples = []
    for (doc, item), (index, head, body) in rows.items():
        if doc not in docs or head["type"] != "VIA":
            continue
        mode = body["viaType"]
        require(type(mode) is str and bool(mode.strip()), "过孔类型无效")
        if mode != "NORMAL":
            skipped += 1
            if len(unsupported) < 10:
                unsupported.append(dict(document=doc, fileLine=index+1, id=item, viaType=mode))
            continue
        if "yAxisDirection" in body:
            axis = body["yAxisDirection"]
            require(axis in ("up", "down") and axes.setdefault(doc, axis) == axis, "过孔坐标标记冲突")
        net = body["netName"]
        require(type(net) is str and net.strip() == net and type(body["locked"]) is bool,
                "过孔网名或锁定标记无效")
        x, y = number(body["centerX"]), number(body["centerY"])
        hole, outer = number(body["holeDiameter"]), number(body["viaDiameter"])
        require(0 < hole < outer, "过孔孔径或外径异常")
        ring = (outer-hole)/2
        source = dict(document=doc, fileLine=index+1, id=item, net=net or None, locked=body["locked"],
                      center_mil=[str(x), str(y)], hole_mil=str(hole), outer_mil=str(outer),
                      ring_mil=str(ring))
        if worst_ring is None or ring < worst_ring[0]:
            worst_ring = ring, source
        rings_below += int(ring < ring_minimum)
        rings_equal += int(ring == ring_minimum)
        if ring < ring_minimum and len(ring_samples) < 10:
            ring_samples.append(source)
        groups[doc].append((x, y, hole/2, source))

    counts = dict(overlap=0, touching=0, below_minimum=0, at_minimum=0)
    samples = {kind: [] for kind in counts}
    examined = 0
    for holes in groups.values():
        # Sort by left drill edge. Equal bounds are candidates, including on the same net.
        holes.sort(key=lambda row: row[0]-row[2])
        for i, (x, y, r, a) in enumerate(holes):
            for j in range(i+1, len(holes)):
                u, v, s, b = holes[j]
                if u-s > x+r+minimum:
                    break
                examined += 1
                require(examined <= limit, "候选孔对过多，请按板或保留周边过孔的区域检查")
                if abs(v-y) > r+s+minimum:
                    continue
                dist = (u-x)**2 + (v-y)**2
                kind = gap_class(dist, r+s, minimum)
                if kind is None:
                    continue
                counts[kind] += 1
                if len(samples[kind]) < 10:
                    same = a["net"] == b["net"] if a["net"] and b["net"] else None
                    samples[kind].append(dict(vias=sorted([a, b], key=lambda hole: hole["fileLine"]),
                                              same_net=same, signed_gap_mil=signed_gap(dist, r+s)))
    missing = sorted(doc for doc in docs if len(groups[doc]) < 2)
    below = sum(counts.values()) - counts["at_minimum"]
    status = ("review" if below or rings_below else "unsupported_via" if skipped else
              "no_comparison" if missing else "within_limit")
    return dict(scope="NORMAL VIA nominal geometry only, all nets, not copper clearance or DFM",
                boards=len(docs), boards_without_pairs=missing, normal_vias=sum(map(len, groups.values())),
                unsupported_count=skipped, unsupported=unsupported,
                pairs=sum(len(g)*(len(g)-1)//2 for g in groups.values()),
                minimum_drill_gap_mil=str(minimum), minimum_ring_mil=str(ring_minimum),
                rings_below=rings_below, rings_at_minimum=rings_equal, ring_samples=ring_samples,
                narrowest_ring=worst_ring[1] if worst_ring else None,
                pairs_below=below, counts=counts, samples=samples, status=status)
