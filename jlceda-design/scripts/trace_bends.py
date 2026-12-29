"""Review explicit same-net, same-layer LINE endpoint pairs in PCB snapshots."""
from collections import Counter, defaultdict

from vendor.check_exports import require


def classify(u, v):
    """Both vectors point out of the shared vertex. Use exact signs, never rounded angles."""
    dot = u[0]*v[0] + u[1]*v[1]
    cross = u[0]*v[1] - u[1]*v[0]
    if cross == 0:
        return "straight" if dot < 0 else "overlap"
    if dot == 0:
        return "right"
    if dot > 0:
        return "acute"
    return "inner_135" if abs(cross) == -dot else "other_obtuse"


def outer_lines(rows, number, include_unnamed):
    """Validate native outer traces once for both endpoint and copper checks."""
    boards = {doc for (doc, item), (_, _, body) in rows.items()
              if item is None and body["docType"] == "PCB"}
    require(boards, "未找到 PCB 文档")
    axes = {}
    groups = defaultdict(list)
    skipped = unnamed = 0
    for (doc, item), (index, head, body) in rows.items():
        if doc not in boards or head["type"] != "LINE":
            continue
        layer = body["layerId"]
        require(type(layer) is int, "层编号无效")
        if layer not in (1, 2):
            skipped += 1
            continue
        net = body["netName"]
        require(type(net) is str and net == net.strip(), "网名无效或含首尾空白")
        if not net:
            unnamed += 1
            if not include_unnamed:
                continue
        if "yAxisDirection" in body:
            axis = body["yAxisDirection"]
            require(axis in ("up", "down") and axes.setdefault(doc, axis) == axis, "PCB 坐标标记冲突")
        width = number(body["width"])
        require(type(body["locked"]) is bool and width > 0, "锁定标记或线宽异常")
        a, b = [(number(body[t+"X"]), number(body[t+"Y"])) for t in ("start", "end")]
        require(a != b, f"第 {index+1} 行零长，无法检查走线")
        segment = dict(fileLine=index+1, id=item, locked=body["locked"])
        groups[doc, layer].append((a, b, width, net, segment))
    return len(boards), groups, skipped, unnamed


def inspect(rows, number, contacts=False):
    """Group by document, layer, net and exact coordinates. Do not join through holes."""
    boards, groups, skipped, unnamed = outer_lines(rows, number, contacts)
    vertices = defaultdict(list)
    by_layer = defaultdict(list)
    lines = 0
    for (doc, layer), traces in groups.items():
        for a, b, _, net, segment in traces:
            if contacts:
                by_layer[doc, layer].append((*sorted((a, b)), dict(segment, net=net or None)))
            if not net:
                continue
            for p, q in ((a, b), (b, a)):
                vertices[doc, layer, net, p].append((segment, (q[0]-p[0], q[1]-p[1])))
            lines += 1

    totals = Counter()
    issues, branches = [], []
    for (doc, layer, net, point), ends in vertices.items():
        if len(ends) == 1:
            continue
        kind = "branch" if len(ends) > 2 else classify(ends[0][1], ends[1][1])
        totals[kind] += 1
        if kind not in ("acute", "right", "overlap", "branch"):
            continue
        samples = branches if kind == "branch" else issues
        if len(samples) < 10:
            samples.append(dict(kind=kind, document=doc, layer=layer, net=net,
                                at_mil=list(map(str, point)), degree=len(ends),
                                segments=[s for s, _ in ends[:4]]))
    pairs = sum(totals.values()) - totals["branch"]
    extra = {"contacts": scan_contacts(by_layer)} if contacts else {}
    return dict(scope="named outer-layer LINE endpoints only, not DRC",
                status="review" if issues else "no_flagged_pairs" if pairs else "no_pairs",
                boards=boards, lines=lines, other_layer_lines=skipped, unnamed_lines=unnamed,
                pairs=pairs, straight=totals["straight"], inner_135=totals["inner_135"],
                other_obtuse=totals["other_obtuse"], right=totals["right"], acute=totals["acute"],
                overlap=totals["overlap"], branches=totals["branch"],
                issue_sample=issues, branch_sample=branches, **extra)


def scan_contacts(by_layer, limit=500000):
    """Check closed centerlines on each outer layer, including unassigned tracks."""
    from wire_contacts import contact

    categories = ("different_net", "unknown_net", "same_net")
    counts = {key: Counter() for key in categories}
    samples = {key: [] for key in categories}
    pairs = candidates = 0
    for (doc, layer), lines in by_layer.items():
        lines.sort(key=lambda line: line[:2])
        pairs += len(lines) * (len(lines)-1) // 2
        for i, (a, b, first) in enumerate(lines):
            for j in range(i+1, len(lines)):
                c, d, second = lines[j]
                if c[0] > b[0]:
                    break
                candidates += 1
                require(candidates <= limit, "横向投影相交的线段对过多，请缩小 PCB 检查范围")
                if max(c[1], d[1]) < min(a[1], b[1]) or min(c[1], d[1]) > max(a[1], b[1]):
                    continue
                hit = contact(a, b, c, d)
                if not hit:
                    continue
                if not first["net"] or not second["net"]:
                    kind = "unknown_net"
                elif first["net"] != second["net"]:
                    kind = "different_net"
                elif hit["code"] == "SHARED_END":
                    continue  # Same-net explicit joins belong to the angle and branch report.
                else:
                    kind = "same_net"
                counts[kind][hit["code"]] += 1
                if len(samples[kind]) < 10:
                    sources = sorted((first, second), key=lambda s: s["fileLine"])
                    samples[kind].append(dict(document=doc, layer=layer, **hit, segments=sources))

    total = sum(sum(c.values()) for c in counts.values())
    return dict(scope="outer-layer LINE centerlines only, not copper clearance or DRC", unit="mil",
                pairs=pairs, review_count=total, counts=counts, samples=samples,
                status="review" if total else "clear" if pairs else "no_pairs")
