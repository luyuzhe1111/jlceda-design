"""Check the printed stroke of an orthogonal wire against supplied text rectangles."""
from decimal import Decimal, localcontext

import bounds
from vendor.check_exports import require


def number(value):
    require(isinstance(value, Decimal) and value.is_finite()
            and abs(value.as_tuple().exponent) <= 100 and value.adjusted() <= 100,
            "导线与文字检查需要范围内的有限数值")
    return value


def validate(plan, spec):
    require(isinstance(spec, dict) and set(spec) == {"unit", "y_axis", "stroke", "minimum", "boxes"},
            "文字外框需要 unit、y_axis、stroke、minimum、boxes 五项")
    unit, axis = spec["unit"], spec["y_axis"]
    require(unit in ("10mil", "mm", "mil") and plan.get("unit", unit) == unit,
            "文字外框与接线方案的单位不符或无效")
    require(axis in ("up", "down") and plan.get("y_axis") == axis, "需明确并统一两个输入的 Y 轴方向")
    width, minimum = number(spec["stroke"]), number(spec["minimum"])
    require(width > 0 and minimum >= 0, "笔画宽度须为正，最小留白不得为负")
    boxes = spec["boxes"]
    require(isinstance(boxes, list) and boxes, "至少需要一个文字外框")
    seen = set()
    for item in boxes:
        require(isinstance(item, dict) and set(item) == {"id", "box"}, "每个文字框需要 id 和 box")
        name = item["id"]
        require(isinstance(name, str) and name and name == name.strip() and name.isprintable()
                and name not in seen, "文字框编号无效或重复")
        seen.add(name)
        for coord in bounds.rectangle(item["box"], name):
            number(coord)
    return unit, width, minimum, boxes


def edge_filter(job, spec):
    """Build a cached, exact stroke clearance test for whole grid edges."""
    from functools import lru_cache

    _, width, minimum, boxes = validate(job, spec)
    x0, y0, x1, y1 = job["bounds"]
    step = job["grid"]
    nodes = ((x1-x0)//step+1)*((y1-y0)//step+1)
    require(nodes*(len(boxes)+len(job["avoid"])) <= 4000000, "请缩小窗口或减少文字框与障碍组合")
    with localcontext() as ctx:
        ctx.prec = 410
        radius = width/2
        reach = radius+minimum
        limit2 = reach**2
        rectangles = [item["box"] for item in boxes]

    @lru_cache(maxsize=100000)
    def clear(low, high):
        with localcontext() as ctx:
            ctx.prec = 410
            for left, bottom, right, top in rectangles:
                dx = max(0, left-high[0], low[0]-right)
                dy = max(0, bottom-high[1], low[1]-top)
                if dx > reach or dy > reach:
                    continue
                distance2 = dx*dx + dy*dy
                if distance2 < limit2 or (not minimum and distance2 == limit2):
                    return False
        return True

    return clear


def inspect(plan, spec):
    """Run after check_wires.analyze has validated the plan's point and identity fields."""
    unit, width, minimum, boxes = validate(plan, spec)
    segments = sum(len(w["points"])-1 for w in plan["wires"])
    require(segments*len(boxes) <= 200000, "线段与文字框组合过多，请按图页分区检查")
    hits, closest = [], None
    checked = skipped = equal = 0
    with localcontext() as ctx:
        ctx.prec = 410
        radius = width/2
        threshold = (radius+minimum)**2
        for wire in plan["wires"]:
            points = wire["points"]
            for index, (a, b) in enumerate(zip(points, points[1:]), 1):
                for value in (*a, *b):
                    number(value)
                if a == b or (a[0] != b[0] and a[1] != b[1]):
                    skipped += 1
                    continue
                segment = min(a, b) + max(a, b)
                for item in boxes:
                    checked += 1
                    p, q = bounds.nearest(segment, item["box"])
                    dist2 = sum((x-y)**2 for x, y in zip(p, q))
                    hit = dist2 <= radius**2 or dist2 < threshold
                    equal += int(not hit and dist2 == threshold)
                    if not hit and closest is not None and dist2 >= best:
                        continue
                    row = dict(wire=wire["id"], segment=index, net=wire["net"], text=item["id"],
                               points=[list(map(str, xy)) for xy in (p, q)], squared=str(dist2),
                               gap=str((dist2.sqrt()-radius).quantize(Decimal("0.000001"))))
                    if closest is None or dist2 < best:
                        best, closest = dist2, row
                    if hit:
                        code = ("TEXT_OVERLAP" if dist2 < radius**2 else
                                "TEXT_TOUCH" if dist2 == radius**2 else "TEXT_GAP")
                        hits.append(dict(code=code, **row))

    return dict(text_ok=not hits and not skipped and checked > 0, text_unit=unit,
                stroke=str(width), minimum_text_gap=str(minimum), text_pairs=checked,
                text_skipped_segments=skipped, text_at_minimum=equal,
                closest_text=[] if closest is None else [closest], text_issues=hits)
