"""Plan a point-to-point wire or three-pin T on an integer grid. No editor or project writes."""
import argparse
from decimal import Decimal
from functools import lru_cache
import heapq
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from vendor import check_wires
from vendor.check_wires import require


def fields(obj, keys):
    require(isinstance(obj, dict) and set(obj) == set(keys.split()), "字段应为 " + keys)


def coordinate(value):
    # The editor receives JavaScript Numbers. Do not round an endpoint during transfer.
    return type(value) is int and abs(value) <= 2**53-1


def box(values):
    require(isinstance(values, list) and len(values) == 4 and all(coordinate(n) for n in values),
            "窗口和障碍必须是四个整数 [xmin,ymin,xmax,ymax]")
    a, b, c, d = values
    require(a <= c and b <= d, "矩形坐标顺序错误")
    return a, b, c, d


def parse(job, *, tee=False):
    keys = "bounds grid margin y_axis pins avoid"
    if tee and isinstance(job, dict) and "alternatives" in job:
        keys += " alternatives"
        count = job["alternatives"]
        require(type(count) is int and 0 <= count <= 8, "alternatives 需要 0 至 8 的整数")
    fields(job, keys)
    x0, y0, x1, y1 = box(job["bounds"])
    step, margin = job["grid"], job["margin"]
    require(type(step) is int and step > 0 and type(margin) is int and margin >= 0,
            "grid 须为正整数，margin 须为非负整数")
    require(job["y_axis"] in ("up", "down"), "需明确坐标 Y 轴方向")
    count = 3 if tee else 2
    require(isinstance(job["pins"], list) and len(job["pins"]) == count, f"该模式需要 {count} 个引脚")
    require(isinstance(job["avoid"], list), "avoid 应为数组")
    nodes = ((x1-x0)//step+1)*((y1-y0)//step+1)
    require(nodes <= 50000 and nodes*len(job["avoid"]) <= 4000000, "请缩小局部窗口或拆分任务")
    up = 1 if job["y_axis"] == "up" else -1
    sides = {"right": (1, 0), "left": (-1, 0), "top": (0, up), "bottom": (0, -up)}
    seen = set()

    def identifier(item):
        name = item["id"]
        require(isinstance(name, str) and name.strip() and name not in seen, "对象编号为空或重复")
        seen.add(name)
        return name

    terminals, directions, blocks = [], [], []
    for pin in job["pins"]:
        fields(pin, "id net x y side lead" if isinstance(pin, dict) and "lead" in pin else "id net x y side")
        lead = pin.get("lead", step)
        require(type(lead) is int and lead > 0 and lead % step == 0,
                "lead 须为栅格步长的正整数倍，单位与坐标一致")
        x, y, side, net = pin["x"], pin["y"], pin["side"], pin["net"]
        require(isinstance(side, str) and side in sides, "先核实实际引脚出线边")
        require(isinstance(net, str) and net and net == net.strip(), "网名不明确")
        require(coordinate(x) and coordinate(y) and x0 <= x <= x1 and y0 <= y <= y1,
                "引脚须为窗口内的整数坐标")
        require((x-x0) % step == (y-y0) % step == 0, "引脚未对齐栅格，不能自动移动端点")
        terminals.append(dict(id=identifier(pin), net=net, at=[x, y]))
        directions.append(sides[side])
    require(len({p["net"] for p in terminals}) == 1, "拒绝连接不同网名的引脚")
    require(len({tuple(p["at"]) for p in terminals}) == count, "端点重合")
    for obstacle in job["avoid"]:
        fields(obstacle, "id box")
        identifier(obstacle)
        a, b, c, d = box(obstacle["box"])
        blocks.append((a-margin, b-margin, c+margin, d+margin))
    return terminals, directions, blocks


def lead_rules(job, directions):
    """Reserve the grid points strictly inside each straight pin exit."""
    x0, y0, x1, y1 = job["bounds"]
    step = job["grid"]
    rules = []
    for pin, (dx, dy) in zip(job["pins"], directions):
        length = pin.get("lead", step)
        x, y = pin["x"], pin["y"]
        if not (x0 <= x+length*dx <= x1 and y0 <= y+length*dy <= y1):
            return None
        rules.append({(x+dx*i, y+dy*i) for i in range(step, length, step)})
    return rules


def lead_report(job, paths):
    if not any("lead" in pin for pin in job["pins"]):
        return {}
    entries = []
    ends = [paths[0][:2], paths[1 if len(paths) == 3 else 0][-2:][::-1]]
    if len(paths) == 3:
        ends.append(paths[2][:2])
    for pin, (start, turn) in zip(job["pins"], ends):
        actual = abs(turn[0]-start[0]) + abs(turn[1]-start[1])
        minimum = pin.get("lead", job["grid"])
        require(actual >= minimum, "引脚直出长度不足")
        entries.append(dict(id=pin["id"], minimum=minimum, actual=actual))
    return dict(leads=entries)


def search(bounds, step, blocks, start, goal, outward, finish, *, edge_clear=None, trunk=None,
           leave=frozenset(), enter=frozenset()):
    """Use A* for a fixed goal and Dijkstra for first contact with a fixed trunk."""
    x0, y0, x1, y1 = bounds
    arrival = (-finish[0], -finish[1]) if trunk is None else None
    if goal in leave or start in enter:
        return None

    @lru_cache(maxsize=200000)
    def free(low, high):
        if any(low[0] <= c and high[0] >= a and low[1] <= d and high[1] >= b
               for a, b, c, d in blocks):
            return False
        return edge_clear is None or edge_clear(low, high)

    initial = start, (0, 0)
    best = {initial: (0, 0)}
    previous = {}
    queue = [(0, 0, 0, initial)]
    while queue:
        _, bends, length, state = heapq.heappop(queue)
        if best[state] != (length, bends):
            continue
        point, last = state
        reached = point == goal if trunk is None else point in trunk
        if reached:
            path = [point]
            while state != initial:
                point, direction = state
                state = previous[state]
                if direction != state[1]:
                    path.append(state[0])
            path.reverse()
            return path, length, bends
        for direction in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            dx, dy = direction
            if state == initial and direction != outward:
                continue
            nxt = point[0]+dx*step, point[1]+dy*step
            if not (x0 <= nxt[0] <= x1 and y0 <= nxt[1] <= y1) or nxt == start:
                continue
            # A side approach cannot enter a reserved run. Turns at the far boundary are OK.
            if (point in leave or nxt in leave) and direction != outward:
                continue
            if (point in enter or nxt in enter) and direction != arrival:
                continue
            if trunk is None:
                if nxt == goal and direction != arrival:
                    continue
            elif nxt in trunk:
                # Stop on first contact. Disallow pins, corners and parallel approaches.
                target = trunk[nxt]
                if target is None or nxt in leave or direction[target[1]] != 0:
                    continue
            # Test the whole closed edge, including sub-grid obstacles and touches.
            if not free(min(point, nxt), max(point, nxt)):
                continue
            key = nxt, direction
            cost = length+step, bends + int(state != initial and direction != last)
            if key in best and best[key] <= cost:
                continue
            best[key], previous[key] = cost, state
            h = 0 if trunk is not None else abs(nxt[0]-goal[0]) + abs(nxt[1]-goal[1])
            heapq.heappush(queue, (cost[0]+h, cost[1], cost[0], key))
    return None


def plan(job, *, edge_clear=None):
    pins, directions, blocks = parse(job)
    rules = lead_rules(job, directions)
    if rules is None:
        return None
    result = search(job["bounds"], job["grid"], blocks,
                    tuple(pins[0]["at"]), tuple(pins[1]["at"]), *directions, edge_clear=edge_clear,
                    leave=rules[0], enter=rules[1])
    if result is None:
        return None
    points, length, bends = result
    name = "planned-wire"
    while name in (pins[0]["id"], pins[1]["id"]):
        name += "-1"
    wire = dict(id=name, net=pins[0]["net"], points=[list(p) for p in points])
    draft = dict(terminals=pins, wires=[wire], source_line=[v for p in points for v in p],
                 length=length, bends=bends, y_axis=job["y_axis"], grid=job["grid"],
                 margin=job["margin"], obstacles=len(blocks), **lead_report(job, [wire["points"]]))
    return checked(draft)


def checked(draft):
    parsed = json.loads(json.dumps(draft), parse_int=Decimal)
    check = check_wires.analyze(parsed)
    require(check["geometry_ok"] and not check["crossings_without_junction"]
            and not check["separate_groups_by_net"], "候选未通过独立几何预检")
    return draft


class SegmentLimit(ValueError):
    """An otherwise connected candidate exceeded the output format's segment budget."""


def plan_tee(job, *, edge_clear=None, segment_limit=512):
    """Route pins 1 and 2 first, then split a straight span for pin 3."""
    pins, directions, blocks = parse(job, tee=True)
    a, b, c = (tuple(pin["at"]) for pin in pins)
    bounds, step = job["bounds"], job["grid"]
    rules = lead_rules(job, directions)
    if rules is None:
        return None
    # The trunk may meet the branch exactly at its minimum, never earlier.
    distance = job["pins"][2].get("lead", step) - step
    tip = tuple(x + d*distance for x, d in zip(c, directions[2]))
    reserve = (*min(c, tip), *max(c, tip))
    main = search(bounds, step, blocks + [reserve], a, b, *directions[:2], edge_clear=edge_clear,
                  leave=rules[0], enter=rules[1])
    if main is None:
        return None

    limit = job.get("alternatives", 0)
    oversized = False

    def attach(candidate):
        nonlocal oversized
        try:
            return connect_branch(job, candidate, pins, directions, blocks, rules, edge_clear,
                                  min(512, segment_limit))
        except SegmentLimit:
            oversized = True
            return None

    first = attach(main)
    if not limit:
        require(not oversized, "T 接线段过多，请缩小规划范围")
        return first

    # Try one omitted grid edge per span, longest first. The branch can still use it.
    points = main[0]
    spans = []
    for p, q in zip(points, points[1:]):
        low, high = sorted((p, q))
        axis = int(low[0] == high[0])
        length = high[axis] - low[axis]
        u = list(low)
        u[axis] += (length // step // 2) * step
        v = u.copy()
        v[axis] += step
        if a not in (tuple(u), tuple(v)) and b not in (tuple(u), tuple(v)):
            spans.append((-length, tuple(u), tuple(v)))
    candidates = [first] if first else []
    seen = {tuple(points)}
    tries = sorted(spans)[:limit]
    for _, u, v in tries:
        def allowed(low, high):
            return (low, high) != (u, v) and (edge_clear is None or edge_clear(low, high))

        other = search(bounds, step, blocks + [reserve], a, b, *directions[:2], edge_clear=allowed,
                       leave=rules[0], enter=rules[1])
        if other is None or tuple(other[0]) in seen:
            continue
        seen.add(tuple(other[0]))
        result = attach(other)
        if result:
            candidates.append(result)
    if not candidates:
        require(not oversized, "T 接线段过多，请缩小规划范围")
        return None
    best = min(candidates, key=lambda d: (d["length"], d["bends"], d["branch_length"]))
    best["comparison"] = dict(retries=len(tries), trunks=len(seen), feasible=len(candidates),
                              initial_length=first["length"] if first else None,
                              selected="initial" if best is first else "alternative")
    return best


def connect_branch(job, main, pins, directions, blocks, rules, edge_clear, segment_limit):
    """Attach the third pin only to eligible straight spans of this specific trunk."""
    c = tuple(pins[2]["at"])
    bounds, step = job["bounds"], job["grid"]
    points, length, bends = main
    # A grid edge can meet another grid edge only at a grid node. Index all
    # occupied nodes so the branch cannot run through a bend or across the trunk.
    trunk = dict.fromkeys(points)
    for i, (p, q) in enumerate(zip(points, points[1:])):
        axis = 0 if p[0] != q[0] else 1
        stride = step if q[axis] > p[axis] else -step
        for n in range(p[axis]+stride, q[axis], stride):
            xy = (n, p[1]) if axis == 0 else (p[0], n)
            trunk[xy] = None if xy in rules[0] or xy in rules[1] else (i, axis)
    if len(trunk) == len(points):
        return None
    branch = search(bounds, step, blocks, c, None, directions[2], None, trunk=trunk, edge_clear=edge_clear,
                    leave=rules[2])
    if branch is None:
        return None
    tail, extra, turns = branch
    if bends + turns + 3 > segment_limit:
        raise SegmentLimit
    junction = tail[-1]
    i, _ = trunk[junction]
    paths = (points[:i+1]+[junction], [junction]+points[i+1:], tail)
    used = {p["id"] for p in job["pins"] + job["avoid"]}
    wires = []
    for name, path in zip(("trunk-1", "trunk-2", "branch"), paths):
        while name in used:
            name += "-1"
        used.add(name)
        wires.append(dict(id=name, net=pins[0]["net"], points=[list(p) for p in path]))
    return checked(dict(terminals=pins, wires=wires, junction=list(junction),
                        source_lines=[[v for point in path for v in point] for path in paths],
                        length=length+extra, trunk_length=length, branch_length=extra,
                        bends=bends+turns, y_axis=job["y_axis"], grid=step,
                        margin=job["margin"], obstacles=len(blocks), **lead_report(job, paths)))


def plan_with_text(job, spec, *, tee=False):
    """Apply the independent text layer while planning, then verify the final polylines."""
    import wire_text
    require(isinstance(job, dict), "接线输入应为对象")
    validated = {key: value for key, value in job.items() if key != "unit"}
    parse(validated, tee=tee)
    clear = wire_text.edge_filter(job, spec)
    planner = plan_tee if tee else plan
    draft = planner(validated, edge_clear=clear)
    if draft is None:
        return None
    draft["unit"] = spec["unit"]
    report = wire_text.inspect(json.loads(json.dumps(draft), parse_int=Decimal), spec)
    require(report["text_ok"], "折线复核未满足文字留白，未写入方案")
    draft["text_clearance"] = dict(unit=report["text_unit"], boxes=len(spec["boxes"]),
                                   stroke=report["stroke"], minimum=report["minimum_text_gap"],
                                   pairs=report["text_pairs"], at_minimum=report["text_at_minimum"],
                                   closest=report["closest_text"][0])
    return draft


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tee", action="store_true", help="三脚同网 T 接，前两脚定主线，第三脚接入直段")
    p.add_argument("--text-boxes", type=Path, help="按同页文字外框和笔画留白避让，支持两脚与 T 接")
    p.add_argument("job", type=Path, help="同一图页的引脚与避障窗口 JSON")
    p.add_argument("output", type=Path, help="新的接线方案 JSON")
    args = p.parse_args()
    try:
        require(args.output.suffix.lower() == ".json", "输出须为新的 JSON 文件")
        data = args.job.read_bytes()
        job = json.loads(data.decode("utf-8-sig"), object_pairs_hook=check_wires.unique)
        if args.text_boxes is not None:
            text_data = args.text_boxes.read_bytes()
            spec = json.loads(text_data.decode("utf-8-sig"), object_pairs_hook=check_wires.unique,
                              parse_int=Decimal, parse_float=Decimal, parse_constant=Decimal)
            draft = plan_with_text(job, spec, tee=args.tee)
            require(args.text_boxes.read_bytes() == text_data, "规划期间文字框已变化")
        else:
            draft = plan_tee(job) if args.tee else plan(job)
        require(args.job.read_bytes() == data, "规划期间输入已变化")
        if draft is None:
            why = ("当前主线选择或窗口下未找到 T 接方案" if args.tee
                   else "当前窗口、出线方向和避障条件下无路可走")
            if args.text_boxes is not None:
                why += "（已计入文字框和笔画留白）"
            print(json.dumps(dict(status="no_path", reason=why),
                             ensure_ascii=False))
            return 1
        encoded = (json.dumps(draft, ensure_ascii=False, indent=2)+"\n").encode("utf-8")
        with args.output.open("xb") as out:
            out.write(encoded)
        summary = dict(status="planned", length=draft["length"], bends=draft["bends"],
                       segments=sum(len(w["points"])-1 for w in draft["wires"]), obstacles=draft["obstacles"])
        if "text_clearance" in draft:
            summary["text_clearance"] = draft["text_clearance"]
        if "comparison" in draft:
            summary["comparison"] = draft["comparison"]
        if "leads" in draft:
            summary["leads"] = draft["leads"]
        if args.tee:
            summary.update(junction=draft["junction"], trunk_length=draft["trunk_length"],
                           branch_length=draft["branch_length"])
        print(json.dumps(summary))
        return 0
    except (ValueError, OSError, TypeError, ArithmeticError) as exc:
        print(json.dumps(dict(status="error", error=str(exc)), ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
