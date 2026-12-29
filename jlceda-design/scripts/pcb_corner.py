"""Exact 45-degree replacement for a specified isolated right angle in a simple PCB."""
import hashlib
import json
from math import sqrt

from trace_bends import classify
from vendor.check_exports import require


def plan(data, request, records, replace_number, number, distance2, *, pad_geometry=None, compare_only=False):
    keys = "document ids net layer corner_mil width_mil setback_mil line_gap_mil via_gap_mil"
    require(type(request) is dict and set(request) - {"pad_gap_mil"} == set(keys.split()), "倒角修订单字段应为 " + keys)
    doc, ids, net, layer = (request[k] for k in ("document", "ids", "net", "layer"))
    require(type(ids) is list and len(ids) == 2 and ids[0] != ids[1]
            and all(type(k) is str and k and k.strip() == k for k in [doc, net, *ids]),
            "请明确文档、网络和两条不同的直线 ID")
    require(type(layer) is int and layer in (1, 2), "只支持外层")
    xy, width, cut = (request[k] for k in ("corner_mil", "width_mil", "setback_mil"))
    require(type(xy) is list and len(xy) == 2 and all(type(v) is int and abs(v) < 10**15
            for v in [*xy, width, cut]) and width > 0 and cut > 0, "角点、线宽和退距须为整数 mil，线宽和退距为正")
    corner = tuple(xy)
    gaps = dict(LINE=number(request["line_gap_mil"]), VIA=number(request["via_gap_mil"]))
    if "pad_gap_mil" in request:
        gaps["PAD"] = number(request["pad_gap_mil"])
    require(min(gaps.values()) > 0, "各类铜边净距下限须分别给出正值")
    off_layer_pads = 0
    rows = dict(records(data))
    require({p for p, _ in rows} == {doc} and rows[doc, None][2]["docType"] == "PCB",
            "需要与修订单匹配的单个 PCB 快照")
    axes, ticket, z = set(), 0, 0
    obstacles = []
    declarations = 0

    def ends(b):
        return [(number(b[t+"X"]), number(b[t+"Y"])) for t in ("start", "end")]

    for (_, item), (i, h, b) in rows.items():
        kind = h["type"]
        require(kind in ("DOCHEAD", "META", "CANVAS", "NET", "LINE", "VIA", "PAD"),
                f"第 {i+1} 行 {kind} 超出简化倒角范围，改用编辑器处理")
        require(type(h["ticket"]) is int and 0 <= h["ticket"] < 2**53-1, "ticket 无效或已满")
        ticket = max(ticket, h["ticket"])
        if kind not in ("LINE", "VIA", "PAD"):
            if kind == "NET" and json.loads(item) == ["NET", net]:
                declarations += 1
                require(not b.get("differentialName") and not b.get("equalLengthGroupName"),
                        "差分或等长网请先按链路约束复核")
            continue
        if "yAxisDirection" in b:
            axes.add(b["yAxisDirection"])
            require(axes <= {"up", "down"} and len(axes) == 1, "PCB 坐标标记冲突")
        if kind == "PAD":
            require("PAD" in gaps and pad_geometry is not None, "存在焊盘，需要 pad_gap_mil 与焊盘几何检查")
        if kind in ("LINE", "PAD"):
            require(type(b["layerId"]) is int and b["layerId"] in (1, 2), "仅支持外层直线和独立贴片焊盘")
            require(type(b["zIndex"]) is int and -1 <= b["zIndex"] < 2**53-1, "zIndex 无效")
            z = max(z, b["zIndex"])
        if kind == "PAD":
            require(b.get("unusedInnerLayers", []) == [], "焊盘层定义不明确")
            shape = pad_geometry(corner, corner, b)
            require(not isinstance(shape, str), f"第 {i+1} 行不支持的焊盘几何 {shape}")
            if b["layerId"] != layer:
                off_layer_pads += 1
                continue
            diameter = shape[1]
            a = c = None
        elif kind == "LINE":
            if item in ids or b["layerId"] != layer:
                continue
            a, c = ends(b)
            diameter = number(b["width"])
            require(a != c and diameter > 0, "邻线长度或线宽异常")
        else:
            a = c = number(b["centerX"]), number(b["centerY"])
            diameter = number(b["viaDiameter"])
            require(b["viaType"] == "NORMAL" and 0 < number(b["holeDiameter"]) < diameter,
                    "只支持外径大于孔径的普通通孔")
        obstacles.append((kind, i+1, b, a, c, (diameter+width)/2))

    require(declarations == 1, "需要唯一匹配的 NET 记录")
    arms, tips, far = [], [], []
    allowed = set("groupId layerId locked zIndex netName startX startY endX endY width yAxisDirection".split())
    for item in ids:
        require((doc, item) in rows, "缺少指定直线")
        i, h, b = rows[doc, item]
        require(h["type"] == "LINE" and set(h) == {"type", "ticket", "id"} and set(b) <= allowed
                and type(b["groupId"]) is int and b["groupId"] == 0 and b["locked"] is False,
                "只改未锁定、未组合且无附加字段的直线")
        require(b["layerId"] == layer and b["netName"] == net and number(b["width"]) == width,
                "层、网名或线宽与修订单不符")
        pair = ends(b)
        require(corner in pair and all(v.denominator == 1 for p in pair for v in p),
                "原角点不符或坐标不是整数 mil")
        pos = pair.index(corner)
        outer = tuple(map(int, pair[1-pos]))
        delta = tuple(x-y for x, y in zip(outer, corner))
        require(delta.count(0) == 1 and max(map(abs, delta)) > cut, "须为水平或垂直线且退距须小于臂长")
        tip = tuple(p + cut*((v > 0)-(v < 0)) for p, v in zip(corner, delta))
        arms.append((i, ("start", "end")[pos]))
        far.append(outer)
        tips.append(tip)
    require(tips[0][0] != tips[1][0] and tips[0][1] != tips[1][1], "指定线段未组成直角")

    # Equal widths and round caps. Preserve same-net contacts outside the changed region.
    closest, failures = {}, []
    for kind, n, body, a, b, radius in obstacles:
        label = body["netName"]

        def measure(p, q):
            if kind == "PAD":
                return pad_geometry(p, q, body)[0]
            return distance2(p, q, a, b)

        bridge = measure(*tips)
        removed = min(measure(p, corner) for p in tips)
        if label == net:
            require(min(removed, bridge) > radius**2, f"第 {n} 行同网对象接触改动区，先核实分支")
            continue
        kept = min(measure(p, q) for p, q in zip(far, tips))
        before, after = min(kept, removed), min(kept, bridge)
        below = after < (radius+gaps[kind])**2
        if below:
            failures.append(n)
        gap = sqrt(after)-float(radius)
        rank = (not below, gap)
        if kind not in closest or closest[kind][0] > rank:
            closest[kind] = rank, dict(fileLine=n, net=label, below=below,
                                       before_mil=round(sqrt(before)-float(radius), 6),
                                       after_mil=round(gap, 6), minimum_mil=str(request[kind.lower()+"_gap_mil"]))
            if kind == "PAD":
                entry = closest[kind][1]
                # Inside a rectangular core, distance zero cannot quantify penetration.
                entry.update(num=body["num"], shape=body["defaultPad"]["padType"],
                             contact=after <= radius**2, before_contact=before <= radius**2,
                             before_mil=max(0, entry["before_mil"]), after_mil=max(0, entry["after_mil"]))
    scope = "outer LINE and normal VIA only, round caps, not DRC"
    if "PAD" in gaps:
        scope = "outer LINE, normal VIA and standalone outer SMD only, round caps, not DRC"
    report = dict(scope=scope, net=net, layer=layer,
                  corner_mil=corner, setback_mil=cut, diagonal_mil=tips, unchanged_ends_mil=far,
                  shorter_mil=round((2-sqrt(2))*cut, 6), closest={k: v[1] for k, v in closest.items()},
                  violations=len(failures), failed_lines=failures[:10], status="blocked" if failures else "planned")
    if "PAD" in gaps:
        report["off_layer_pads"] = off_layer_pads
    if failures or compare_only:
        return None, report

    lines = data.split(b"\n")
    for (index, end), tip in zip(arms, tips):
        for axis, old, new in zip("XY", corner, tip):
            if old != new:
                lines[index] = replace_number(lines[index], end+axis, new)
    seed = json.dumps([doc, ids, tips, net, layer, width], separators=(",", ":")).encode()
    uid = hashlib.sha256(seed).hexdigest()[:16]
    require((doc, uid) not in rows, "新增斜线编号冲突")
    header = dict(type="LINE", ticket=ticket+1, id=uid)
    body = dict(groupId=0, layerId=layer, locked=False, zIndex=z+1, netName=net, width=width,
                startX=tips[0][0], startY=tips[0][1], endX=tips[1][0], endY=tips[1][1])
    if axes:
        body["yAxisDirection"] = next(iter(axes))
    row = "||".join(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) for obj in (header, body))
    lines.insert(-1, (row+"|").encode("utf8"))
    result = b"\n".join(lines)
    readback = dict(records(result))
    require(ends(readback[doc, uid][2]) == tips, "新增斜线回读不一致")
    for i, tip in enumerate(tips):
        require(set(ends(readback[doc, ids[i]][2])) == {far[i], tip}, "原直线端点回读不一致")
        u, v = [tuple(x-y for x, y in zip(pt, tip)) for pt in (far[i], tips[1-i])]
        require(classify(u, v) == "inner_135", "转角回读不符")
    report.update(added_id=uid, added_line=len(lines)-1, inner_angles=[135, 135])
    return result, report
