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


def interval(value, positive=False):
    require(isinstance(value, list) and len(value) == 2, "延迟范围需要 [下限,上限]")
    lo, hi = (dc_path.number(v, positive) for v in value)
    require(0 <= lo <= hi, "延迟范围必须非负且有序")
    return lo, hi


def status(relation):
    return "over_limit" if relation > 0 else "at_limit" if relation == 0 else "within_limit"


def skew(timing, a, b):
    """Bound P minus N with one common layer delay and independent fixed delays."""
    fields = {"source", "shared_ps_per_mm", "p_fixed_ps", "n_fixed_ps", "max_skew_ps"}
    require(isinstance(timing, dict) and set(timing) == fields
            and isinstance(timing["source"], str) and timing["source"].strip(),
            "timing 需要依据、两路共用的单位长度延迟、两路附加延迟与偏斜上限")
    rates = interval(timing["shared_ps_per_mm"], True)
    p = interval(timing["p_fixed_ps"])
    n = interval(timing["n_fixed_ps"])
    limit = dc_path.number(timing["max_skew_ps"])
    require(limit >= 0, "偏斜上限须为非负数")

    # Preserve the signed length difference until the two worst-case corners are known.
    low_rate, high_rate = rates if sign(a, b) >= 0 else rates[::-1]

    def corner(rate, fixed):
        factor = Decimal("0.0254") * rate
        return a*factor + fixed, b*factor

    low = corner(low_rate, p[0]-n[1])
    high = corner(high_rate, p[1]-n[0])
    # max(-low, high) is the largest absolute skew. Compare before rounding.
    cmp = sign(low[0]+high[0], low[1]+high[1])
    x, y = high if cmp >= 0 else (-low[0], -low[1])
    relation = sign(x-limit, y)
    root = Decimal(2).sqrt()
    worst = x + y*root
    return dict(source=timing["source"], shared_ps_per_mm=list(map(str, rates)),
                p_fixed_ps=list(map(str, p)), n_fixed_ps=list(map(str, n)),
                p_minus_n_ps=[float(u+v*root) for u, v in (low, high)],
                worst_later="p" if cmp > 0 else "n" if cmp < 0 else "tie" if sign(x, y) else "equal",
                worst_skew_ps=float(worst), max_skew_ps=str(limit), margin_ps=float(limit-worst),
                status=status(relation))


def inspect(rows, spec, distance):
    require(isinstance(spec, dict) and set(spec) - {"timing"} == {"document", "layer", "source", "max_delta_mil", "p", "n"}
            and all(isinstance(spec[k], str) and spec[k].strip() for k in ("document", "source")),
            "需要 document、layer、source、max_delta_mil、p 和 n")
    doc = spec["document"]
    require((doc, None) in rows and rows[doc, None][2]["docType"] == "PCB", "找不到声明的 PCB 文档")
    limit = dc_path.number(spec["max_delta_mil"])
    require(limit >= 0, "线长差上限须为非负数")
    axes = set()
    with localcontext() as ctx:
        ctx.prec = 160
        pc, pa, pd, p = measure(rows, spec, "p", axes, distance)
        nc, na, nd, n = measure(rows, spec, "n", axes, distance)
        require(p["net"] != n["net"], "P、N 需要两个不同网络")
        for _, x in pc:
            for _, y in nc:
                r = Fraction(x.old+y.old)/2
                require(distance(*(tuple(map(Fraction, point)) for point in (x.a, x.b, y.a, y.b))) > r*r,
                        f"第 {x.index} 与 {y.index} 行两路铜接触，先核对接线")
        a, b = pa-na, pd-nd
        timing = skew(spec["timing"], a, b) if "timing" in spec else None
        order = sign(a, b)
        a, b = a*order, b*order
        relation = sign(a-limit, b)
        delta = a+b*Decimal(2).sqrt()
        scope = "Outer-layer LINE centerlines only, no delay, impedance or DRC"
        extra = {}
        overall = status(relation)
        if timing:
            scope = "Outer-layer LINEs and declared delay bounds only, no SI simulation or DRC"
            extra = dict(length_status=overall, timing=timing)
            outcomes = (overall, timing["status"])
            overall = next(s for s in ("over_limit", "at_limit", "within_limit") if s in outcomes)
        return dict(scope=scope,
                    document=doc, layer=spec["layer"], source=spec["source"], p=p, n=n,
                    longer="p" if order > 0 else "n" if order < 0 else "equal",
                    delta_mil=float(delta), max_delta_mil=str(limit), margin_mil=float(limit-delta),
                    status=overall, **extra)
