"""Validate native sources and preview one wire or PCB width edit."""
import argparse
from decimal import Decimal
from fractions import Fraction
from math import sqrt
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from eda import query
import wire_groups
import dc_path
from vendor.check_exports import require, unique_object


def check(exe, path):
    """Use strict CLI defaults. Keep diagnostics portable and omit local paths."""
    result = query(exe, "format", "validate", "--file", str(path.resolve()))
    totals = result["summary"]
    counts = [totals[k] for k in ("error", "warning", "info")]
    require(all(type(n) is int and n >= 0 for n in counts)
            and result["ok"] is (counts[0] == 0), "校验状态与错误计数不符")
    require(type(result["input"]["records"]) is int and result["input"]["records"] > 0,
            "没有可核对的记录")
    issues = result["problems"]
    require(isinstance(issues, list) and all(isinstance(x, dict) for x in issues),
            "校验诊断格式异常")
    return dict(ok=result["ok"], records=result["input"]["records"],
                errors=counts[0], warnings=counts[1], info=counts[2],
                problems=[{k: x[k] for k in ("severity", "code", "fileLine", "field", "id")
                           if k in x} for x in issues[:12]])


def invalid(token):
    raise ValueError("非有限数值 " + token)


decoder = json.JSONDecoder(object_pairs_hook=unique_object, parse_float=Decimal,
                           parse_constant=invalid)


def records(data):
    """Parse a snapshot, not an editor history. Reject ambiguous record identities."""
    require(data.endswith(b"\n") and b"\r" not in data, "请使用 LF 结束的快照")
    doc = None
    seen = set()
    for index, line in enumerate(data.decode("utf-8-sig").split("\n")[:-1]):
        head, pos = decoder.raw_decode(line)
        require(isinstance(head, dict) and line[pos:pos+2] == "||" and line.endswith("|"),
                f"第 {index+1} 行外壳无效")
        body = decoder.decode(line[pos+2:-1])
        kind = head["type"]
        require(isinstance(body, dict) and kind not in ("EDIT_HEAD", "DELETE_DOC"),
                "仅支持当前快照，不能直接处理增量日志或删除记录")
        if kind == "DOCHEAD":
            doc = body["uuid"]
            item = None
            require(isinstance(doc, str) and doc.strip(), "文档标识无效")
        else:
            item = head["id"]
            require(doc and isinstance(item, str) and item, "缺少文档头或图元编号")
        key = (doc, item)
        require(key not in seen, "同文档出现重复编号，请导出已合并快照")
        seen.add(key)
        yield key, (index, head, body)


def replace_number(line, field, value):
    """Locate the top-level JSON number, preserving all other bytes and numeric precision."""
    s = line.decode("utf-8")
    _, i = decoder.raw_decode(s)
    i = s.index("{", i + 2) + 1
    while True:
        while s[i].isspace():
            i += 1
        key, i = decoder.raw_decode(s, i)
        i = s.index(":", i) + 1
        while s[i].isspace():
            i += 1
        _, end = decoder.raw_decode(s, i)
        if key == field:
            return (s[:i] + str(value) + s[end:]).encode("utf-8")
        i = s.index(",", end) + 1


def plan(data, request):
    keys = {"document", "id", "net", "layer", "from_mil", "to_mil"}
    require(isinstance(request, dict) and set(request) == keys, "改版单字段不完整或多余")
    require(all(isinstance(request[k], str) and request[k].strip() for k in ("document", "id", "net")),
            "文档、图元与网络不可为空")
    require(type(request["layer"]) is int and request["layer"] in (1, 2), "只支持顶层 1 和底层 2")
    old, new = request["from_mil"], request["to_mil"]
    require(all(type(x) in (int, Decimal) for x in (old, new)) and 0 < old < new,
            "只支持正数线宽且新值大于旧值")
    rows = dict(records(data))
    doc, item = request["document"], request["id"]
    require((doc, None) in rows and rows[doc, None][2]["docType"] == "PCB"
            and (doc, item) in rows, "目标 PCB 或线段不存在")
    index, head, line = rows[doc, item]
    require(head["type"] == "LINE" and line.get("locked") is False, "目标非直线或未明确解锁")
    require(type(line["layerId"]) is int and line["layerId"] == request["layer"]
            and line["netName"] == request["net"], "网络或铜层不符")
    require(type(line["width"]) in (int, Decimal) and line["width"] == old, "基线线宽不符")
    lines = data.split(b"\n")
    lines[index] = replace_number(lines[index], "width", new)
    return b"\n".join(lines)


def squared_distance(a, b, c, d):
    """Exact distance squared between two closed segments, including point segments."""
    def sub(p, q):
        return p[0]-q[0], p[1]-q[1]

    def cross(p, q):
        return p[0]*q[1]-p[1]*q[0]

    def dot(p, q):
        return p[0]*q[0]+p[1]*q[1]

    def to_segment(p, u, v):
        w, t = sub(v, u), sub(p, u)
        length2 = dot(w, w)
        k = dot(t, w)
        if k <= 0:
            return dot(t, t)
        if k >= length2:
            return dot(sub(p, v), sub(p, v))
        return Fraction(cross(w, t)**2, length2)

    def straddles(u, v, p, q):
        return cross(sub(v, u), sub(p, u))*cross(sub(v, u), sub(q, u)) < 0

    if straddles(a, b, c, d) and straddles(c, d, a, b):
        return 0
    return min(to_segment(a, c, d), to_segment(b, c, d),
               to_segment(c, a, b), to_segment(d, a, b))


def blind_pairs(rows, doc):
    """Only resolve an unambiguous pair in this PCB's BLIND rules."""
    pairs = {}
    for (uuid, item), (_, head, body) in rows.items():
        if uuid != doc or head["type"] != "RULE":
            continue
        key = decoder.decode(item)
        require(isinstance(key, list) and len(key) == 3 and key[0] == "RULE", "规则标识异常")
        if key[1] != "BLIND":
            continue
        content = body["ruleContext"]["blinds"]["content"]
        require(isinstance(content, list), "盲埋孔层对列表无效")
        for pair in content:
            name = pair["name"]
            require(isinstance(name, str) and name.strip(), "盲埋孔层对名称无效")
            layers = (pair["staLayerId"], pair["endLayerId"])
            valid = all(type(n) is int and (n in (1, 2) or 15 <= n <= 46) for n in layers)
            pairs[name] = layers if valid and layers[0] != layers[1] and name not in pairs else None
    return pairs


def geometry_number(x):
    require(type(x) in (int, Decimal) and
            (type(x) is int or abs(x.as_tuple().exponent) <= 100)
            and -10**15 < x < 10**15, "无效的几何数值或净距参数")
    return Fraction(x)


def smd_core(pad):
    """Center, half-extents of the unrounded core and radius in board coordinates."""
    number = geometry_number
    require(isinstance(pad["specialPad"], list), "分层焊盘定义无效")
    if pad["specialPad"] or pad["hole"] is not None:
        return "special_or_drilled"
    if number(pad["padOffsetX"]) or number(pad["padOffsetY"]):
        return "offset"
    shape = pad["defaultPad"]
    kind = shape["padType"]
    if kind not in ("ELLIPSE", "RECT", "OVAL"):
        return "unsupported_shape"
    w, h = number(shape["width"]), number(shape["height"])
    require(min(w, h) > 0, "焊盘尺寸必须为正")
    if kind == "ELLIPSE" and w != h:
        return "noncircular_ellipse"
    r = number(shape["radius"]) if kind == "RECT" else min(w, h)/2
    require(0 <= 2*r <= min(w, h), "焊盘圆角半径无效")
    angle = number(pad["padAngle"])
    if angle % 90 and not w == h == 2*r:
        return "nonorthogonal_rotation"
    if angle % 180:
        w, h = h, w
    x, y = number(pad["centerX"]), number(pad["centerY"])
    return x, y, w/2-r, h/2-r, r


def smd_geometry(a, b, pad):
    """Distance squared to the inner rectangle and the diameter of its round expansion."""
    core = smd_core(pad)
    if isinstance(core, str):
        return core
    x, y, dx, dy, r = core
    # Circle, capsule and rectangle share the same construction. A centreline
    # wholly inside the core does not intersect its edges, but has zero gap.
    if any(abs(u-x) <= dx and abs(v-y) <= dy for u, v in (a, b)):
        return Fraction(0), 2*r
    if not dx or not dy:
        return squared_distance(a, b, (x-dx, y-dy), (x+dx, y+dy)), 2*r
    corners = [(x-dx, y-dy), (x+dx, y-dy), (x+dx, y+dy), (x-dx, y+dy)]
    return min(squared_distance(a, b, c, e)
               for c, e in zip(corners, corners[1:]+corners[:1])), 2*r


def clearance(data, request, minimum, *, vias=False, smd=False, rows=None):
    """Check one class of copper near a planned outer-layer trace."""
    require(not (vias and smd), "过孔与贴片焊盘须分开设置净距")
    number = geometry_number

    def ends(line):
        return [(number(line[t+"X"]), number(line[t+"Y"])) for t in ("start", "end")]

    limit = number(decoder.decode(minimum))
    require(limit > 0, "净距下限必须为正数")
    if rows is None:
        rows = dict(records(data))
    doc = request["document"]
    target = rows[doc, request["id"]][2]
    # TYAxisDirection flips schematic rows only. Native PCB data needs no Y conversion.
    axes = set()

    def check_axis(body):
        if "yAxisDirection" in body:
            marker = body["yAxisDirection"]
            require(marker in ("up", "down"), "PCB 坐标标记无效")
            axes.add(marker)
            require(len(axes) == 1, "PCB 坐标标记冲突")

    check_axis(target)
    a, b = ends(target)
    old, new = number(request["from_mil"]), number(request["to_mil"])
    result = dict(scope="same layer, other net LINE only; round ends; not DRC",
                  minimum_mil=minimum, compared=0, violations=0, newly_below=0, closest=None)
    if vias:
        pairs = blind_pairs(rows, doc)
        result.update(scope="other net VIA outer copper only; not drill clearance or DRC",
                      off_layer=0, unresolved_count=0, unresolved=[])
    if smd:
        result.update(scope="standalone same-layer SMD PAD only; excludes footprint pads and DRC",
                      off_layer=0, multilayer_excluded=0, components_not_expanded=0,
                      unresolved_count=0, unresolved=[])
    nearest = None
    kind = "PAD" if smd else "VIA" if vias else "LINE"
    for (uuid, item), (index, head, line) in rows.items():
        if uuid != doc:
            continue
        if smd and head["type"] == "COMPONENT":
            result["components_not_expanded"] += 1
        if head["type"] != kind or line["netName"] == request["net"]:
            continue
        if smd:
            layer = line["layerId"]
            require(type(layer) is int and layer in (1, 2, 12), "焊盘层编号无效")
            if layer == 12:
                result["multilayer_excluded"] += 1
                continue
            if layer != request["layer"]:
                result["off_layer"] += 1
                continue
            check_axis(line)
            shape = smd_geometry(a, b, line)
            if layer in line.get("unusedInnerLayers", []):
                shape = "hidden_layer"
            if isinstance(shape, str):
                result["unresolved_count"] += 1
                if len(result["unresolved"]) < 10:
                    result["unresolved"].append(dict(id=item, fileLine=index+1, net=line["netName"],
                                                     reason=shape))
                continue
            dist2, other = shape
        elif vias:
            via_type, rule = line["viaType"], line["ruleName"]
            layers = (1, 2) if via_type == "NORMAL" else (
                pairs.get(rule) if via_type == "BLIND" else None)
            if layers is None or request["layer"] in line.get("unusedInnerLayers", []):
                result["unresolved_count"] += 1
                if len(result["unresolved"]) < 10:
                    result["unresolved"].append(dict(id=item, fileLine=index+1, net=line["netName"],
                                                     viaType=via_type, ruleName=rule))
                continue
            if request["layer"] not in layers:
                result["off_layer"] += 1
                continue
            check_axis(line)
            other = number(line["viaDiameter"])
            require(0 < number(line["holeDiameter"]) < other, "过孔孔径或焊盘外径异常")
            center = number(line["centerX"]), number(line["centerY"])
            dist2 = squared_distance(a, b, center, center)
        else:
            if line["layerId"] != request["layer"]:
                continue
            check_axis(line)
            other = number(line["width"])
            require(other > 0, "邻线宽度必须为正")
            dist2 = squared_distance(a, b, *ends(line))
        r0, r1 = (old+other)/2, (new+other)/2
        below = dist2 < (limit+r1)**2
        result["compared"] += 1
        result["violations"] += int(below)
        result["newly_below"] += int(below and dist2 >= (limit+r0)**2)
        # Rounding is only for display. Prefer a violation if display precision ties.
        after = sqrt(dist2)-float(r1)
        rank = (not below, after)
        if nearest is None or rank < nearest:
            nearest = rank
            result["closest"] = dict(id=item, net=line["netName"], fileLine=index+1,
                                     before_mil=round(sqrt(dist2)-float(r0), 6),
                                     after_mil=round(after, 6), below=below)
            if smd:
                near = result["closest"]
                near.update(shape=line["defaultPad"]["padType"], number=line["num"], layer=layer,
                            contact=dist2 <= r1**2)
                for key in ("before_mil", "after_mil"):
                    near[key] = max(0, near[key])
            if vias:
                result["closest"].update(viaType=via_type, layers=list(layers),
                                         diameter_mil=str(line["viaDiameter"]))
    result["status"] = ("below_minimum" if result["violations"] else
                        "unresolved_pad" if smd and result["unresolved_count"] else
                        "unresolved_layer" if result.get("unresolved_count") else
                        "no_comparison" if not result["compared"] else "within_limit")
    return result


def reroute_plan(data, request, *, avoid_lines=False, tee=False):
    """Replace one LINE with a checked polyline or explicit T, retaining WIRE and ATTR."""
    import hashlib
    import route

    route.fields(request, "document group id route")
    doc, group, item, job = (request[k] for k in ("document", "group", "id", "route"))
    require(all(isinstance(k, str) and k.strip() for k in (doc, group, item)), "缺少图页、组或线段编号")
    rows = dict(records(data))
    require({page for page, _ in rows} == {doc} and rows[doc, None][2]["docType"] == "SCH_PAGE",
            "需要指定的单页 SCH_PAGE 快照")
    require((doc, group) in rows and (doc, item) in rows, "指定组或线段不存在")
    _, owner_head, owner = rows[doc, group]
    index, head, line = rows[doc, item]
    require(owner_head["type"] == "WIRE" and head["type"] == "LINE" and line["lineGroup"] == group,
            "目标须为指定 WIRE 的 LINE")
    require(set(head) == {"type", "ticket", "id"}, "不复制带附加字段的线段记录头")
    require(not (set(line) - set("lineGroup startX startY endX endY strokeColor strokeStyle "
                                 "fillColor strokeWidth fillStyle yAxisDirection locked".split())),
            "请先核对线段的附加属性")
    attrs, neighbors, ticket = [], [], 0
    for (_, other), (n, h, body) in rows.items():
        require(type(h.get("ticket")) is int and 0 <= h["ticket"] < 2**53, "图页 ticket 无效")
        ticket = max(ticket, h["ticket"])
        if h["type"] == "ATTR" and body["parentId"] in (item, group):
            require(body["parentId"] == group and body["key"] == "NET"
                    and body["valueVisible"] is False and body["keyVisible"] is False,
                    "仅支持组级隐藏 NET，其他标签需在编辑器中核实")
            attrs.append(body)
        if h["type"] == "LINE" and other != item:
            require(body["lineGroup"] != group, "目标 WIRE 已有多段或分支")
            neighbors.append((n+1, *[tuple(map(geometry_number, p)) for p in wire_groups.endpoints(body)]))
    require(len(attrs) == 1, "目标须有唯一的组级 NET 属性")
    require(all(v.get("locked", False) is False and v.get("groupId") in (None, "")
                for v in (owner, line, attrs[0])), "不改锁定或组合对象")
    pins, _, _ = route.parse(job, tee=tee)
    avoid_lines = avoid_lines or tee
    net = attrs[0]["value"]
    require(net == pins[0]["net"], "原图 NET 与接线计划不符")
    require(job["y_axis"] == "up" and line.get("yAxisDirection") == "up", "重排仅支持正 Y 朝上的图页和计划")
    old = tuple(tuple(pin["at"]) for pin in pins[:2])
    if tee:
        third = tuple(pins[2]["at"])
        require(squared_distance(*old, third, third) > 0, "第三脚已落在原线，请先核实已有分支")
    require(wire_groups.endpoints(line) == old and (old[0][0] == old[1][0] or old[0][1] == old[1][1]),
            "原线须为与计划起止点依次一致的正交直线")
    x0, y0, x1, y1 = job["bounds"]
    margin = job["margin"]
    nearby = []
    for n, a, b in neighbors:
        if (max(a[0], b[0]) < x0-margin or min(a[0], b[0]) > x1+margin
                or max(a[1], b[1]) < y0-margin or min(a[1], b[1]) > y1+margin):
            continue
        require(squared_distance(*old, a, b) > 0, f"原线接触第 {n} 行，先核实分支")
        nearby.append((n, a, b))

    def edge_clear(low, high):
        # Reject contact anywhere on a grid edge, including between grid points.
        for _, a, b in nearby:
            if (max(a[0], b[0]) < low[0]-margin or min(a[0], b[0]) > high[0]+margin
                    or max(a[1], b[1]) < low[1]-margin or min(a[1], b[1]) > high[1]+margin):
                continue
            if squared_distance(low, high, a, b) <= margin**2:
                return False
        return True

    if avoid_lines:
        step = job["grid"]
        nodes = ((x1-x0)//step+1)*((y1-y0)//step+1)
        require(nodes*len(nearby) <= 500000, "邻线与栅格组合过多，请缩小改线窗口")
    if tee:
        draft = route.plan_tee(job, edge_clear=edge_clear, segment_limit=256)
    else:
        draft = route.plan(job, edge_clear=edge_clear if avoid_lines else None)
    require(draft is not None, "当前主线和窗口下无可行路径" if tee else "指定窗口无可行路径")
    paths = [wire["points"] for wire in draft["wires"]]
    require(len(paths) == (3 if tee else 1), "接线路径数量异常")
    edges = [(a, b) for path in paths for a, b in zip(path, path[1:])]
    require(len(edges) > 1, "路线未改变，无需生成副本")
    require(len(edges) <= 256 and ticket+len(edges)-1 < 2**53, "折点过多或 ticket 超出范围")
    # Check the entire simplified polyline independently of the search callback.
    closest = None
    for n, a, b in nearby:
        gap2 = min(squared_distance(u, v, a, b) for u, v in edges)
        require(gap2 > margin**2, f"新路径与第 {n} 行线段距离不足或接触")
        if closest is None or (gap2, n) < closest:
            closest = (gap2, n)
    extra = {}
    if avoid_lines:
        extra["line_avoidance"] = dict(margin=margin, considered=len(nearby),
                                       closest=None if closest is None else
                                       dict(fileLine=closest[1], distance=sqrt(closest[0])))
        if tee:
            extra["line_avoidance"]["paths"] = paths
        else:
            extra["line_avoidance"]["points"] = paths[0]

    lines = data.split(b"\n")
    prefix, body = lines[index].split(b"||", 1)
    additions = []
    for i, (u, v) in enumerate(edges):
        if i:
            seed = json.dumps([doc, group, item, u, v], separators=(",", ":")).encode()
            new_id = hashlib.sha256(seed).hexdigest()[:16]
            require((doc, new_id) not in rows and new_id not in additions, "新增 LINE 编号冲突")
            additions.append(new_id)
            prefix = json.dumps(dict(type="LINE", ticket=ticket+i, id=new_id), separators=(",", ":")).encode()
        record = prefix+b"||"+body
        for key, value in zip(("startX", "startY", "endX", "endY"), (*u, *v)):
            if value != line[key]:
                record = replace_number(record, key, value)
        if i:
            lines.insert(-1, record)
        else:
            lines[index] = record
    result = b"\n".join(lines)
    readback = dict(records(result))
    segments = [wire_groups.endpoints(b) for _, h, b in readback.values()
                if h["type"] == "LINE" and b["lineGroup"] == group]
    require(segments == [(tuple(a), tuple(b)) for a, b in edges], "生成后的折点与计划不符")
    if "comparison" in draft:
        extra["comparison"] = draft["comparison"]
    if "leads" in draft:
        extra["leads"] = draft["leads"]
    if tee:
        extra["tee"] = wire_groups.tee_readback(readback, doc, group, pins, draft["junction"])
        extra["tee"].update(third=pins[2], trunk_length=draft["trunk_length"],
                            branch_length=draft["branch_length"])
    return result, dict(document=doc, group=group, id=item, net=net, fileLine=index+1,
                        segments=len(edges), length=draft["length"], bends=draft["bends"],
                        neighbors=len(neighbors), added=len(additions), endpoints=old, **extra)


def repair_plan(data, request):
    rows = dict(records(data))
    index, field, value = wire_groups.extension(rows, request, squared_distance)
    before = wire_groups.inspect(rows.items())
    require(before["issues_count"] == 1, "基线须只有一处组内端点分离")
    issue = before["issues"][0]
    require(issue["code"] == "DISCONNECTED_ENDPOINTS" and issue["components"] == 2
            and issue["group"] == request["group"] and issue["document"] == request["document"],
            "指定的 WIRE 未分成两块或还有其他组内问题")
    lines = data.split(b"\n")
    lines[index] = replace_number(lines[index], field, value)
    expected = b"\n".join(lines)
    after = wire_groups.inspect(records(expected))
    require(after["status"] == "connected", "修复后仍有组内问题")
    return expected, dict(fileLine=index+1, field=field, planned_native_value=str(value),
                          before=before, planned=after, scope="LINE endpoints only; no pin or netlist verification")


def deviations(expected, actual):
    left, right = dict(records(expected)), dict(records(actual))
    changes = []
    for key in sorted(left.keys() | right.keys(), key=str):
        a, b = left.get(key), right.get(key)
        if a == b and repr(a) == repr(b):
            continue
        row = a or b
        issue = dict(document=key[0], id=key[1], fileLine=row[0]+1,
                     locked=row[2].get("locked"), net=row[2].get("netName"))
        if a and b:
            issue["fields"] = sorted(k for k in a[2].keys() | b[2].keys()
                                     if k not in a[2] or k not in b[2] or repr(a[2][k]) != repr(b[2][k]))
            if a[1]["type"] == b[1]["type"] == "ATTR" and a[2].get("key") == b[2].get("key") == "NET":
                issue.update(expected_net=a[2].get("value"), actual_net=b[2].get("value"))
            if "width" in issue["fields"]:
                issue.update(expected_mil=str(a[2].get("width")), actual_mil=str(b[2].get("width")))
        else:
            issue["change"] = "missing" if a else "added"
        changes.append(issue)
    return changes or [dict(change="serialization", detail="空白、编码或数字写法变化，需复查")]


def spacing_checks(data, request, args, rows=None):
    for key in ("clearance", "via_clearance", "smd_clearance"):
        minimum = getattr(args, "min_" + key + "_mil", None)
        if minimum is not None:
            yield key, clearance(data, request, minimum, vias=key == "via_clearance",
                                 smd=key == "smd_clearance", rows=rows)


def width_options(data, request, args, spec):
    """Read-only, discrete alternatives. Only the original order determines success."""
    plan(data, request)  # Enforce the same identity, lock and baseline checks as widen.
    target = dc_path.number(request["to_mil"], True)
    old = dc_path.number(request["from_mil"], True)
    require(1 <= len(args.alternatives_mil) <= 15, "请提供 1 到 15 个备选线宽")
    widths = [dc_path.number(decoder.decode(s), True) for s in args.alternatives_mil]
    require(len(set(widths)) == len(widths) and all(old < w < target for w in widths),
            "备选线宽须互异且严格介于原宽和修订单目标之间，目标档会自动加入")
    rows = dict(records(data))
    options, passing, limits = [], [], {}
    for width in sorted(widths) + [target]:
        proposed = dict(request, to_mil=width)
        dc = dc_path.assess(rows, proposed, spec, squared_distance)
        failed = [] if dc["status"] == "within_limit" else ["dc_budget"]
        nearest = {}
        for key, result in spacing_checks(data, proposed, args, rows):
            require(result["compared"] and not result.get("unresolved_count"),
                    f"{key} 无可比对象或仍有未解析的对象，无法比较线宽")
            limits[key] = result["minimum_mil"]
            near = result["closest"]
            nearest[key] = {k: near[k] for k in ("fileLine", "net", "after_mil", "below")}
            if result["status"] != "within_limit":
                failed.append(key)
        require(nearest, "至少指定一类净距下限")
        if not failed:
            passing.append(str(width))
        options.append(dict(width_mil=str(width), drop_mv=dc["after_mv"], margin_mv=dc["margin_mv"],
                            nearest=nearest, failed=failed))
    status = "target_passes" if not options[-1]["failed"] else "alternatives_only" if passing else "none_pass"
    return dict(status=status, passing_mil=passing, max_drop_mv=dc["max_drop_mv"],
                amps=dc["amps"], temp_c=dc["temp_c"], minimum_mil=limits, options=options,
                scope="Discrete estimates only. Source format checked. No candidate, edits or DRC.")


def chamfer_options(data, request, others):
    """Share discrete comparison between CLI-validated checks and offline previews."""
    import pcb_corner

    target = request["setback_mil"]
    require(type(target) is int and 1 <= len(others) <= 15
            and all(v.isascii() and v.isdecimal() and 0 < int(v) < target for v in others),
            "请提供 1 至 15 个小于目标退距的正整数 mil")
    values = sorted(set(map(int, others)))
    require(len(values) == len(others), "备选退距重复")
    options = []
    for value in values + [target]:
        _, result = pcb_corner.plan(data, dict(request, setback_mil=value), records, replace_number,
                                    geometry_number, squared_distance, pad_geometry=smd_geometry,
                                    compare_only=True)
        options.append(result)
    passed = [row["setback_mil"] for row in options if row["status"] == "planned"]
    return dict(target_mil=target, passing_mil=passed, options=options,
                status="target_passes" if target in passed else "target_blocked")


def run(args, exe):
    source = args.source
    require(source.suffix.lower() in (".epcb2", ".esch2"), "选择 .esch2 或 .epcb2 源文件")
    data = source.read_bytes()
    report = dict(mode=args.mode, source=source.name, baseline=check(exe, source))
    require(source.read_bytes() == data, "校验期间源文件发生变化")
    if not report["baseline"]["ok"] or report["baseline"]["warnings"]:
        return report, 1
    if args.mode == "pair-length":
        import pair_length
        require(source.suffix.lower() == ".epcb2", "差分线长需要 PCB 快照")
        raw = args.request.read_bytes()
        spec = decoder.decode(raw.decode("utf-8-sig").strip())
        result = pair_length.inspect(dict(records(data)), spec, squared_distance)
        require(source.read_bytes() == data and raw == args.request.read_bytes(), "检查期间输入发生变化")
        report["pair_length"] = result
        return report, int(result["status"] == "over_limit")
    if args.mode == "via-drills":
        import via_drills
        require(source.suffix.lower() == ".epcb2", "过孔钻孔与孔环检查需要 PCB 快照")
        gap = geometry_number(decoder.decode(args.min_drill_gap_mil))
        ring = geometry_number(decoder.decode(args.min_ring_mil))
        result = via_drills.inspect(dict(records(data)), geometry_number, gap, ring)
        require(source.read_bytes() == data, "检查期间 PCB 发生变化")
        report["via_drills"] = result
        return report, int(result["status"] != "within_limit")
    if args.mode == "via-spacing":
        import via_spacing
        require(source.suffix.lower() == ".epcb2", "走线到过孔净距检查需要 PCB 快照")
        minimum = geometry_number(decoder.decode(args.min_via_clearance_mil))
        result = via_spacing.inspect(dict(records(data)), geometry_number, squared_distance,
                                     blind_pairs, minimum)
        require(source.read_bytes() == data, "检查期间 PCB 发生变化")
        report["via_spacing"] = result
        return report, int(result["status"] != "within_limit")
    if args.mode == "spacing":
        import trace_spacing
        require(source.suffix.lower() == ".epcb2", "线间净距检查需要 PCB 快照")
        minimum = geometry_number(decoder.decode(args.min_clearance_mil))
        report["spacing"] = trace_spacing.inspect(dict(records(data)), geometry_number,
                                                  squared_distance, minimum)
        require(source.read_bytes() == data, "检查期间 PCB 发生变化")
        return report, 0 if report["spacing"]["status"] == "within_limit" else 1
    if args.mode == "bends":
        import trace_bends
        require(source.suffix.lower() == ".epcb2", "走线转角检查需要 PCB 快照")
        options = {"contacts": True} if getattr(args, "contacts", False) else {}
        report["bends"] = trace_bends.inspect(dict(records(data)), geometry_number, **options)
        require(source.read_bytes() == data, "检查期间 PCB 发生变化")
        ok = report["bends"]["status"] == "no_flagged_pairs"
        if options:
            ok = ok and report["bends"]["contacts"]["status"] == "clear"
        return report, 0 if ok else 1
    if args.mode == "wire-groups":
        require(source.suffix.lower() == ".esch2", "导线组检查仅支持 .esch2 图页")
        rows = dict(records(data))
        report["wire_groups"] = wire_groups.inspect(rows.items())
        ok = report["wire_groups"]["status"] == "connected"
        if getattr(args, "contacts", False):
            import wire_contacts
            report["contacts"] = wire_contacts.inspect(rows)
            ok = ok and report["contacts"]["status"] == "clear"
        require(source.read_bytes() == data, "端点检查期间图页发生变化")
        return report, 0 if ok else 1
    if args.mode == "validate":
        return report, 0
    reroute = args.mode in ("reroute-wire", "audit-route")
    wire = reroute or args.mode in ("repair-wire", "audit-wire")
    suffix = ".esch2" if wire else ".epcb2"
    order = args.request.read_bytes()
    request = decoder.decode(order.decode("utf-8-sig"))
    if args.mode == "chamfer-options":
        require(source.suffix.lower() == ".epcb2", "比较退距需要 PCB 快照")
        report["comparison"] = chamfer_options(data, request, args.alternatives_mil)
        require(source.read_bytes() == data and args.request.read_bytes() == order,
                "比较期间 PCB 或修订单发生变化")
        return report, 0 if report["comparison"]["status"] == "target_passes" else 1
    if args.mode == "width-options":
        require(source.suffix.lower() == ".epcb2", "比较线宽需要 PCB 快照")
        raw = args.dc_budget.read_bytes()
        spec = decoder.decode(raw.decode("utf-8-sig"))
        report["comparison"] = width_options(data, request, args, spec)
        report["target"] = {k: str(v) for k, v in request.items()}
        require(source.read_bytes() == data and args.request.read_bytes() == order
                and args.dc_budget.read_bytes() == raw, "比较期间 PCB、修订单或预算发生变化")
        return report, 0 if report["comparison"]["status"] == "target_passes" else 1
    require(source.suffix.lower() == args.candidate.suffix.lower() == suffix, "输入和副本需要 " + suffix)
    if args.mode in ("chamfer", "audit-chamfer"):
        import pcb_corner
        expected, report["chamfer"] = pcb_corner.plan(
            data, request, records, replace_number, geometry_number, squared_distance, pad_geometry=smd_geometry)
        if expected is None:
            return report, 1
    elif reroute:
        expected, report["reroute"] = reroute_plan(
            data, request, avoid_lines=getattr(args, "avoid_lines", False), tee=getattr(args, "tee", False))
    elif wire:
        expected, report["repair"] = repair_plan(data, request)
        report["target"] = {k: ([str(x) for x in v] if isinstance(v, list) else v)
                            for k, v in request.items()}
    else:
        expected = plan(data, request)
        report["target"] = {k: str(v) for k, v in request.items()}
    if args.mode in ("audit", "audit-wire", "audit-route", "audit-chamfer"):
        actual = args.candidate.read_bytes()
        report["candidate"] = check(exe, args.candidate)
        require(args.candidate.read_bytes() == actual, "校验期间候选文件发生变化")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ("preview" + suffix)
            path.write_bytes(expected)
            report["candidate"] = check(exe, path)
            actual = path.read_bytes()
    require(source.read_bytes() == data, "生成期间源文件发生变化")
    if not report["candidate"]["ok"] or report["candidate"]["warnings"]:
        return report, 1
    if wire:
        report["candidate_groups"] = wire_groups.inspect(records(actual))
    report["exact"] = actual == expected
    if not report["exact"]:
        diff = deviations(expected, actual)
        report.update(unexpected_count=len(diff), unexpected=diff[:10])
        return report, 1
    if reroute and report["candidate_groups"]["status"] != "connected":
        return report, 1
    checks = []
    for key, result in spacing_checks(data, request, args):
        report[key] = result
        checks.append(result["status"])
    budget = getattr(args, "dc_budget", None)
    if budget is not None:
        raw = budget.read_bytes()
        spec = decoder.decode(raw.decode("utf-8-sig"))
        report["dc_budget"] = dc_path.assess(dict(records(data)), request, spec, squared_distance)
        checks.append(report["dc_budget"]["status"])
        require(budget.read_bytes() == raw, "预检期间压降预算发生变化")
    if checks:
        require(source.read_bytes() == data, "预检期间源文件发生变化")
        if args.mode == "audit":
            require(args.candidate.read_bytes() == actual, "预检期间候选文件发生变化")
        if any(status != "within_limit" for status in checks):
            return report, 1
    require(args.request.read_bytes() == order, "复验期间修订单发生变化")
    if args.mode in ("widen", "repair-wire", "reroute-wire", "chamfer"):
        require(source.read_bytes() == data, "写入副本前源文件发生变化")
        with args.candidate.open("xb") as out:
            out.write(expected)
        require(args.candidate.read_bytes() == expected, "副本回读不一致")
        report["created"] = args.candidate.name
    return report, 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exe", help="可信官方 CLI 的路径")
    cmd = p.add_subparsers(dest="mode", required=True)
    for name, desc in [("validate", "严格校验原生文件"), ("wire-groups", "只读核对图页组内端点"),
                       ("chamfer-options", "只读比较不同倒角退距的铜边净距"),
                       ("chamfer", "另存一个 PCB 直角改成两个 135 度内角的副本"),
                       ("audit-chamfer", "只读核对 PCB 倒角副本"),
                       ("pair-length", "核对同一外层两条直线链的长度差与可选时延偏斜预算"),
                       ("via-drills", "核对普通通孔型过孔的名义孔环宽度和孔边间距，包含同网"),
                       ("via-spacing", "只读检查两外层异网直线到过孔外环的净距"),
                       ("spacing", "按指定净距只读检查外层异网直线的铜边"),
                       ("bends", "只读检查外层同网直线的共端点转角"),
                       ("repair-wire", "另存一处原理图端点修复副本"),
                       ("audit-wire", "只读核对端点修复副本"),
                       ("reroute-wire", "在新图页副本中将一根直线改为避障折线"),
                       ("audit-route", "按接线修订单核对图页副本"),
                       ("width-options", "只读比较原修订单和备选线宽的压降及净距"),
                       ("widen", "写出单线加宽副本"),
                       ("audit", "只读复核单线加宽副本")]:
        sub = cmd.add_parser(name, help=desc)
        sub.add_argument("source", type=Path)
        if name == "pair-length":
            sub.add_argument("request", type=Path, help="指定文档、层、端点、线长差上限和可选 timing 的 JSON")
        if name == "via-drills":
            sub.add_argument("--min-drill-gap-mil", required=True, help="孔边到孔边的正数下限，单位 mil")
            sub.add_argument("--min-ring-mil", required=True, help="单侧名义孔环宽度的正数下限，单位 mil")
        if name == "via-spacing":
            sub.add_argument("--min-via-clearance-mil", required=True, help="异网线边到过孔外环最小净距，正数 mil")
        if name == "spacing":
            sub.add_argument("--min-clearance-mil", required=True, help="本次筛查的统一铜边净距，正数 mil")
        if name == "bends":
            sub.add_argument("--contacts", action="store_true", help="增查同层中心线接触，分列异网、空网、同网")
        if name == "wire-groups":
            sub.add_argument("--contacts", action="store_true", help="区分同页导线的跨组共端点、T 接、重叠与交叉")
        if name in ("chamfer", "audit-chamfer", "widen", "audit", "repair-wire", "audit-wire", "reroute-wire", "audit-route"):
            sub.add_argument("request", type=Path)
            sub.add_argument("candidate", type=Path)
        if name in ("reroute-wire", "audit-route"):
            sub.add_argument("--tee", action="store_true", help="按三脚修订单拆分主线并加入支线，自动避开邻线")
            sub.add_argument("--avoid-lines", action="store_true", help="寻路时避开窗口内的同页其他 LINE")
        if name == "chamfer-options":
            sub.add_argument("request", type=Path)
            sub.add_argument("--alternatives-mil", nargs="+", required=True, help="小于目标退距的备选正整数 mil")
        if name == "width-options":
            sub.add_argument("request", type=Path)
            sub.add_argument("--alternatives-mil", nargs="+", required=True, help="原宽与目标之间的备选线宽")
        if name in ("widen", "audit", "width-options"):
            sub.add_argument("--dc-budget", type=Path, required=name == "width-options",
                             help="供电与回流直线串联路径压降预算 JSON")
            sub.add_argument("--min-clearance-mil", help="同层异网直线最小净距，正数，单位 mil")
            sub.add_argument("--min-via-clearance-mil", help="异网过孔外环到线边最小净距，正数，单位 mil")
            sub.add_argument("--min-smd-clearance-mil", help="同层异网独立贴片焊盘到线边最小净距，单位 mil")
    args = p.parse_args()
    try:
        exe = args.exe or shutil.which("lceda-pro") or shutil.which("easyeda-pro")
        require(exe, "未发现官方 CLI，请安装专业版或用 --exe 指定")
        result, code = run(args, exe)
    except (OSError, ValueError, TypeError, LookupError, ArithmeticError, subprocess.SubprocessError) as e:
        result, code = dict(error=str(e)[:500], mode=args.mode), 2
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
