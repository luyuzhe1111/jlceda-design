"""Generate offline, standalone SVG comparisons from a native snapshot and edit order."""
import argparse
import json
from decimal import Decimal
from fractions import Fraction
from math import isfinite, sqrt
from pathlib import Path
import sys
from xml.sax.saxutils import escape

sys.dont_write_bytecode = True
import native
import wire_groups
from vendor.check_exports import require


BG, PANEL, GRID = "#071926", "#0f2a3b", "#244254"
TEXT, SOFT = "#f3f9fb", "#b5cbda"
BLUE, GOLD, GREEN, RED = "#64c9ff", "#ffca6b", "#5de3ba", "#ff9184"


def fmt(x):
    require(isfinite(float(x)), "显示数值超出范围")
    return f"{float(x):.7g}"


class Diagram:
    """Only computed geometry, line numbers and fixed labels are published."""

    def __init__(self, title, subtitle, legend, *, height=546):
        self.height = height
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}" width="1200" height="{height}"'
            ' font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" role="img">',
            f'<title>{escape(title)}</title><desc>{escape(subtitle)}</desc>',
            f'<rect width="1200" height="{height}" rx="20" fill="{BG}"/>',
            '<defs><pattern id="grid" width="22" height="22" patternUnits="userSpaceOnUse">'
            f'<circle cx="2" cy="2" r="1.1" fill="{GRID}"/></pattern></defs>']
        self.text(38, 54, title, 31, TEXT, bold=True)
        self.text(38, 92, subtitle, 19, SOFT)
        self.text(1160, 52, "JLCEDA  /  改版预览", 19, GREEN, "end", True)
        self.text(1160, 92, legend, 18, SOFT, "end")

    def text(self, x, y, value, size=20, color=TEXT, anchor="start", bold=False):
        self.parts.append(f'<text x="{x:g}" y="{y:g}" fill="{color}" font-size="{size}" '
                          f'text-anchor="{anchor}" font-weight="{700 if bold else 400}">'
                          f'{escape(value)}</text>')

    def line(self, x1, y1, x2, y2, color, width=2, cap="butt"):
        self.parts.append(f'<line x1="{x1:.5f}" y1="{y1:.5f}" x2="{x2:.5f}" y2="{y2:.5f}" '
                          f'stroke="{color}" stroke-width="{width:.5f}" stroke-linecap="{cap}"/>')

    def circle(self, x, y, r, color):
        self.parts.append(f'<circle cx="{x:.5f}" cy="{y:.5f}" r="{r:.5f}" fill="{color}"/>')

    def panel(self, i, label, status, color, caption):
        self.parts.append(f'<g transform="translate({36+574*i} 119)">'
                          f'<rect width="554" height="344" rx="15" fill="{PANEL}"/>'
                          f'<clipPath id="p{i}"><rect x="18" y="61" width="518" height="214"/></clipPath>')
        self.text(24, 39, label, 20, TEXT, bold=True)
        self.text(530, 39, status, 22, color, "end", True)
        self.text(24, 319, caption, 18, SOFT)
        self.parts.append(f'<g clip-path="url(#p{i})"><rect width="554" height="344" fill="url(#grid)"/>')

    def close_panel(self):
        self.parts.append('</g></g>')

    def finish(self, footer):
        self.text(38, self.height-34, footer, 18, SOFT)
        self.parts.append('</svg>')
        return "\n".join(self.parts) + "\n"


def wire(data, order):
    planned, info = native.repair_plan(data, order)
    doc, item, mate = order["document"], order["id"], order["mate"]
    rows = dict(native.records(data))
    old, new = [tuple(map(Fraction, order[k])) for k in ("from", "to")]
    gap = max(abs(x-y) for x, y in zip(old, new))
    center = [(x+y)/2 for x, y in zip(old, new)]
    unit = "0.01 英寸"
    fig = Diagram("原理图导线端点", f'第 {info["fileLine"]} 行与第 {rows[doc, mate][0]+1} 行  ·  '
                  f'坐标单位 {unit}  ·  Y 向上', "蓝色为待延长线段，黄色为对接线段")

    def project(point):
        u, v = [(Fraction(x)-c)/gap for x, c in zip(point, center)]
        require(max(abs(u), abs(v)) < 10**7, "局部比例过大，无法可靠绘图")
        return 277 + 76*float(u), 168 - 76*float(v)

    for i, source in enumerate((data, planned)):
        lines = dict(native.records(source))
        at = new if i else old
        xy = ", ".join(fmt(v) for v in at)
        label = "起点" if order["endpoint"] == "start" else "终点"
        fig.panel(i, "拟修复" if i else "原图页", "共端点" if i else "端点分离",
                  GREEN if i else RED, f'{label}坐标  ( {xy} )')
        for key, color in ((mate, GOLD), (item, BLUE)):
            p, q = wire_groups.endpoints(lines[doc, key][2])
            fig.line(*project(p), *project(q), color, 6, "round")
        if i:
            fig.line(*project(old), *project(new), GREEN, 7)
            fig.circle(*project(new), 10, GREEN)
        else:
            # Keep the gap itself empty. Place the dimension opposite the peer ray.
            p, q = [project(t) for t in wire_groups.endpoints(lines[doc, mate][2])]
            x, y = project(old)
            u, v = project(new)
            if y == v:
                mark = y + (37 if p[1]+q[1] <= 2*y else -37)
                fig.line(x, mark, u, mark, RED)
                for pos in (x, u):
                    fig.line(pos, mark-7, pos, mark+7, RED)
                fig.text(277, mark+(26 if mark > y else -14), fmt(gap*10)+" mil", 18, RED, "middle")
            else:
                mark = x + (37 if p[0]+q[0] <= 2*x else -37)
                fig.line(mark, y, mark, v, RED)
                for pos in (y, v):
                    fig.line(mark-7, pos, mark+7, pos, RED)
                fig.text(mark+(13 if mark > x else -13), 174, fmt(gap*10)+" mil", 18, RED,
                         "start" if mark > x else "end")
            for point, color in ((old, BLUE), (new, GOLD)):
                fig.circle(*project(point), 8, color)
                fig.circle(*project(point), 4, PANEL)
        fig.close_panel()
    return fig.finish(f"端点间隔 {fmt(gap*10)} mil → 0 mil   ·   仅显示两段线的局部几何。请另核引脚、网标和实际网表。")


def copper(data, order, minimum, via):
    native.plan(data, order)
    report = native.clearance(data, order, minimum, vias=via)
    require(not report.get("unresolved_count"), "存在层对不明的过孔，先核对层对")
    near = report["closest"]
    require(near is not None, "未找到本次可比的异网对象")
    rows = dict(native.records(data))
    doc = order["document"]
    index, _, target = rows[doc, order["id"]]
    other = rows[doc, near["id"]][2]

    def point(line, name):
        return tuple(Fraction(line[name+axis]) for axis in "XY")

    a, b = point(target, "start"), point(target, "end")
    c, d = ((point(other, "center"),)*2 if via else
            (point(other, "start"), point(other, "end")))
    dist2 = native.squared_distance(a, b, c, d)
    distance = sqrt(dist2)
    diameter = float(other["viaDiameter" if via else "width"])
    widths = [float(order[k]) for k in ("from_mil", "to_mil")]
    limit = Decimal(minimum)
    name = "过孔外环" if via else "邻线"
    size = "过孔外径" if via else "邻线宽度"
    layer = "顶层" if order["layer"] == 1 else "底层"
    fig = Diagram(f"PCB 走线与{name}净距", f'{layer}  ·  第 {index+1} 行走线与第 {near["fileLine"]} 行{name}'
                  f'  ·  净距下限 {fmt(limit)} mil', "沿最短距离示意，非整板视图")
    top = max(diameter/2, widths[1]/2-distance)
    bottom = max(distance+widths[1]/2, diameter/2)
    scale = 186 / (top+bottom)
    require(min(diameter, *widths)*scale >= 1, "尺寸比例过大，无法可靠显示铜宽")
    y = 168 + (top-bottom)*scale/2
    radius = diameter*scale/2
    for i, width in enumerate(widths):
        gap = near["after_mil" if i else "before_mil"]
        below = dist2 < (Fraction(limit)+(Fraction(order["to_mil" if i else "from_mil"])+
                         Fraction(other["viaDiameter" if via else "width"]))/2)**2
        require((Decimal(fmt(gap)) < Decimal(fmt(limit))) == below,
                "净距与下限过于接近，图示精度不足，请核对原始值")
        require(gap == 0 or abs(gap)*scale >= 1, "图示净距小于一个像素，请核对原始值")
        color = RED if below else GREEN
        status = "不足" if below else "达标"
        fig.panel(i, ("拟加宽" if i else "原走线") + f"  /  {fmt(width)} mil",
                  f"净距 {fmt(gap)} mil  ·  {status}", color,
                  f'中心距 {fmt(distance)} mil    /    {size} {fmt(diameter)} mil')
        if via:
            fig.circle(231, y, radius, GOLD)
            fig.circle(231, y, float(other["holeDiameter"])*scale/2, PANEL)
        else:
            fig.line(34+radius, y, 427-radius, y, GOLD, radius*2, "round")
        center = y + distance*scale
        fig.line(34+width*scale/2, center, 427-width*scale/2, center, BLUE, width*scale, "round")
        lo, hi = y+radius, center-width*scale/2
        for pos in (lo, hi):
            fig.line(231 if via else 427-radius, pos, 495, pos, SOFT, 1)
            fig.line(464, pos, 490, pos, color, 3)
        fig.line(477, lo, 477, hi, color, 3)
        fig.close_panel()
    return fig.finish("黄色为最近的异网对象，蓝色为目标走线。仅比较指定类别的净距，仍需核对项目规则及整板 DRC。")


def clip_segment(a, b, bounds):
    """Clip a finite LINE to the viewport before projecting or serializing coordinates."""
    first, last = Fraction(0), Fraction(1)
    for i in range(2):
        step = b[i]-a[i]
        lo, hi = bounds[i], bounds[i+2]
        if step == 0:
            if not lo <= a[i] <= hi:
                return None
            continue
        t, u = Fraction(lo-a[i], step), Fraction(hi-a[i], step)
        first, last = max(first, min(t, u)), min(last, max(t, u))
        if first > last:
            return None
    return [tuple(x + t*(y-x) for x, y in zip(a, b)) for t in (first, last)]


def nearest_core_points(a, b, core):
    """Closest segment/core pair. Use exact coordinates until drawing."""
    x, y, dx, dy, _ = core
    lo, hi = (x-dx, y-dy), (x+dx, y+dy)
    hit = clip_segment(a, b, (*lo, *hi))
    if hit:
        return hit[0], hit[0]
    pairs = [(p, tuple(max(l, min(h, v)) for v, l, h in zip(p, lo, hi))) for p in (a, b)]
    u, v = b[0]-a[0], b[1]-a[1]
    norm = u*u + v*v
    if norm:
        for corner in (lo, (lo[0], hi[1]), hi, (hi[0], lo[1])):
            t = Fraction((corner[0]-a[0])*u + (corner[1]-a[1])*v, norm)
            if 0 <= t <= 1:
                pairs.append(((a[0]+t*u, a[1]+t*v), corner))
    return min(pairs, key=lambda pair: sum((s-t)**2 for s, t in zip(*pair)))


def smd_view(data, order, minimum):
    native.plan(data, order)
    rows = dict(native.records(data))
    report = native.clearance(data, order, minimum, smd=True, rows=rows)
    require(not report["unresolved_count"], "存在未解析的同层焊盘，请先核对外形与层别")
    near = report["closest"]
    require(near is not None, "未找到可比较的同层异网独立贴片焊盘")
    doc = order["document"]
    index, _, line = rows[doc, order["id"]]
    pad = rows[doc, near["id"]][2]
    core = native.smd_core(pad)
    x, y, dx, dy, radius = core
    a, b = [tuple(native.geometry_number(line[k+j]) for j in "XY") for k in ("start", "end")]
    require(a != b, "零长线段不适合绘图")
    p, q = nearest_core_points(a, b, core)
    dist2 = sum((s-t)**2 for s, t in zip(p, q))
    require((dist2, 2*radius) == native.smd_geometry(a, b, pad), "最近点与净距计算不一致")
    widths = [Fraction(order[k]) for k in ("from_mil", "to_mil")]
    limit = Fraction(native.decoder.decode(minimum))
    w, h, half = 2*(dx+radius), 2*(dy+radius), widths[1]/2
    left, right = min(p[0]-half, x-w/2), max(p[0]+half, x+w/2)
    low, high = min(p[1]-half, y-h/2), max(p[1]+half, y+h/2)
    scale = min(450/(right-left), 184/(high-low))
    require(min(w, h, *widths)*scale >= 2 and (widths[1]-widths[0])*scale >= 1
            and fmt(widths[0]) != fmt(widths[1]), "尺寸比例过大，无法可靠显示线宽变化或焊盘")
    cx, cy = (left+right)/2, (low+high)/2

    def xy(point):
        return 277+float((point[0]-cx)*scale), 168-float((point[1]-cy)*scale)

    # Extend beyond the panel by more than a stroke radius to avoid false end caps.
    ex, ey = 270/scale+half, 120/scale+half
    ends = clip_segment(a, b, (cx-ex, cy-ey, cx+ex, cy+ey))
    trace, edge = xy(p), xy(q)
    pad_x, pad_y = xy((x-w/2, y+h/2))
    layer = "顶层" if order["layer"] == 1 else "底层"
    shape = {"RECT": "圆角矩形" if radius else "矩形", "OVAL": "长圆形", "ELLIPSE": "圆形"}[near["shape"]]
    label = "线端" if p in (a, b) else "线段中部"
    fig = Diagram("PCB 走线与贴片焊盘净距",
                  f'{layer}  ·  第 {index+1} 行走线与第 {near["fileLine"]} 行焊盘  ·  下限 {fmt(limit)} mil',
                  "蓝色为走线，黄色为焊盘，两图比例相同")
    for i, width in enumerate(widths):
        gap = near["after_mil" if i else "before_mil"]
        contact = dist2 <= (radius+width/2)**2
        below = dist2 < (limit+radius+width/2)**2
        require((Fraction(fmt(gap)) < Fraction(fmt(limit))) == below
                and (contact or (gap > 0 and gap*float(scale) >= 4)),
                "净距或下限过于接近显示精度，请核对原始数值")
        color = RED if below else GREEN
        status = "铜面接触" if contact else "不足" if below else "达标"
        fig.panel(i, ("拟加宽" if i else "原走线")+f"  /  {fmt(width)} mil",
                  f"净距 {fmt(gap)} mil  ·  {status}", color,
                  f"{label}附近    /    {shape}焊盘  {fmt(w)} × {fmt(h)} mil")
        fig.parts.append(f'<rect x="{pad_x:.5f}" y="{pad_y:.5f}" width="{float(w*scale):.5f}" '
                         f'height="{float(h*scale):.5f}" rx="{float(radius*scale):.5f}" fill="{GOLD}"/>')
        fig.parts.append('<g opacity="0.88">')
        fig.line(*xy(ends[0]), *xy(ends[1]), BLUE, float(width*scale), "round")
        fig.parts.append('</g>')
        inside = dist2 <= radius**2
        if not inside:
            ux, uy = ((t-s)/(sqrt(dist2)*float(scale)) for s, t in zip(trace, edge))
            start = tuple(s+u*float(width*scale/2) for s, u in zip(trace, (ux, uy)))
            stop = tuple(t-u*float(radius*scale) for t, u in zip(edge, (ux, uy)))
        if contact:
            mark = trace if inside else stop
            fig.circle(*mark, 7, RED)
            fig.circle(*mark, 3, PANEL)
        else:
            fig.line(*start, *stop, color, 3)
            for pos in (start, stop):
                fig.circle(*pos, min(4, gap*float(scale)/4), color)
        fig.close_panel()
    svg = fig.finish("仅显示一对同层异网铜对象。标线指示最短净距，红圈表示接触。未展开器件封装，仍需核对整板 DRC。")
    return svg, dict(fileLine=index+1, pad_line=near["fileLine"], shape=near["shape"],
                     before_mil=near["before_mil"], after_mil=near["after_mil"],
                     below=near["below"], contact=near["contact"], off_layer=report["off_layer"],
                     components_not_expanded=report["components_not_expanded"])


def route_boxes(fig, job, project, scale):
    bounds = job["bounds"]
    x0, y0, x1, y1 = bounds

    def rectangle(box, padding, style):
        a, b, c, d = box
        left, bottom = max(a-padding, x0), max(b-padding, y0)
        right, top = min(c+padding, x1), min(d+padding, y1)
        if left > right or bottom > top:
            return
        x, y = project((left, top))
        width = max(1.0, float((right-left)*scale))
        height = max(1.0, float((top-bottom)*scale))
        fig.parts.append(f'<rect x="{x:.4f}" y="{y:.4f}" width="{width:.4f}" height="{height:.4f}" {style}/>')

    rectangle(bounds, 0, 'fill="none" stroke="#456578"')
    if job["margin"]:
        for block in job["avoid"]:
            rectangle(block["box"], job["margin"], 'fill="#324b60" fill-opacity="0.78"')
    for block in job["avoid"]:
        rectangle(block["box"], 0, 'fill="#1c3548" stroke="#aec4d5" stroke-dasharray="4 3"')


def route_view(data, order):
    """Draw only validated planning geometry, never arbitrary source labels."""
    _, info = native.reroute_plan(data, order, avoid_lines=True)
    job = order["route"]
    bounds = job["bounds"]
    x0, y0, x1, y1 = bounds
    scale = min(Fraction(488, x1-x0), Fraction(192, y1-y0))
    require(job["grid"]*scale >= 6, "窗口栅格过密，请缩小局部范围")
    center = Fraction(x0+x1, 2), Fraction(y0+y1, 2)

    def project(point):
        return (277 + float((point[0]-center[0])*scale),
                168 - float((point[1]-center[1])*scale))

    lines = []
    for (_, item), (_, head, body) in native.records(data):
        if head["type"] == "LINE" and item != order["id"]:
            pair = [tuple(map(Fraction, p)) for p in wire_groups.endpoints(body)]
            clipped = clip_segment(*pair, bounds)
            if clipped:
                lines.append([project(p) for p in clipped])

    old = info["endpoints"]
    new = info["line_avoidance"]["points"]
    length = sum(abs(v-u) for u, v in zip(*old))
    require(max(length, info["length"], job["margin"], job["grid"]) <= 10**9,
            "窗口数值过大，不适合预览")
    require(len(lines) + len(job["avoid"]) <= 500, "图元过多，请缩小预览范围")
    fig = Diagram("原理图绕线前后对照",
                  f'源文件第 {info["fileLine"]} 行  ·  同比例  ·  Y 向上  ·  坐标单位 0.01 英寸',
                  "黄色为邻线，虚线框为保留区，阴影为外扩范围")
    for i, points in enumerate((old, new)):
        color = GREEN if i else BLUE
        fig.panel(i, "拟改路线" if i else "原始直线",
                  f'长度 {info["length"]}  ·  {info["bends"]} 个折点' if i else f"长度 {length}",
                  color, f'原端点不变    /    长度增加 {info["length"]-length}' if i else
                  f'栅格 {job["grid"]}    /    留距 {job["margin"]}    /    窗内邻线 {len(lines)} 段')
        route_boxes(fig, job, project, scale)
        for a, b in lines:
            fig.line(*a, *b, GOLD, 3, "round")
        for a, b in zip(points, points[1:]):
            fig.line(*project(a), *project(b), color, 4, "round")
        for end in old:
            fig.circle(*project(end), 6, color)
            fig.circle(*project(end), 2.5, PANEL)
        fig.close_panel()
    svg = fig.finish("仅显示规划窗口内的线段和指定障碍。笔画不代表实际线宽，未写入工程，仍需核实引脚、网表和 ERC。")
    summary = dict(fileLine=info["fileLine"], original_length=length, planned_length=info["length"],
                   bends=info["bends"], visible_neighbors=len(lines), margin=job["margin"])
    return svg, summary


def tee_view(data, order):
    """Compare an obstacle-only T with the in-memory native candidate at identical scale."""
    import route

    _, info = native.reroute_plan(data, order, tee=True)
    job, tee = order["route"], info["tee"]
    bounds, margin = job["bounds"], job["margin"]
    x0, y0, x1, y1 = bounds
    scale = min(Fraction(310, x1-x0), Fraction(218, y1-y0))
    require(job["grid"]*scale >= 8, "窗口栅格过密，请缩小局部范围")
    require(max(info["length"], margin, job["grid"]) <= 10**9, "窗口数值过大，不适合预览")

    def project(point):
        return (182 + float((2*point[0]-x0-x1)*scale/2),
                170 - float((2*point[1]-y0-y1)*scale/2))

    baseline = route.plan_tee(job)
    draft = [w["points"] for w in baseline["wires"]] if baseline else []
    edges = [(p, q) for path in draft for p, q in zip(path, path[1:])]
    visible, failed = [], []
    for (_, item), (index, head, body) in native.records(data):
        if head["type"] != "LINE" or item == order["id"]:
            continue
        a, b = [tuple(map(native.geometry_number, p)) for p in wire_groups.endpoints(body)]
        if (max(a[0], b[0]) < x0-margin or min(a[0], b[0]) > x1+margin
                or max(a[1], b[1]) < y0-margin or min(a[1], b[1]) > y1+margin):
            continue
        # Keep the original endpoints for distance checks, including outside the crop.
        conflict = any(native.squared_distance(p, q, a, b) <= margin**2 for p, q in edges)
        if conflict:
            failed.append(index+1)
        clipped = clip_segment(a, b, bounds)
        if clipped:
            visible.append((*map(project, clipped), conflict))
    require(len(visible) + len(job["avoid"]) <= 500, "图元过多，请缩小预览范围")

    fig = Diagram("原理图 T 接方案对照",
                  f'源文件第 {info["fileLine"]} 行  ·  同比例  ·  Y 向上  ·  单位 0.01 英寸',
                  "蓝色主线　绿色支线　黄色邻线　实心点为接点")

    original = info["endpoints"]
    avoidance = info["line_avoidance"]
    third = tee["third"]["at"]
    captions = [f'待接第三脚   ·   窗内邻线 {len(visible)} 段',
                f'邻线冲突 {len(failed)} 段' if baseline else '未找到参考路径',
                f'主线长 {tee["trunk_length"]}   ·   支线长 {tee["branch_length"]}']
    panels = [("01   原始图页", [original], None),
              ("02   未避邻线", draft, baseline["junction"] if baseline else None),
              ("03   避障方案", avoidance["paths"], tee["at"])]
    for i, (title, paths, junction) in enumerate(panels):
        color = RED if i == 1 and failed else GREEN if i == 2 else SOFT
        fig.parts.append(f'<g transform="translate({36+i*382} 119)">'
                         f'<rect width="364" height="344" rx="15" fill="{PANEL}"/>'
                         '<rect x="14" y="48" width="336" height="245" fill="url(#grid)"/>')
        fig.text(19, 34, title, 19, TEXT, bold=True)
        if junction and max(map(abs, junction)) < 10**5:
            fig.text(345, 34, f'({junction[0]}, {junction[1]})', 17, color, "end")
        fig.text(182, 323, captions[i], 18, color, "middle", True)
        route_boxes(fig, job, project, scale)
        for j, path in enumerate(paths):
            for p, q in zip(path, path[1:]):
                fig.line(*project(p), *project(q), GREEN if j == 2 else BLUE, 4, "round")
        for p, q, conflict in visible:
            if i == 1 and conflict:
                fig.line(*p, *q, RED, 12, "round")
            fig.line(*p, *q, GOLD, 3, "round")
        for pin, color in zip((*original, third), (BLUE, BLUE, GREEN)):
            xy = project(pin)
            fig.circle(*xy, 4.8, color)
            fig.circle(*xy, 2.5, PANEL)
        if junction:
            fig.circle(*project(junction), 5, TEXT)
        fig.parts.append('</g>')
    svg = fig.finish(f"留距 {margin}。红色标出参考方案冲突的可见邻线。仅预览导线与指定障碍，未修改工程，仍需核实引脚、网表与 ERC。")
    return svg, dict(fileLine=info["fileLine"], visible_neighbors=len(visible), margin=margin,
                     draft_junction=baseline["junction"] if baseline else None,
                     draft_conflicts=len(failed) if baseline else None, conflict_lines=failed[:10],
                     junction=tee["at"], third=third, degree=tee["degree"], segments=info["segments"],
                     trunk_length=tee["trunk_length"], branch_length=tee["branch_length"],
                     considered=avoidance["considered"], closest=avoidance["closest"])


def chamfer_view(data, order, alternatives):
    """Show local clearance results, with no source labels or project identifiers."""
    comparison = native.chamfer_options(data, order, alternatives)
    rows = comparison["options"]
    target = comparison["target_mil"]
    columns = (("LINE", "邻线", 400), ("VIA", "过孔", 646), ("PAD", "贴片焊盘", 892))
    require(rows[-1]["closest"], "没有可比较的异网邻线、普通通孔或独立贴片焊盘")
    require(target < 10**6 and order["width_mil"] < 10**6, "退距或线宽过大，不适合预览")
    height = 300 + 68*len(rows)
    layer_name = "顶层" if order["layer"] == 1 else "底层"
    fig = Diagram("PCB 倒角退距对照",
                  f'{layer_name}   ·   线宽 {order["width_mil"]} mil   ·   每边等距回退   ·   单位 mil',
                  f'局部净距符合要求  {len(comparison["passing_mil"])} / {len(rows)} 档', height=height)
    fig.parts.append(f'<rect x="36" y="116" width="1128" height="76" rx="10" fill="{PANEL}"/>')

    def label(x, y, text, color=TEXT, size=19, bold=False):
        fig.text(x, y, text, size, color, "middle", bold)

    for x, name, hint in [(98, "退距", "每边"), (223, "缩短量", "中心线"), (1084, "局部结论", "本次试算")]:
        label(x, 147, name, TEXT, 19, True)
        label(x, 174, hint, SOFT, 16)
    limits = {}
    for kind, name, x in columns:
        label(x, 147, name + "净距", TEXT, 19, True)
        if kind in rows[-1]["closest"]:
            limit = rows[-1]["closest"][kind]["minimum_mil"]
            require(len(limit) <= 14, "下限数值过长，请用原生比较命令查看")
            limits[kind] = limit
            label(x, 174, "下限 " + limit, SOFT, 16)
        else:
            label(x, 174, "无比较对象", SOFT, 16)

    summary = []
    for i, row in enumerate(rows):
        y = 230 + 68*i
        cut = row["setback_mil"]
        blocked = row["status"] == "blocked"
        accent = RED if blocked else GREEN
        fill = "#392b34" if blocked else PANEL if i % 2 else "#0b2131"
        fig.parts.append(f'<rect x="36" y="{y-32}" width="1128" height="64" rx="9" fill="{fill}"/>')
        fig.line(41, y-22, 41, y+22, accent, 4, "round")
        label(98, y+1 if cut == target else y+8, str(cut), GOLD if cut == target else BLUE, 23, True)
        if cut == target:
            label(98, y+23, "原目标", GOLD, 15)
        label(223, y+7, f'{row["shorter_mil"]:.2f}', SOFT, 20)
        nearest = {}
        for kind, _, x in columns:
            item = row["closest"].get(kind)
            if item is None:
                label(x, y+7, "—", SOFT)
                continue
            gap, below = item["after_mil"], item["below"]
            require(abs(gap) < 10**7, "净距过大，不适合预览")
            nearest[kind] = {k: item[k] for k in ("fileLine", "after_mil", "below")}
            if "contact" in item:
                nearest[kind]["contact"] = item["contact"]
            value = "接触" if item.get("contact") else f"{gap:.3f}"
            label(x, y, value, RED if below else TEXT, 22, True)
            flag = "不足" if below else "满足"
            label(x, y+22, f'第 {item["fileLine"]} 行  ·  {flag}', RED if below else SOFT, 15)
        label(1084, y+7, "拦截" if blocked else "满足", accent, 21, True)
        summary.append(dict(setback_mil=cut, shorter_mil=row["shorter_mil"], nearest=nearest,
                            violations=row["violations"]))
    fig.text(38, height-63, "每类列出最近异网对象的源文件行号。净距显示到小数点后三位，判定使用舍入前的距离。", 17, SOFT)
    svg = fig.finish("仅做局部试算，不生成 PCB 副本。仍需核对回流、线长、板边和整板 DRC。")
    return svg, dict(target_mil=target, target_status=comparison["status"], limits_mil=limits,
                     passing_mil=comparison["passing_mil"], options=summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("wire", "route", "tee", "line", "via", "smd", "chamfer"),
                        help="图页端点、绕线、T 接、PCB 邻线、过孔、贴片焊盘或倒角退距")
    parser.add_argument("--alternatives-mil", nargs="+", help="仅倒角预览需要，输入小于目标退距的正整数 mil")
    parser.add_argument("source", type=Path)
    parser.add_argument("request", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--minimum-mil", help="PCB 对应的净距下限，单位 mil")
    parser.add_argument("--json", action="store_true", help="输出结构化绘图状态")
    args = parser.parse_args()
    summary = {}
    try:
        sch = args.kind in ("wire", "route", "tee")
        require(args.output.suffix.lower() == ".svg", "输出需要新 SVG 文件")
        require(args.source.suffix.lower() == (".esch2" if sch else ".epcb2"), "源文件类型不匹配")
        require((args.minimum_mil is not None) == (args.kind in ("line", "via", "smd")),
                "仅 line、via 和 smd 需要 --minimum-mil")
        require((args.alternatives_mil is not None) == (args.kind == "chamfer"),
                "仅 chamfer 需要 --alternatives-mil")
        data, raw = args.source.read_bytes(), args.request.read_bytes()
        order = native.decoder.decode(raw.decode("utf-8-sig"))
        if args.kind == "chamfer":
            svg, summary = chamfer_view(data, order, args.alternatives_mil)
        elif args.kind == "tee":
            svg, summary = tee_view(data, order)
        elif args.kind == "route":
            svg, summary = route_view(data, order)
        elif args.kind == "smd":
            svg, summary = smd_view(data, order, args.minimum_mil)
        elif sch:
            svg = wire(data, order)
        else:
            svg = copper(data, order, args.minimum_mil, args.kind == "via")
        require(data == args.source.read_bytes() and raw == args.request.read_bytes(), "输入在绘图期间改变")
        with args.output.open("xb") as f:
            f.write(svg.encode("utf-8"))
    except (OSError, ValueError, TypeError, LookupError, ArithmeticError) as exc:
        if args.json:
            print(json.dumps(dict(status="error", kind=args.kind, error=str(exc)[:500]), ensure_ascii=False))
        else:
            print(f"无法生成预览图  {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(dict(status="preview_only", kind=args.kind, **summary), ensure_ascii=False))
    else:
        print("已生成离线几何预览。未执行官方校验或修改工程。")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
