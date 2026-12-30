"""DC budget for two declared, unbranched PCB LINE chains. No current inference."""
from collections import defaultdict
from decimal import Decimal as D, localcontext
from fractions import Fraction
from types import SimpleNamespace

import calc
from vendor.check_exports import require


def number(value, positive=False):
    require(type(value) in (int, D), "预算与几何参数必须为数字")
    n = D(value)
    require(n.is_finite() and abs(n.as_tuple().exponent) <= 16 and abs(n) < 10**15
            and (not positive or n > 0), "路径参数的数值、精度或正负号无效")
    return n


def point(pair):
    require(isinstance(pair, list) and len(pair) == 2, "端点需要两个 mil 坐标")
    return tuple(number(x) for x in pair)


def trace(rows, req, leg, axes, distance):
    """Walk from terminal to terminal. Reject contacts outside adjacent joints."""
    keys = {"net", "layer", "finished_um", "start", "end"}
    require(isinstance(leg, dict) and set(leg) == keys, "路径字段不完整或多余")
    return line_chain(rows, req["document"], leg, axes, distance, edit=req)


def line_chain(rows, document, leg, axes, distance, edit=None):
    """Order a complete unbranched LINE chain, optionally checking proposed copper width."""
    net, layer = leg["net"], leg["layer"]
    require(isinstance(net, str) and net.strip() and type(layer) is int and layer in (1, 2),
            "路径须指定网络和外层 1 或 2")
    start, end = point(leg["start"]), point(leg["end"])
    require(start != end, "路径两端重合")
    graph = defaultdict(list)
    lines = {}
    for (doc, item), (i, head, body) in rows.items():
        if doc != document or body.get("netName") != net or head["type"] == "NET":
            continue
        kind = head["type"]
        require(kind == "LINE", f"{net} 第 {i+1} 行含 {kind}，仅支持纯直线网络")
        require(type(body["layerId"]) is int and body["layerId"] == layer,
                f"{net} 第 {i+1} 行跨层，请人工复核")
        if "yAxisDirection" in body:
            axes.add(body["yAxisDirection"])
            require(len(axes) == 1 and axes <= {"up", "down"}, "PCB 坐标标记冲突或无效")
        a, b = (point([body[t+"X"], body[t+"Y"]]) for t in ("start", "end"))
        require(a != b and type(body.get("locked")) is bool, f"第 {i+1} 行零长或锁定状态未知")
        old = number(body["width"], True)
        new = number(edit["to_mil"], True) if edit and item == edit["id"] else old
        lines[item] = SimpleNamespace(a=a, b=b, old=old, new=new, index=i+1, locked=body["locked"])
        graph[a].append((item, b))
        graph[b].append((item, a))

    require(len(graph[start]) == len(graph[end]) == 1, f"{net} 端点缺失或不是单一末端")
    here, previous = start, None
    path = []
    while here != end:
        choices = [(item, p) for item, p in graph[here] if item != previous]
        require(len(choices) == 1, f"{net} 路径断开或分支，须核实分流")
        item, nxt = choices[0]
        if previous is not None:
            u = tuple(x-y for x, y in zip(here, last))
            v = tuple(x-y for x, y in zip(nxt, here))
            require(u[0]*v[0]+u[1]*v[1] >= 0, f"{net} 路径折返或重叠")
        path.append(item)
        last, here, previous = here, nxt, item
        require(len(path) <= 400, "单程超过 400 段，请分段复核")
    require(len(path) == len(lines), f"{net} 有未覆盖线段，检查断线、中途分支或环路")
    # Widening is monotonic. Candidate capsules cover both before and after.
    for i, item in enumerate(path):
        a = lines[item]
        for other in path[i+2:]:
            b = lines[other]
            r = Fraction(a.new+b.new)/2
            require(distance(*(tuple(map(Fraction, p)) for p in (a.a, a.b, b.a, b.b))) > r*r,
                    f"{net} 第 {a.index} 与 {b.index} 行非相邻铜接触")
    return [(item, lines[item]) for item in path]


def assess(rows, req, spec, distance):
    keys = {"document", "amps", "temp_c", "max_drop_mv", "supply", "return"}
    require(isinstance(spec, dict) and set(spec) == keys and spec["document"] == req["document"],
            "压降预算字段或 PCB 文档标识不符")
    with localcontext() as ctx:
        ctx.prec = 72
        amps, temp = number(spec["amps"], True), number(spec["temp_c"])
        limit = number(spec["max_drop_mv"], True)
        legs, parts, axes = {}, [], set()
        for name in ("supply", "return"):
            leg = spec[name]
            chain = trace(rows, req, leg, axes, distance)
            thick = number(leg["finished_um"], True)
            length = before = after = D(0)
            for item, line in chain:
                mm = sum((x-y)**2 for x, y in zip(line.a, line.b)).sqrt()*D("0.0254")

                def loss(width):
                    args = SimpleNamespace(amps=amps, temp_c=temp, section=[(mm, width*D("0.0254"), thick)])
                    return calc.copper(args)["mV"]

                old, new = loss(line.old), loss(line.new)
                length += mm
                before += old
                after += new
                parts.append(dict(id=item, fileLine=line.index, net=leg["net"], layer=leg["layer"],
                                  locked=line.locked, width_mil=line.new, area_mm2=line.new*D("0.0254")*thick/1000,
                                  length_mm=mm, before_mv=old, after_mv=new))
            legs[name] = dict(net=leg["net"], layer=leg["layer"], segments=len(chain),
                              finished_um=thick, length_mm=length, before_mv=before, after_mv=after)
        require(legs["supply"]["net"] != legs["return"]["net"], "供电与回流网络须不同")
        target = next((p for p in parts if p["id"] == req["id"]), None)
        require(target is not None, "目标线段不在指定路径上")
        before = sum(p["before_mv"] for p in parts)
        after = sum(p["after_mv"] for p in parts)

        def display(record):
            return {k: float(v) if isinstance(v, D) else v for k, v in record.items()}

        def extremes(field, pick):
            value = pick(p[field] for p in parts)
            hits = [display(p) for p in parts if p[field] == value]
            return dict(count=len(hits), segments=hits[:8])

        return dict(status="within_limit" if after <= limit else "over_budget",
                    amps=float(amps), temp_c=float(temp), max_drop_mv=float(limit),
                    before_mv=float(before), after_mv=float(after), saved_mv=float(before-after),
                    margin_mv=float(limit-after), target=display(target),
                    legs={k: display(v) for k, v in legs.items()},
                    smallest_area=extremes("area_mm2", min), largest_drop=extremes("after_mv", max),
                    scope="Declared series LINEs only. No pads, planes, vias, connections, heat or DRC.")
