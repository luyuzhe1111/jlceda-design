"""Exact same-page LINE contacts for WIRE groups. Does not infer electrical connectivity."""
from collections import defaultdict
from fractions import Fraction

from vendor.check_exports import require
from wire_groups import endpoints


def difference(a, b):
    return a[0]-b[0], a[1]-b[1]


def cross(a, b):
    return a[0]*b[1] - a[1]*b[0]


def contact(a, b, c, d):
    """Classify two nonzero closed segments with rational coordinates."""
    u, v, w = difference(b, a), difference(d, c), difference(c, a)
    det = cross(u, v)
    if not det:
        if cross(w, u):
            return None
        # Either horizontal, vertical or diagonal, lexicographic order is monotone.
        lo, hi = max(min(a, b), min(c, d)), min(max(a, b), max(c, d))
        if lo > hi:
            return None
        if lo < hi:
            return dict(code="OVERLAP", span=[list(map(str, p)) for p in (lo, hi)])
        return dict(code="SHARED_END", at=list(map(str, lo)))
    t, s = Fraction(cross(w, v), det), Fraction(cross(w, u), det)
    if not (0 <= t <= 1 and 0 <= s <= 1):
        return None
    tip_count = int(t in (0, 1)) + int(s in (0, 1))
    point = [str(x + t*step) for x, step in zip(a, u)]
    return dict(code=("CROSSING", "UNSPLIT_T", "SHARED_END")[tip_count], at=point)


def inspect(rows):
    """Called after wire_groups.inspect has validated all same-page memberships."""
    pages = {doc for (doc, key), (_, _, body) in rows.items()
             if key is None and body["docType"] == "SCH_PAGE"}
    labels = defaultdict(list)
    segments = defaultdict(list)
    skipped_bus = skipped_zero = 0
    for (doc, item), (n, head, body) in rows.items():
        if doc not in pages:
            continue
        if head["type"] == "ATTR" and body["key"] == "NET":
            labels[doc, body["parentId"]].append(body.get("value"))
        if head["type"] != "LINE":
            continue
        group = body["lineGroup"]
        if rows[doc, group][1]["type"] != "WIRE":
            skipped_bus += 1
            continue
        points = endpoints(body)
        require(all(abs(x.as_tuple().exponent) <= 100 and -10**15 < x < 10**15
                    for p in points for x in p), "接触检查坐标超出范围")
        a, b = sorted(tuple(map(Fraction, p)) for p in points)
        if a == b:
            skipped_zero += 1
            continue
        segments[doc].append((a, b, n+1, group, item))

    review, crossings = [], []
    checked = issues = notes = 0

    def source(doc, line):
        _, _, n, group, item = line
        values = labels[doc, group]
        net = values[0] if len(values) == 1 and isinstance(values[0], str) and values[0].strip() else None
        return dict(fileLine=n, id=item, group=group, net=net)

    for doc, lines in segments.items():
        lines.sort()
        for i, line in enumerate(lines):
            a, b = line[:2]
            for j in range(i+1, len(lines)):
                other = lines[j]
                c, d = other[:2]
                if c[0] > b[0]:
                    break
                checked += 1
                require(checked <= 500000, "横向投影相交线段对超过 50 万，请分图页复核")
                if max(c[1], d[1]) < min(a[1], b[1]) or min(c[1], d[1]) > max(a[1], b[1]):
                    continue
                hit = contact(a, b, c, d)
                if not hit or (hit["code"] == "SHARED_END" and line[3] == other[3]):
                    continue
                if hit["code"] == "CROSSING":
                    notes += 1
                    sample = crossings
                else:
                    issues += 1
                    sample = review
                if len(sample) < 10:
                    pair = sorted((line, other), key=lambda e: e[2])
                    sample.append(dict(document=doc, **hit, lines=[source(doc, e) for e in pair]))

    count = sum(map(len, segments.values()))
    return dict(scope="same-page WIRE geometry only; NET attributes are hints",
                unit="0.01 inch", yAxisDirection="up", segments=count, skipped_bus=skipped_bus,
                skipped_zero=skipped_zero, review_count=issues, review=review,
                crossing_count=notes, crossings=crossings,
                status="review" if issues else "no_wires" if not count else "clear")
