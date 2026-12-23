"""Screen transformed schematic and PCB placement envelopes, in one coordinate frame."""
from decimal import Decimal
from itertools import combinations, product

from vendor.check_exports import require


def rectangle(box, name):
    require(isinstance(box, list) and len(box) == 4
            and all(isinstance(v, Decimal) and v.is_finite() for v in box),
            f"{name}: 外框需要四个有限数值")
    require(box[0] < box[2] and box[1] < box[3], f"{name}: 外框须为正面积的 [xmin,ymin,xmax,ymax]")
    return box


def analyze(plan):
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
    for name, side, box in items:
        if not (area[0] <= box[0] and area[1] <= box[1]
                and area[2] >= box[2] and area[3] >= box[3]):
            errors.append(dict(code="OUTSIDE", objects=[name], box=list(map(str, box))))

    def compare(pairs, code):
        for (one, a_side, a), (two, b_side, b) in pairs:
            if a_side != b_side and "both" not in (a_side, b_side):
                continue
            x0, y0 = max(a[0], b[0]), max(a[1], b[1])
            x1, y1 = min(a[2], b[2]), min(a[3], b[3])
            if x0 <= x1 and y0 <= y1:
                errors.append(dict(code=code, objects=[one, two], touch=x0 == x1 or y0 == y1,
                                   box=list(map(str, (x0, y0, x1, y1)))))

    compare(combinations(items, 2), "COLLISION")
    compare(product(items, zones), "KEEPOUT")
    return dict(kind=kind, unit=unit, item_count=len(items), keepout_count=len(zones),
                geometry_ok=not errors, errors=errors)
