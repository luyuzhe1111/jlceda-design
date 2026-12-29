"""Strict per-page WIRE/BUS endpoint checks. No inferred junctions or electrical claims."""
from decimal import Decimal
from fractions import Fraction

from vendor.check_exports import require


def endpoints(line):
    direction = line.get("yAxisDirection", "down")
    require(direction in ("up", "down"), "未知原理图坐标方向")

    def point(prefix):
        x, y = line[prefix+"X"], line[prefix+"Y"]
        require(all(type(v) in (int, Decimal) and Decimal(v).is_finite() for v in (x, y)),
                "原理图端点坐标无效")
        # Decimal.copy_negate preserves the source precision, including sub-grid differences.
        return (Decimal(x), Decimal(y) if direction == "up" else Decimal(y).copy_negate())

    return point("start"), point("end")


def inspect_group(lines):
    """Yield issues and a bounded sample of disconnected components, in file order."""
    if not lines:
        yield dict(code="EMPTY_GROUP")
        return
    links, first = {}, {}
    for n, a, b in lines:
        if a == b:
            yield dict(code="ZERO_LENGTH", fileLine=n, at=list(map(str, a)))
            continue
        key = tuple(sorted((a, b)))
        if key in first:
            yield dict(code="DUPLICATE_SEGMENT", fileLine=n, originalLine=first[key])
            continue
        first[key] = n
        links.setdefault(a, []).append((b, n))
        links.setdefault(b, []).append((a, n))

    seen = set()
    count, sample = 0, []
    for point in links:
        if point in seen:
            continue
        count += 1
        seen.add(point)
        pending = [point]
        total = 0
        while pending:
            node = pending.pop()
            total += len(links[node])
            for neighbor, _ in links[node]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    pending.append(neighbor)
        if len(sample) < 4:
            end, n = links[point][0]
            sample.append(dict(fileLine=n, segments=total//2, start=list(map(str, point)),
                               end=list(map(str, end))))
    if count > 1:
        yield dict(code="DISCONNECTED_ENDPOINTS", components=count, sample=sample)


def inspect(records):
    groups, members = {}, {}
    pages = set()
    for (doc, item), (index, head, body) in records:
        kind = head["type"]
        if kind == "DOCHEAD" and body["docType"] == "SCH_PAGE":
            pages.add(doc)
        if doc not in pages:
            continue
        if kind in ("WIRE", "BUS"):
            groups[doc, item] = dict(document=doc, group=item, groupLine=index+1, kind=kind)
        if kind == "LINE":
            key = (doc, body["lineGroup"])
            members.setdefault(key, []).append((index+1, *endpoints(body)))

    require(pages, "没有 SCH_PAGE 图页")
    require(members.keys() <= groups.keys(), "线段缺少同页的 WIRE 或 BUS")
    issues, total = [], 0
    for key, source in groups.items():
        for issue in inspect_group(members.get(key, [])):
            total += 1
            if len(issues) < 10:
                issues.append({**source, **issue})
    return dict(scope="explicit endpoints within each WIRE/BUS only", unit="0.01 inch",
                yAxisDirection="up", pages=len(pages), groups=len(groups),
                segments=sum(map(len, members.values())), issues_count=total, issues=issues,
                status="review" if total else "no_groups" if not groups else "connected")


def tee_readback(rows, doc, group, pins, junction):
    """Verify a single orthogonal T using actual group records, not planner statistics."""
    from collections import defaultdict
    import wire_contacts

    links = defaultdict(list)
    selected = {(doc, None): rows[doc, None], (doc, group): rows[doc, group]}
    for key, row in rows.items():
        n, head, body = row
        if key[0] != doc or head["type"] != "LINE" or body["lineGroup"] != group:
            continue
        selected[key] = row
        a, b = endpoints(body)
        require((a[0] == b[0]) != (a[1] == b[1]), "T 接含斜线或零长段")
        links[a].append((b, n+1))
        links[b].append((a, n+1))
    at = tuple(junction)
    tips = {tuple(p["at"]) for p in pins}
    require(len(tips) == 3 and at not in tips and tips | {at} <= links.keys(),
            "T 接缺少指定端点或接点")
    for point, arms in links.items():
        expected = 1 if point in tips else 3 if point == at else 2
        require(len(arms) == expected, "T 接分支数或末端不符合修订单")
    require(inspect(selected.items())["status"] == "connected", "T 接导线组不连通")
    result = wire_contacts.inspect(selected)
    require(not result["review_count"] and not result["crossing_count"], "T 接存在重叠、未拆段或交叉")
    return dict(at=list(junction), fileLines=[n for _, n in links[at]], degree=len(links[at]),
                leaves=len(tips), scope="WIRE geometry only, pin locations supplied by request")


def extension(rows, request, distance2):
    """Specify one numeric edit to extend a free end to a named same-WIRE endpoint."""
    keys = {"document", "group", "id", "mate", "endpoint", "from", "to"}
    require(isinstance(request, dict) and set(request) == keys, "端点修订单字段不完整或多余")
    require(all(isinstance(request[k], str) and request[k].strip() for k in keys - {"from", "to"}),
            "图页、组、线段编号和端点不能为空")
    doc, group, item, mate = (request[k] for k in ("document", "group", "id", "mate"))
    endpoint = request["endpoint"]
    require(endpoint in ("start", "end") and item != mate, "端点或对接线段编号不正确")
    require(all((doc, name) in rows for name in (None, group, item, mate)), "图页、组或指定线段不存在")
    require(rows[doc, None][2]["docType"] == "SCH_PAGE", "目标不是原理图图页")
    _, header, owner = rows[doc, group]
    require(header["type"] == "WIRE" and owner.get("groupId") in (None, ""),
            "只支持未组合的 WIRE，不处理总线")
    index, head, line = rows[doc, item]
    _, peer_head, peer = rows[doc, mate]
    for h, body in ((head, line), (peer_head, peer)):
        require(h["type"] == "LINE" and body["lineGroup"] == group, "两条线段须属于指定的同一 WIRE")
    require(all(body.get("locked", False) is False for body in (line, peer, owner)),
            "修复涉及锁定对象或锁定状态异常")

    def point(coords):
        require(isinstance(coords, (tuple, list)) and len(coords) == 2
                and all(type(v) in (int, Decimal) and abs(Decimal(v).as_tuple().exponent) <= 100
                        and -10**15 < v < 10**15 for v in coords), "端点坐标无效")
        return tuple(map(Fraction, coords))

    old, new = point(request["from"]), point(request["to"])
    start, end = map(point, endpoints(line))
    anchor, tip = (start, end) if endpoint == "end" else (end, start)
    require(old == tip and old != new, "原端点坐标与修订单不符或未移动")
    axis = 0 if anchor[1] == old[1] else 1
    require(anchor[1-axis] == old[1-axis] == new[1-axis]
            and (old[axis]-anchor[axis]) * (new[axis]-old[axis]) > 0,
            "只能沿原水平或垂直方向延长，不能缩短、斜接或折返")
    for (page, other), (n, h, body) in rows.items():
        if page != doc or h["type"] != "LINE" or other == item:
            continue
        a, b = map(point, endpoints(body))
        if other == mate:
            require(new in (a, b) and a != b, "目标位置不是指定对接线段的有效端点")
            far = b if new == a else a
            require(far[1-axis] != new[1-axis] or (far[axis]-new[axis])*(new[axis]-old[axis]) > 0,
                    "补线将与对接线段重叠")
        else:
            require(distance2(old, new, a, b) > 0, f"补线区域接触第 {n+1} 行其他线段")
    value = Decimal(request["to"][axis])
    if axis == 1 and line.get("yAxisDirection", "down") == "down":
        value = value.copy_negate()
    return index, endpoint + "XY"[axis], value
