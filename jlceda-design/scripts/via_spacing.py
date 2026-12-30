"""Read-only outer trace to via copper screening in native PCB snapshots."""
from collections import Counter, defaultdict
from trace_bends import outer_lines
from trace_spacing import gap_class, signed_gap
from vendor.check_exports import require


def candidates(lines, vias, minimum):
    """Sweep closed x intervals. Expand the trace only, so equality stays visible."""
    events = []
    for side, objects in enumerate((lines, vias)):
        for i, (a, b, width, _, _) in enumerate(objects):
            r = width/2 + (minimum if side == 0 else 0)
            events.append((min(a[0], b[0])-r, 0, side, i))
            events.append((max(a[0], b[0])+r, 1, side, i))
    active = ({}, {})
    for _, end, side, i in sorted(events):
        if end:
            del active[side][i]
            continue
        active[side][i] = True
        for j in active[1-side]:
            yield (lines[j], vias[i]) if side else (lines[i], vias[j])


def inspect(rows, number, distance2, blind_pairs, minimum, limit=500000):
    require(minimum > 0, "走线到过孔外环的净距下限必须为正数")
    boards, groups, skipped, unnamed = outer_lines(rows, number, True)
    docs = {doc for (doc, item), (_, _, body) in rows.items()
            if item is None and body["docType"] == "PCB"}
    axes, rules = {}, {}
    holes = defaultdict(list)
    total = inner = blank = unresolved = 0
    unknown = []
    for (doc, item), (index, head, body) in rows.items():
        if doc not in docs:
            continue
        if head["type"] == "LINE" and body["layerId"] in (1, 2):
            if "yAxisDirection" in body:
                axes[doc] = body["yAxisDirection"]
    for (doc, item), (index, head, body) in rows.items():
        if doc not in docs or head["type"] != "VIA":
            continue
        total += 1
        net, mode, rule = body["netName"], body["viaType"], body["ruleName"]
        require(type(net) is str and net == net.strip(), "过孔网名无效或含首尾空白")
        require(type(mode) is str and type(rule) is str and type(body["locked"]) is bool,
                "过孔类型、规则名称或锁定标记无效")
        if "yAxisDirection" in body:
            axis = body["yAxisDirection"]
            require(axis in ("up", "down") and axes.setdefault(doc, axis) == axis, "PCB 坐标标记冲突")
        diameter, drill = number(body["viaDiameter"]), number(body["holeDiameter"])
        require(0 < drill < diameter, "过孔孔径或焊盘外径异常")
        center = (number(body["centerX"]), number(body["centerY"]))
        unused = body.get("unusedInnerLayers", [])
        require(type(unused) is list and all(type(n) is int for n in unused), "过孔未用层标记无效")
        if mode == "BLIND" and doc not in rules:
            rules[doc] = blind_pairs(rows, doc)
        layers = ((1, 2) if mode == "NORMAL" else
                  rules[doc].get(rule) if mode == "BLIND" else None)
        source = dict(document=doc, id=item, fileLine=index+1, net=net or None, locked=body["locked"],
                      viaType=mode, ruleName=rule, diameter_mil=str(diameter), drill_mil=str(drill),
                      center_mil=list(map(str, center)))
        if not layers or any(n in unused for n in (1, 2)):
            unresolved += 1
            if len(unknown) < 10:
                unknown.append(source)
            continue
        outer = [n for n in layers if n in (1, 2)]
        if not outer:
            inner += 1
            continue
        blank += int(not net)
        for layer in outer:
            holes[doc, layer].append((center, center, diameter, net, source))

    counts = dict(overlap=0, touching=0, below_minimum=0, at_minimum=0)
    samples = {kind: [] for kind in counts}
    pairs = examined = 0
    compared_docs = set()
    for (doc, layer), lines in groups.items():
        vias = holes.get((doc, layer))
        if not vias:
            continue
        nets = Counter(v[3] for v in vias if v[3])
        line_pairs = sum(len(vias)-nets[line[3]] for line in lines)
        if line_pairs:
            compared_docs.add(doc)
        pairs += line_pairs
        for (a, b, width, net, line), (c, _, diameter, other, via) in candidates(lines, vias, minimum):
            examined += 1
            require(examined <= limit, "候选线孔对过多，请按板或保留邻近对象的区域复查")
            if net and net == other:
                continue
            radii = (width+diameter)/2
            if not min(a[1], b[1])-radii-minimum <= c[1] <= max(a[1], b[1])+radii+minimum:
                continue
            dist = distance2(a, b, c, c)
            kind = gap_class(dist, radii, minimum)
            if kind is None:
                continue
            counts[kind] += 1
            if len(samples[kind]) < 10:
                samples[kind].append(dict(document=doc, layer=layer, via=via,
                                          line=dict(line, net=net or None, width_mil=str(width)),
                                          signed_gap_mil=signed_gap(dist, radii),
                                          unknown_net=not net or not other))
    below = sum(counts.values()) - counts["at_minimum"]
    status = ("review" if below else "unresolved_via" if unresolved else
              "unknown_net" if blank or unnamed else "no_comparison" if docs != compared_docs else "within_limit")
    return dict(scope="outer LINE to VIA outer diameter only, round ends, not drill clearance or DRC",
                boards=boards, boards_without_pairs=sorted(docs-compared_docs),
                lines=sum(map(len, groups.values())), vias=total, inner_only_vias=inner,
                other_layer_lines=skipped, unnamed_lines=unnamed, unnamed_outer_vias=blank,
                unresolved_count=unresolved, unresolved=unknown, pairs=pairs, minimum_mil=str(minimum),
                below=below, counts=counts, samples=samples, status=status)
