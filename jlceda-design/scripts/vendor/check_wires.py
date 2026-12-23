"""预检单页原理图的接线方案，仅读取文件。"""
import argparse
from collections import defaultdict
from decimal import Decimal
from itertools import combinations
import json
from pathlib import Path
import sys


def require(condition, why):
    if not condition:
        raise ValueError(why)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"字段重复： {key}")
        result[key] = value
    return result


def point(xy, name):
    require(isinstance(xy, list) and len(xy) == 2
            and all(isinstance(n, Decimal) and n.is_finite() for n in xy),
            f"{name}: 需要两个有限数值坐标")
    return tuple(xy)


def analyze(plan):
    require(isinstance(plan, dict), "请输入单页原理图对象")
    endpoints = defaultdict(list)
    terminals = defaultdict(list)
    segments, errors, crossings = [], [], []
    links = defaultdict(lambda: defaultdict(set))
    seen = set()

    def items(group):
        values = plan.get(group)
        require(isinstance(values, list) and values, f"缺少 {group} 或该项为空")
        for item in values:
            require(isinstance(item, dict), f"{group} 中的条目格式有误")
            name, net = item.get("id"), item.get("net")
            require(isinstance(name, str) and name.strip() and name not in seen,
                    f"对象编号缺失或重复： {name}")
            seen.add(name)
            require(isinstance(net, str) and net.strip() and net == net.strip(),
                    f"{name}: 请提供明确的网络名，首尾不能有空格")
            yield name, net, item

    def issue(code, xy, ids):
        errors.append(dict(code=code, at=[str(n) for n in xy], objects=ids))

    for name, net, item in items("terminals"):
        terminals[point(item.get("at"), name)].append((name, net))

    for name, net, item in items("wires"):
        path = item.get("points")
        require(isinstance(path, list) and len(path) >= 2, f"{name}: 导线至少需要两个路径点")
        points = [point(xy, name) for xy in path]
        for index, (a, b) in enumerate(zip(points, points[1:]), 1):
            line = f"{name}#{index}"
            if a == b or (a[0] != b[0] and a[1] != b[1]):
                issue("ZERO_LENGTH" if a == b else "DIAGONAL", a, [line])
                continue
            endpoints[a].append((line, net))
            endpoints[b].append((line, net))
            segments.append((line, net, min(a, b), max(a, b)))
            links[net][a].add(b)
            links[net][b].add(a)

    for xy in sorted(terminals.keys() | endpoints.keys()):
        wires = endpoints.get(xy, [])
        pins = terminals.get(xy, [])
        connected = pins + wires
        ids = [name for name, _ in connected]
        if len({net for _, net in connected}) > 1:
            issue("NET_CONFLICT", xy, ids)
        if pins and not wires:
            issue("MISSING_ENDPOINT", xy, ids)
        if not pins and len(wires) == 1:
            issue("DANGLING_END", xy, ids)
        for line, _, a, b in segments:
            if xy not in (a, b) and all(low <= n <= high for low, n, high in zip(a, xy, b)):
                issue("TERMINAL_ON_SPAN" if pins else "UNSPLIT_T", xy, ids + [line])

    for (one, net1, a, b), (two, net2, c, d) in combinations(segments, 2):
        low = (max(a[0], c[0]), max(a[1], c[1]))
        high = (min(b[0], d[0]), min(b[1], d[1]))
        if low[0] > high[0] or low[1] > high[1]:
            continue
        if low != high:
            issue("OVERLAP", low, [one, two])
        elif low not in (a, b, c, d):
            crossings.append(dict(at=[str(n) for n in low], segments=[one, two], nets=[net1, net2]))

    separate = {}
    for net, graph in links.items():
        remaining = set(graph)
        groups = []
        while remaining:
            start = min(remaining)
            todo, names = [start], []
            while todo:
                xy = todo.pop()
                if xy not in remaining:
                    continue
                remaining.remove(xy)
                todo.extend(graph[xy] & remaining)
                names.extend(name for name, n in terminals.get(xy, []) if n == net)
            if not names:
                issue("NO_TERMINAL", start, [net])
            groups.append(sorted(names))
        if len(groups) > 1:
            separate[net] = groups

    return dict(terminal_count=len(plan["terminals"]), orthogonal_segments=len(segments),
                separate_groups_by_net=separate,
                geometry_ok=not errors, errors=errors, crossings_without_junction=crossings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="接线方案 JSON 文件")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                          parse_float=Decimal, parse_int=Decimal, parse_constant=Decimal)
        report = analyze(plan)
        code = 0 if report["geometry_ok"] else 1
    except (OSError, ValueError) as exc:
        report, code = dict(geometry_ok=False, error=str(exc)), 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
