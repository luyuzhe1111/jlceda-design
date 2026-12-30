"""Screen transformed schematic and PCB placement envelopes, in one coordinate frame."""
from decimal import Decimal, localcontext
import re
from itertools import combinations, product

from vendor.check_exports import require


def rectangle(box, name):
    require(isinstance(box, list) and len(box) == 4
            and all(isinstance(v, Decimal) and v.is_finite() for v in box),
            f"{name}: 外框需要四个有限数值")
    require(box[0] < box[2] and box[1] < box[3], f"{name}: 外框须为正面积的 [xmin,ymin,xmax,ymax]")
    return box


def nearest(a, b):
    """Return a closest point on each closed rectangle, in input order."""
    first, second = [], []
    for i in (0, 1):
        if a[i+2] < b[i]:
            x, y = a[i+2], b[i]
        elif b[i+2] < a[i]:
            x, y = a[i], b[i+2]
        else:
            x = y = max(a[i], b[i])
        first.append(x)
        second.append(y)
    return first, second


def edge_points(box, area):
    """An inside box's nearest area boundary, with deterministic ties."""
    i = min(range(4), key=lambda k: abs(box[k]-area[k]))
    first = list(box[:2])
    first[i % 2] = box[i]
    second = first.copy()
    second[i % 2] = area[i]
    return first, second, ("xmin", "ymin", "xmax", "ymax")[i]


def gap_rule(value):
    require(isinstance(value, str) and len(value) <= 110
            and re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", value), "间距须为正十进制数")
    n = Decimal(value)
    require(n > 0 and n.adjusted() <= 100 and n.as_tuple().exponent >= -100, "间距无效或超出范围")
    return n


def analyze(plan, *, item_gap=None, keepout_gap=None, edge_gap=None):
    rules = {k: gap_rule(v) for k, v in (("item", item_gap), ("keepout", keepout_gap),
                                         ("edge", edge_gap)) if v is not None}
    with localcontext() as ctx:
        # Coordinates and thresholds span at most 101 integer and 100 fractional places.
        # Preserve both exact squares and their sum before rounding display values.
        ctx.prec = 410
        return analyze_boxes(plan, rules)


def analyze_boxes(plan, rules):
    require(isinstance(plan, dict) and set(plan) == {"kind", "unit", "area", "items", "keepouts"},
            "请仅提供 kind、unit、area、items、keepouts 五项")
    kind, unit = plan["kind"], plan["unit"]
    require(kind in ("sch", "pcb") and unit in ("mm", "mil", "10mil"), "图种或单位无效")
    area = rectangle(plan["area"], "area")
    seen = set()

    def read(group):
        rows = plan[group]
        require(isinstance(rows, list) and (rows or group == "keepouts"), f"{group} 列表无效")
        fields = {"id", "box", "side"} if kind == "pcb" else {"id", "box"}
        for index, row in enumerate(rows):
            require(isinstance(row, dict) and set(row) == fields,
                    f"{group}[{index}]: 需要字段 {sorted(fields)}")
            name = row["id"]
            require(isinstance(name, str) and name and name == name.strip()
                    and name.isprintable() and name not in seen, f"编号无效或重复：{name!r}")
            seen.add(name)
            side = row.get("side", "both")
            require(side in ("top", "bottom", "both"), f"{name}: 面别无效")
            yield name, side, rectangle(row["box"], name)

    items, zones = list(read("items")), list(read("keepouts"))
    errors = []
    stats = {k: dict(kind=k, minimum=str(v), compared=0, below=0, at_minimum=0, closest=None)
             for k, v in rules.items()}
    if rules:
        require(all(x.adjusted() <= 100 and x.as_tuple().exponent >= -100
                    for box in [area]+[row[2] for row in items+zones] for x in box),
                "间距检查坐标超出范围")
    best = {}

    def measure(kind, objects, p, q, *, edge=None, reported=False):
        row = stats[kind]
        row["compared"] += 1
        dist2 = sum((x-y)**2 for x, y in zip(p, q))
        minimum2 = rules[kind]**2
        row["below"] += int(dist2 < minimum2)
        row["at_minimum"] += int(dist2 == minimum2)
        violation = dist2 < minimum2 and not reported
        closer = kind not in best or dist2 < best[kind]
        if not (closer or violation):
            return
        witness = dict(objects=objects, points=[list(map(str, xy)) for xy in (p, q)],
                       gap=str(dist2.sqrt().quantize(Decimal("0.000001"))), squared=str(dist2))
        if edge:
            witness["boundary"] = edge
        if closer:
            best[kind] = dist2
            row["closest"] = witness
        if violation:
            errors.append(dict(code=kind.upper()+"_GAP", minimum=str(rules[kind]), **witness))

    for name, side, box in items:
        if not (area[0] <= box[0] and area[1] <= box[1]
                and area[2] >= box[2] and area[3] >= box[3]):
            errors.append(dict(code="OUTSIDE", objects=[name], box=list(map(str, box))))
        elif "edge" in rules:
            p, q, edge = edge_points(box, area)
            measure("edge", [name], p, q, edge=edge)

    def compare(pairs, code, kind):
        for (one, a_side, a), (two, b_side, b) in pairs:
            if a_side != b_side and "both" not in (a_side, b_side):
                continue
            x0, y0 = max(a[0], b[0]), max(a[1], b[1])
            x1, y1 = min(a[2], b[2]), min(a[3], b[3])
            if x0 <= x1 and y0 <= y1:
                errors.append(dict(code=code, objects=[one, two], touch=x0 == x1 or y0 == y1,
                                   box=list(map(str, (x0, y0, x1, y1)))))
            if kind in rules:
                measure(kind, [one, two], *nearest(a, b), reported=x0 <= x1 and y0 <= y1)

    compare(combinations(items, 2), "COLLISION", "item")
    compare(product(items, zones), "KEEPOUT", "keepout")
    for key, row in stats.items():
        if not row["compared"]:
            errors.append(dict(code="NO_COMPARISON", kind=key))
    result = dict(kind=kind, unit=unit, item_count=len(items), keepout_count=len(zones),
                  geometry_ok=not errors, errors=errors)
    if stats:
        result["gaps"] = list(stats.values())
    return result
