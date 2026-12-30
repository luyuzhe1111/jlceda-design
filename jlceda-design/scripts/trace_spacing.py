"""Conservative same-layer LINE screening with round ends and exact comparisons."""
from collections import Counter
from math import sqrt

from trace_bends import outer_lines
from vendor.check_exports import require


def gap_class(dist, radii, minimum):
    """Classify on exact squared distances, including threshold equality."""
    bound = (radii+minimum)**2
    if dist > bound:
        return None
    return ("overlap" if dist < radii**2 else "touching" if dist == radii**2
            else "below_minimum" if dist < bound else "at_minimum")


def signed_gap(dist, radii):
    # Avoid cancellation for nearly touching copper.
    return round(float(dist-radii**2)/(sqrt(dist)+float(radii)), 6)


def inspect(rows, number, distance2, minimum, limit=500000):
    require(minimum > 0, "净距下限必须为正数")
    boards, groups, skipped, unnamed = outer_lines(rows, number, True)
    counts = dict(overlap=0, touching=0, below_minimum=0, at_minimum=0)
    samples = {key: [] for key in counts}
    pairs = candidates = unresolved = 0
    for (doc, layer), lines in groups.items():
        nets = Counter(line[3] for line in lines if line[3])
        pairs += len(lines)*(len(lines)-1)//2 - sum(n*(n-1)//2 for n in nets.values())
        # Sort by the left COPPER edge. Sorting by centerline misses wide neighbors.
        boxes = []
        for a, b, width, net, source in lines:
            r = width/2
            boxes.append((min(a[0], b[0])-r, max(a[0], b[0])+r,
                          min(a[1], b[1])-r, max(a[1], b[1])+r,
                          a, b, r, dict(source, net=net or None, width_mil=str(width))))
        boxes.sort(key=lambda box: box[0])
        for i, (_, right, low, high, a, b, r, first) in enumerate(boxes):
            for j in range(i+1, len(boxes)):
                left, _, bottom, top, c, d, s, second = boxes[j]
                if left > right + minimum:
                    break
                candidates += 1
                require(candidates <= limit, "候选线段对过多，请按板或保留邻线的区域复查")
                if bottom > high + minimum or low > top + minimum:
                    continue
                if first["net"] and first["net"] == second["net"]:
                    continue
                dist = distance2(a, b, c, d)
                radii = r+s
                kind = gap_class(dist, radii, minimum)
                if kind is None:
                    continue
                counts[kind] += 1
                unknown = not first["net"] or not second["net"]
                unresolved += int(unknown)
                if len(samples[kind]) < 10:
                    samples[kind].append(dict(document=doc, layer=layer, unknown_net=unknown,
                                              signed_gap_mil=signed_gap(dist, radii),
                                              segments=sorted((first, second), key=lambda x: x["fileLine"])))

    below = sum(counts.values()) - counts["at_minimum"]
    status = ("review" if below else "unknown_net" if unnamed else
              "no_comparison" if not pairs else "within_limit")
    return dict(scope="outer-layer LINE only, round ends, uniform threshold, not DRC",
                boards=boards, lines=sum(map(len, groups.values())), other_layer_lines=skipped,
                unnamed_lines=unnamed, pairs=pairs, minimum_mil=str(minimum),
                below=below, unknown_at_or_below=unresolved, counts=counts, samples=samples,
                status=status)
