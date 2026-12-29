"""Self-contained, printable handoff review. All project values are text."""
from base64 import b64encode
from collections import defaultdict
from hashlib import sha256
from html import escape
from pathlib import Path


LABELS = {
    "nc_undocumented": ("空网缺依据", "三方都留空。先查漏接与规格要求，勿自动补 NC。"),
    "nc_connected": ("悬空脚有网络", "核对器件资料、装配版本和实际接线。"),
    "nc_missing": ("悬空脚缺行", "核对器件、引脚映射与导出范围，缺行不能当作空网。"),
    "shared_deviation": ("图板共同偏差", "先核独立预期与原理图引脚，再查转板映射。"),
    "pcb_only": ("PCB 偏差", "核对封装脚号、转板差异及板上改网。"),
    "schematic_only": ("原理图偏差", "核对图页版本、引脚端点和网标作用域。"),
    "all_different": ("三方不同", "先核对板卡、版本及引脚映射。"),
    "pad_count": ("焊盘数不符", "查封装版本、同号分盘和摘要完整性。"),
    "pad_net_conflicts": ("同号异网", "按焊盘 ID 核实同号盘的网名及实际铜连接。"),
}


STYLE = """
*{box-sizing:border-box}
body{margin:0;color:#132d40;background:#f1f5f8;font:15px/1.55 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1160px;margin:auto;padding:30px 28px}
header{background:#092334;color:white;padding:26px 32px;border-radius:16px}
.brand,.line,.tools{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.brand{color:#6ce3bf;font:bold 14px monospace;letter-spacing:1px}
.brand span{margin-left:auto;font:14px system-ui;color:#c3d6e0}
h1{margin:15px 0 20px;font-size:clamp(23px,4vw,32px);line-height:1.25}
.stats{display:grid;grid-template-columns:repeat(4,1fr);border-top:1px solid #325162;padding-top:16px}
.stats div{color:#c3d6e0;font-size:14px}.stats strong{display:block;color:white;font:600 28px/1.3 system-ui}
.stats strong.warn{color:#ffbf75}.stats strong.ok{color:#69e2be}
h2{font-size:19px;margin:0}.tools{margin:24px 0 14px}
#shown{font-size:14px;color:#587184;margin-right:auto}
input,select,button{border:1px solid #b6c9d5;background:white;color:inherit;border-radius:7px;padding:9px 12px;font:inherit;font-size:14px;max-width:100%}
input{width:215px}button{background:#155768;color:white;border-color:#155768;cursor:pointer}
.sheet,.note{background:white;border:1px solid #d4e0e7;border-radius:12px;overflow:hidden}
article{padding:18px 22px;border-bottom:1px solid #dce6ed}
article:last-child{border:0}
.line b{font:700 18px monospace}.line small{font-size:14px;color:#53687b}
label,span,code,b,small,p{overflow-wrap:anywhere}
.tag{font-size:13px;font-weight:600;background:#ffeddf;color:#9d410d;border-radius:5px;padding:3px 9px}
.cells{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:13px}
.cells.logical{grid-template-columns:repeat(3,minmax(0,1fr))}
.cells div{min-width:0;border-left:3px solid #deebef;padding-left:12px}
.cells div.alert{border-color:#ef9651}
.cells span{font-size:13px;color:#587184;display:block}
code{font:600 15px/1.6 monospace;color:#14384d;white-space:pre-wrap}
.alert code{color:#ab4517}
em{font:14px system-ui;color:#86581c}
.samples,footer{font-size:13px;color:#53687b;margin:12px 0 0}
.pairs{border-left:4px solid #d67b26;padding:12px 20px;background:#fff7e9;border-radius:8px;margin-top:16px}
.pairs p{margin:6px 0;break-inside:avoid}.pairs small{font-size:14px}
.note{padding:16px 22px;margin-top:16px}.note p{margin:5px 0}
footer{line-height:1.8}
#empty{padding:0 22px}
@media(max-width:720px){
.pairs code{display:block}.pairs .sep{display:none}
main{padding:12px}header,article,.note{padding:16px}
.stats,.cells,.cells.logical{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.line small{width:100%}input{width:100%}.brand span{margin:0}.tools{gap:8px}
}
@media print{
body{background:white;color:#111}main{padding:0}header{border:1px solid #cbd5da;background:white}
header *,header .stats strong,header .stats strong.warn,header .stats strong.ok,.brand span,.stats div{color:#111}
.tools,.sheet #empty{display:none}.sheet{margin-top:12px;overflow:visible}
article,article[hidden]{display:block!important;break-inside:avoid}.note{break-inside:avoid}
}
"""

SCRIPT = """
const rows = [...document.querySelectorAll('article')];
const byId = id => document.getElementById(id);
function update() {
  const q = byId('query').value.trim().toLowerCase(), type = byId('type').value;
  let n = 0;
  for (const row of rows) {
    row.hidden = Boolean((type && !row.dataset.type.split(' ').includes(type)) || !row.textContent.toLowerCase().includes(q));
    if (!row.hidden) n++;
  }
  byId('shown').textContent = n + ' / ' + rows.length + (byId('shown').dataset.unit || ' 个引脚');
  byId('empty').hidden = n !== 0;
}
byId('query').addEventListener('input', update);
byId('type').addEventListener('change', update);
byId('print').addEventListener('click', () => window.print());
update();
"""


def net(value):
    if value is None:
        return "<em>缺行</em>"
    if value == "":
        return "<em>空网</em>"
    if isinstance(value, list):
        return " / ".join(net(v) for v in value)
    return escape(value)


def row(change):
    kind = change["type"]
    label, hint = LABELS[kind]
    if change.get("nc_issue") and change["nc_issue"] != kind:
        hint += "同时发现" + LABELS[change["nc_issue"]][0] + "。"
    pin = escape(change["ref"])+"."+escape(change["pin"])
    physical = "expected_pads" in change
    cells = []

    def cell(title, value, alert):
        style = ' class="alert"' if alert else ""
        cells.append(f'<div{style}><span>{title}</span><code>{value}</code></div>')

    for title, field in (("独立预期", "expected"), ("原理图", "schematic"), ("PCB", "pcb")):
        cell(title, net(change[field]), change[field] != change["expected"])
    samples = ""
    if physical:
        want, have = change["expected_pads"], change["actual_pads"]
        cell("焊盘数 · 预期 → 实际", f"{want} → {have}", want != have)
        if have:
            items = "　·　".join(escape(p["id"])+" → "+net(p["net"]) for p in change["pad_sample"])
            samples = f'<p class="samples">焊盘记录（列出 {len(change["pad_sample"])} / {have}）　{items}</p>'
    cls = "cells" if physical else "cells logical"
    return (f'<article data-type="{kind}"><div class="line"><b>{pin}</b>'
            f'<span class="tag">{label}</span><small>{hint}</small></div>'
            f'<div class="{cls}">{"".join(cells)}</div>{samples}</article>')


def swaps(pairs, title="疑似两脚互换"):
    if not pairs:
        return ""
    separator = '<span class="sep">　·　</span>'
    details = []
    for pair in pairs:
        label = LABELS[pair["type"]][0]
        links = []
        for pin, want, seen in zip(pair["pins"], pair["expected"], pair["observed"]):
            links.append(f'<code>{escape(pair["ref"])}.{escape(pin)}　{net(want)} → {net(seen)}</code>')
        details.append(f'<p>{label}　{separator.join(links)}</p>')
    return (f'<section class="pairs"><h2>{title} · {len(pairs)} 组</h2>{"".join(details)}'
            '<small>箭头表示独立预期 → 偏差侧网名。请核对接口定义、观察面和脚号映射。'
            '仅提示复查，未修改接线。以下明细仍按引脚计数。</small></section>')


def render(report):
    changes, blanks = report["differences"], report["blank_pins"]
    physical = "actual_pads" in report
    mode = "含实体焊盘" if physical else "逻辑引脚"
    names = [escape(Path(p).name) for p in report["inputs"]]
    fields = "　·　".join(f"{label}　{name}" for label, name in zip(("预期", "原理图", "PCB"), names))
    if "nc_declared" in report:
        fields += "　·　NC 清单　" + names[3]
    count = report["union_pins"]
    matched = report["matching_pins"]
    metrics = [("核对引脚", count, ""), ("符合预期", matched, "ok"),
               ("差异引脚", len(changes), "warn" if changes else "ok"),
               ("涉及空网", len(blanks), "warn" if blanks else "")]
    stats = "".join(f'<div>{label}<strong class="{cls}">{n}</strong></div>' for label, n, cls in metrics)
    kinds = {change["type"] for change in changes}
    options = "".join(f'<option value="{k}">{v[0]}</option>' for k, v in LABELS.items() if k in kinds)
    cards = "\n".join(row(change) for change in changes)
    notes = ""
    if physical:
        notes += (f'<p>焊盘总数　预期 {report["expected_pads"]}，实际 {report["actual_pads"]}。'
                  f'逐脚计数有 {report["pad_count_mismatches"]} 处差异，'
                  f'同号异网涉及 {report["pad_net_conflicts"]} 个脚。两项可能重叠。</p>')
        notes += ("<p>两份快照的工程与关联 PCB 标识一致。请另核版本及装配变体。</p>"
                  if report.get("pairing") == "matched" else
                  "<p>未核实图板关联。请单独核对工程、板卡与版本。</p>")
    if "nc_declared" in report:
        notes += (f'<p><b>悬空核对</b>　清单 {report["nc_declared"]} 脚，'
                  f'三方空网与清单相符 {report["nc_matched"]} 脚，'
                  f'需复核 {report["nc_issues"]} 脚。焊盘数量另核，依据内容须人工确认。</p>')
        for entry in report["nc_records"]:
            ref, pin, reason, source = (escape(entry[k]) for k in ("ref", "pin", "reason", "source"))
            notes += f"<p><code>{ref}.{pin}</code>　{reason}　·　{source}</p>"
    elif blanks:
        pins = "、".join(escape(ref)+"."+escape(pin) for ref, pin in blanks)
        notes += f"<p>涉及空网的脚　{pins}。请逐项确认悬空依据，三方同时留空也可能计入符合预期。</p>"
    message = "没有符合筛选条件的差异。" if changes else "所列引脚未见差异。"
    digest = b64encode(sha256(SCRIPT.encode("utf-8")).digest()).decode("ascii")
    hidden = " hidden" if changes else ""
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>原理图与 PCB 三方核对</title><style>{STYLE}</style></head>
<body><main>
<header><div class="brand"><svg width="30" height="24" viewBox="0 0 30 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
<path d="M5 4h7l7 7h6M5 20h7l7-9"/><circle cx="4" cy="4" r="3"/><circle cx="4" cy="20" r="3"/><circle cx="26" cy="11" r="3"/></svg>
JLCEDA DESIGN<span>转板审查　/　{mode}</span></div>
<h1>原理图与 PCB 三方核对</h1><div class="stats">{stats}</div></header>
{swaps(report.get("swap_candidates"))}
{swaps(report.get("cycle_candidates"), "疑似多脚轮换")}
<div class="tools"><h2>差异明细</h2><span id="shown" aria-live="polite">{len(changes)} 个引脚</span>
<input id="query" type="search" placeholder="搜索位号、引脚、网络" aria-label="搜索差异">
<select id="type" aria-label="按差异类型筛选"><option value="">全部类型</option>{options}</select>
<button type="button" id="print">打印全部</button></div>
<section class="sheet">{cards}<p id="empty"{hidden}>{message}</p></section>
<div class="note">{notes}<p>核对范围仅限输入记录。缺行表示没有该脚的记录，空网表示有记录但没有网名。请另查实铜连通与整板 DRC。</p></div>
<footer>{fields}<br>本地离线报告　·　筛选只影响差异明细，统计与打印保留全部结果。</footer>
</main><script>{SCRIPT}</script></body></html>
"""


LINK_LABELS = {"split": "组内拆分", "merge": "跨组同网", "unlisted": "表外接入",
               "blank": "空网", "missing": "缺行", "ok": "完整匹配"}


def link_cards(members):
    """Show each pin once. Index net sharing without expanding all pairs."""
    groups, extra, owners = defaultdict(dict), defaultdict(list), defaultdict(list)
    for member in members:
        name, group = member["net"], member["group"]
        if group is None:
            extra[name].append(member)
        else:
            groups[group].setdefault(name, []).append(member)
    for group in sorted(groups):
        for name in groups[group]:
            if name:
                owners[name].append(group)

    def pin_list(pins):
        labels = []
        for pin in pins:
            label = escape(pin["ref"]) + "." + escape(pin["pin"])
            count = f' <small>× {pin["pads"]} 盘</small>' if "pads" in pin else ""
            labels.append(f'<code>{label}</code>{count}')
        return "　".join(labels)

    for group, nets in sorted(groups.items()):
        flags = set()
        if sum(bool(name) for name in nets) > 1:
            flags.add("split")
        rows = []
        for name, pins in nets.items():
            notes = []
            if not name:
                flags.add("missing" if name is None else "blank")
                notes.append("复核导出范围" if name is None else "复核悬空依据")
            if name and len(owners[name]) > 1:
                flags.add("merge")
                others = owners[name]
                peer = others[0] if others[0] != group else others[1]
                suffix = f" 等 {len(others)-1} 组" if len(others) > 2 else ""
                notes.append(f'也接到 <code>{escape(peer)}</code>{suffix}')
            if name in extra:
                flags.add("unlisted")
                notes.append(f'另有 {len(extra[name])} 个表外脚')
            rows.append(f'<div class="mapping"><div>{pin_list(pins)}</div>'
                        f'<code>{net(name)}</code><div>{"　".join(notes) or "—"}</div></div>')
        types = [key for key in LINK_LABELS if key in flags] or ["ok"]
        tags = "".join(f'<span class="tag {k}">{LINK_LABELS[k]}</span>' for k in types)
        yield (f'<article data-type="{" ".join(types)}"><div class="line">'
               f'<b>{escape(group)}</b>{tags}</div>{"".join(rows)}</article>')
    for name, pins in sorted(extra.items()):
        yield (f'<article data-type="unlisted"><div class="line"><b>{net(name)}</b>'
               '<span class="tag">表外接入</span></div>'
               f'<div class="samples">未在分组表中列出的同网脚　{pin_list(pins)}</div></article>')


MAP_LABELS = {
    "ok": "一致", "pin_net": "原理图错网", "pad_net": "焊盘错网", "pad_count": "数量不符",
    "pad_net_conflict": "同号异网", "missing_pin": "缺少引脚", "extra_pin": "表外引脚",
    "missing_pad": "缺少焊盘", "extra_pad": "表外焊盘",
}


def map_cards(report):
    """Show one row per pad number and an independent row for each unlisted logical pin."""
    def cell(label, value, alert=False):
        cls = ' class="alert"' if alert else ""
        return f'<div{cls}><span>{label}</span>{value}</div>'

    items = []
    for r in report["mapped_pads"]:
        flags = []
        if r["pin"] is not None and r["schematic"] != r["expected"]:
            flags.append("missing_pin" if r["schematic"] is None else "pin_net")
        items.append((r, flags+r["pad_issues"]))
    for change in report["differences"]:
        if change["type"] == "extra_pin":
            items.append((dict(change, pad=None, pads=[], source=None), ["extra_pin"]))

    for r, flags in sorted(items, key=lambda pair: (not pair[1], pair[0]["ref"],
                                                    pair[0]["pin"] or "", pair[0]["pad"] or "")):
        tags = " ".join(f'<span class="tag {key}">{MAP_LABELS[key]}</span>' for key in flags or ["ok"])
        kinds = "issue " + " ".join(flags) if flags else "ok"
        ref = escape(r["ref"])
        pin = ref+"."+escape(r["pin"]) if r["pin"] is not None else "未映射"
        pad = ref+"."+escape(r["pad"]) if r["pad"] is not None else "未映射"
        expected = net(r["expected"]) if r["expected"] is not None else "<em>表外</em>"
        sch = net(r["schematic"]) if r["pin"] is not None else "<em>无对应脚</em>"
        actual = "".join(f'<code>{net(p["net"])}</code><small>ID　{escape(p["id"])}</small>'
                         for p in r["pads"])
        if not actual:
            actual = "<em>缺行</em>" if r["pad"] is not None else "<em>无对应盘</em>"
        count = f'{r["actual_count"]} / {r["expected_count"]}' if r["pad"] is not None else "—"
        source = escape(r["source"]) if r["source"] is not None else "映射表未列出"
        body = [
            cell("逻辑脚 → 盘号", f'<b>{pin} → {pad}</b><small>{source}</small>'),
            cell("独立预期", f"<code>{expected}</code>"),
            cell("原理图", f"<code>{sch}</code>", any(k in flags for k in ("missing_pin", "pin_net", "extra_pin"))),
            cell("PCB 实体盘", actual, any(k in flags for k in ("pad_net", "pad_net_conflict", "missing_pad", "extra_pad"))),
            cell("实有 / 应有", f"<code>{count}</code>", "pad_count" in flags),
            cell("核对结果", tags),
        ]
        yield f'<article data-type="{kinds}">{"".join(body)}</article>'


def render_pin_map(report):
    cards = list(map_cards(report))
    metrics = [
        ("原理图脚差异", report["pin_errors"]), ("PCB 盘号差异", report["pad_number_errors"]),
        ("原理图脚 · 实有 / 应有", f'{report["actual_pins"]} / {report["expected_pins"]}'),
        ("实体焊盘 · 实有 / 应有", f'{report["actual_pads"]} / {report["expected_pads"]}'),
    ]
    stats = "".join(f'<div>{title}<strong class="{("warn" if n else "ok") if i < 2 else ""}">{n}</strong></div>'
                    for i, (title, n) in enumerate(metrics))
    options = "".join(f'<option value="{k}">{v}</option>' for k, v in MAP_LABELS.items())
    files = "　·　".join(escape(Path(p).name) for p in report["inputs"])
    digest = b64encode(sha256(SCRIPT.encode("utf-8")).digest()).decode("ascii")
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>原理图引脚与 PCB 焊盘映射</title><style>{STYLE}
.scope{{display:flex;flex-wrap:wrap;gap:6px 26px;margin:16px 4px 0;color:#415f72}}
.grid,article{{display:grid;grid-template-columns:26% 14% 14% 20% 12% 14%;overflow-wrap:anywhere}}
.grid{{padding:11px 22px;background:#e7eff5;font-size:14px;color:#395369}}
article>div{{min-width:0;padding-right:10px}}article>div>span:first-child{{display:none}}
article small{{display:block;color:#567184;margin-top:4px}}article small+code{{display:block;margin-top:8px}}
article[data-type~=issue]{{box-shadow:inset 4px 0 #e58445}}
article[hidden]{{display:none}}
@media print{{
article,article[hidden]{{display:grid!important;padding:10px 12px}}
.grid{{padding:10px 12px}}.grid,article,article code,.tag,.scope,.note{{font-size:12px}}
.grid span,article>div{{padding-right:6px}}.sheet .tag{{padding:2px 4px}}
}}
.tag{{display:inline-block;margin-bottom:3px}}.tag.ok{{background:#dcf4ed;color:#00624e}}
footer{{overflow-wrap:anywhere}}
@media screen and (max-width:850px){{
.grid{{display:none}}article{{grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 6px}}
article>div>span:first-child{{display:block;font-size:13px;color:#53687b;margin-bottom:4px}}
}}
</style></head><body><main>
<header><div class="brand">JLCEDA DESIGN<span>图板关联标识已匹配</span></div>
<h1>原理图引脚与 PCB 焊盘映射</h1><div class="stats">{stats}</div></header>
<div class="scope"><span>已选 {report["selected_refs"]} 个位号</span>
<span>范围外　{report["outside_pins"]} 个脚 · {report["outside_pads"]} 个实体盘</span>
<span>预期空网　{report["expected_blank_pins"]} 个脚</span></div>
<div class="tools"><h2>逐盘核对</h2><span id="shown" data-unit=" 行" aria-live="polite">{len(cards)} 行</span>
<input id="query" type="search" placeholder="搜索位号、盘号、网名或 ID" aria-label="搜索映射">
<select id="type" aria-label="按问题筛选"><option value="">全部结果</option><option value="issue">仅看差异</option>{options}</select>
<button id="print" type="button">打印全部</button></div>
<section class="sheet"><div class="grid"><span>逻辑脚 → 盘号</span><span>独立预期</span><span>原理图</span>
<span>PCB 实体盘</span><span>实有 / 应有</span><span>核对结果</span></div>
{"".join(cards)}<p id="empty" hidden>没有符合筛选条件的记录。</p></section>
<div class="note"><p>每个盘号一行，同号实体盘逐个列出。表外逻辑脚单列。一个脚对应多个盘号时，原理图差异只统计一次。</p>
<p>请核实装配版本、封装方向、空网依据和实铜连接。网名及数量一致仍需在编辑器内复查。</p></div>
<footer>{files}<br>本地离线报告　·　筛选不改变统计，打印保留全部结果。</footer>
</main><script>{SCRIPT}</script></body></html>
"""


def render_links(report):
    rows = report["link_members"]
    physical = "pads" in rows[0]
    mode = "PCB 实体焊盘" if physical else "逻辑引脚"
    metrics = [("选定引脚", report["selected_pins"], ""),
               ("完整匹配组", f'{len(report["matched_groups"])} / {report["groups"]}',
                "warn" if report["differences"] else "ok"),
               ("应同网却分开", report["lost_pairs"], "warn" if report["lost_pairs"] else ""),
               ("应分开却同网", report["gained_pairs"], "warn" if report["gained_pairs"] else "")]
    stats = "".join(f'<div>{label}<strong class="{cls}">{value}</strong></div>' for label, value, cls in metrics)
    cards = list(link_cards(rows))
    options = "".join(f'<option value="{k}">{label}</option>' for k, label in LINK_LABELS.items())
    digest = b64encode(sha256(SCRIPT.encode("utf-8")).digest()).decode("ascii")
    files = "　·　".join(escape(Path(p).name) for p in report["inputs"])
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>接口引脚分组核对</title><style>{STYLE}
.mapping,.columns{{display:grid;grid-template-columns:42% 22% 36%;align-items:baseline;overflow-wrap:anywhere}}
.mapping{{margin-top:8px;padding-left:12px;border-left:3px solid #cbdde8}}
.mapping>*{{padding-right:12px}}.mapping small,.columns{{font-size:13px;color:#516b7c}}
.columns{{padding:10px 22px 10px 34px;background:#e8f0f5}}
.tag.ok{{background:#dcf4ed;color:#056550}}.tag.merge{{background:#f1e9fe;color:#7240a0}}
article[data-type=ok] .mapping{{border-color:#53b79f}}
article[data-type~=split] .mapping{{border-color:#ea965d}}
.overview{{display:flex;flex-wrap:wrap;gap:4px 24px;color:#405d70;padding:14px 4px 0}}footer{{overflow-wrap:anywhere}}
@media(max-width:720px){{
.overview{{display:grid;grid-template-columns:1fr 1fr;gap:4px 8px}}.columns{{display:none}}.mapping{{grid-template-columns:1fr;gap:2px;margin:12px 0}}
.mapping>code:before{{content:"实际网络　";font:13px system-ui;color:#516b7c}}
}}
</style></head><body><main>
<header><div class="brand">JLCEDA DESIGN<span>接口审查　/　{mode}</span></div>
<h1>接口引脚分组核对</h1><div class="stats">{stats}</div></header>
<div class="overview"><span>缺行　{report["missing_pins"]} 脚</span><span>空网　{report["blank_pins"]} 脚</span>
<span>表外接入　{report["unlisted_pins"]} 脚</span><span>范围外　{report["outside_pins"]} 脚</span></div>
<div class="tools"><h2>引脚与实际网络</h2><span id="shown" data-unit=" 项" aria-live="polite">{len(cards)} 项</span>
<input id="query" type="search" placeholder="搜索组名、位号、脚号、网名" aria-label="搜索分组">
<select id="type" aria-label="筛选结果"><option value="">全部结果</option>{options}</select>
<button id="print" type="button">打印全部</button></div>
<section class="sheet"><div class="columns"><span>分组表中的引脚</span><span>实际网络</span><span>复查线索</span></div>
{"".join(cards)}<p id="empty" hidden>没有符合筛选条件的记录。</p></section>
<div class="note"><p>每组应在同一个网络，不同组应分开。搜索实际网名可同时定位涉及的各组与表外脚。</p>
<p>分开与同网两类差异按引脚对计数，同一脚可能参与多对。缺行和空网不参与配对，仍影响整组匹配。</p>
<p>仅核实指定脚的逻辑分组。请另查网名要求、工程版本、封装映射及实铜连接。</p></div>
<footer>{files}<br>本地离线报告　·　筛选不改变统计，打印保留全部结果。</footer>
</main><script>{SCRIPT}</script></body></html>
"""
