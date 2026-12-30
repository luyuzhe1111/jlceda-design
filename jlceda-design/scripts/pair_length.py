"""Compare two single-layer trace chains without rounding the length decision."""
from decimal import Decimal, localcontext
from fractions import Fraction

import dc_path
from vendor.check_exports import require


def sign(a, b):
    """Sign of a + b*sqrt(2), with exact rational comparisons."""
    a, b = Fraction(a), Fraction(b)
    if a * b < 0:
        diff = a*a - 2*b*b
        if diff == 0:
            return 0
        return (1 if a > 0 else -1) if diff > 0 else (1 if b > 0 else -1)
    return 1 if a+b > 0 else -1 if a+b < 0 else 0


def measure(rows, spec, name, axes, distance):
    leg = spec[name]
    require(isinstance(leg, dict) and set(leg) == {"net", "start", "end"}
            and isinstance(leg["net"], str) and leg["net"] == leg["net"].strip(),
            "每路仅填 net、start、end，网名不得有首尾空白")
    chain = dc_path.line_chain(rows, spec["document"], dict(leg, layer=spec["layer"]), axes, distance)
    axial = diagonal = Decimal(0)
    sample = []
    for item, line in chain:
        dx, dy = [abs(x-y) for x, y in zip(line.a, line.b)]
        if dx and dy:
            require(dx == dy, f"第 {line.index} 行非 45 度斜线，无法按指定模型核对")
            diagonal += dx
        else:
            axial += dx + dy
        if len(sample) < 10:
            sample.append(dict(id=item, fileLine=line.index, locked=line.locked))
    return chain, axial, diagonal, dict(net=leg["net"], segments=len(chain), segment_sample=sample,
                                       axial_mil=str(axial), diagonal_projection_mil=str(diagonal),
                                       length_mil=float(axial + diagonal*Decimal(2).sqrt()))


def inspect(rows, spec, distance):
    require(isinstance(spec, dict) and set(spec) == {"document", "layer", "source", "max_delta_mil", "p", "n"}
            and all(isinstance(spec[k], str) and spec[k].strip() for k in ("document", "source")),
            "需要 document、layer、source、max_delta_mil、p 和 n")
    doc = spec["document"]
    require((doc, None) in rows and rows[doc, None][2]["docType"] == "PCB", "找不到声明的 PCB 文档")
    limit = dc_path.number(spec["max_delta_mil"])
    require(limit >= 0, "线长差上限须为非负数")
    axes = set()
    with localcontext() as ctx:
        ctx.prec = 80
        pc, pa, pd, p = measure(rows, spec, "p", axes, distance)
        nc, na, nd, n = measure(rows, spec, "n", axes, distance)
        require(p["net"] != n["net"], "P、N 需要两个不同网络")
        for _, x in pc:
            for _, y in nc:
                r = Fraction(x.old+y.old)/2
                require(distance(*(tuple(map(Fraction, point)) for point in (x.a, x.b, y.a, y.b))) > r*r,
                        f"第 {x.index} 与 {y.index} 行两路铜接触，先核对接线")
        a, b = pa-na, pd-nd
        order = sign(a, b)
        a, b = a*order, b*order
        relation = sign(a-limit, b)
        delta = a+b*Decimal(2).sqrt()
        return dict(scope="Outer-layer LINE centerlines only, no delay, impedance or DRC",
                    document=doc, layer=spec["layer"], source=spec["source"], p=p, n=n,
                    longer="p" if order > 0 else "n" if order < 0 else "equal",
                    delta_mil=float(delta), max_delta_mil=str(limit), margin_mil=float(limit-delta),
                    status="over_limit" if relation > 0 else "at_limit" if relation == 0 else "within_limit")
