"""Run public examples as subprocesses. An expected failure must have the right cause."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
S = "jlceda-design/scripts/"
N = "examples/native/"
L = "examples/led/"


def verify(cli, log, extended=False):
    def case(name, args, code, evidence):
        proc = subprocess.run([sys.executable, "-B", *args], cwd=ROOT, capture_output=True,
                              timeout=200)
        value = json.loads(proc.stdout.decode("utf-8"))
        ok = proc.returncode == code and bool(evidence(value))
        log.append(dict(case=name, command=["python", "-B", *args], expected_exit=code,
                        actual_exit=proc.returncode, passed=ok, result=value))
        print(f"{name} {'PASS' if ok else 'FAIL'}  exit={proc.returncode} / expected={code}",
              flush=True)
        if not ok:
            raise ValueError(f"{name}: {str(value)[:500]}")

    case("A4", [S+"check.py", "handoff", L+"expected.csv", L+"wrong.csv", L+"pcb-wrong.csv"], 1,
         lambda r: r["differences_count"] == 1 and r["differences_sample"] == [
             dict(ref="D1", pin="2", expected="LED_A", schematic="GND",
                  pcb="GND", type="shared_deviation")])
    case("A5", [S+"check.py", "bounds", "examples/placement/pcb.json"], 1,
         lambda r: r["errors_count"] == 1 and r["errors_sample"][0]["code"] == "KEEPOUT"
         and r["errors_sample"][0]["objects"] == ["R1", "H1_TOOL"])
    case("A6", [S+"check.py", "assembly", L+"bom.csv", L+"cpl.csv", "--fitted", L+"fitted.csv"], 0,
         lambda r: r["match"] and r["fitted_refs"] == r["shared_refs"] == r["fitted_part_checked"] == 3 and not r["differences_count"])
    for label, width, mv in [("A7.before", "0.254", 22.8014688), ("A7.after", "0.4064", 14.250918)]:
        case(label, [S+"calc.py", "copper", "--amps", "1", "--temp-c", "60",
                     "--section", "10.16,"+width+",35"], 0, lambda r: abs(r["mV"]-mv) < 1e-6)
    if extended:
        physical = [S+"check.py", "handoff", L+"expected-pads.csv", L+"readback.enet"]

        def mismatch(r):
            return (not r["match"] and r["matching_pins"] == 5 and r["differences_count"] == 1
                    and r["differences_sample"][0]["ref"] == "J1"
                    and r["differences_sample"][0]["pin"] == "2")

        case("A16.missing", physical+[L+"pads-missing.json", "--physical"], 1,
             lambda r: mismatch(r) and r["matching_logical_pins"] == 6
             and r["pad_count_mismatches"] == 1 and r["actual_pads"] == 6
             and r["differences_sample"][0]["type"] == "pad_count"
             and r["differences_sample"][0]["expected_pads"] == 2
             and r["differences_sample"][0]["actual_pads"] == 1)
        case("A16.conflict", physical+[L+"pads-conflict.json", "--physical"], 1,
             lambda r: mismatch(r) and r["expected_pads"] == r["actual_pads"] == 7
             and r["pad_count_mismatches"] == 0 and r["pad_net_conflicts"] == 1
             and r["differences_sample"][0]["pcb"] == ["GND", "LED_A"])
        case("A16.correct", physical+[L+"pads.json", "--physical"], 0,
             lambda r: r["match"] and r["matching_pins"] == r["matching_logical_pins"] == 6
             and r["expected_pads"] == r["actual_pads"] == 7 and r["differences_count"] == 0)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "local-route.json"

            def planned(r):
                draft = json.loads(path.read_bytes())
                return (r["status"] == "planned" and r["length"] == 32 and r["bends"] == 4
                        and draft["source_line"] == [50, 40, 54, 40, 54, 46, 68, 46, 68, 40, 70, 40]
                        and draft["wires"][0]["net"] == "LED_A")

            case("A13.route", [S+"route.py", L+"route.json", str(path)], 0, planned)
            log[-1]["command"][-1] = path.name
            case("A13.check", [S+"check.py", "wires", str(path)], 0,
                 lambda r: r["geometry_ok"] and r["orthogonal_segments"] == 5
                 and not r["crossings_without_junction_count"] and not r["separate_groups_by_net_count"])
            log[-1]["command"][-1] = path.name
            fail = Path(tmp) / "local-route-blocked.json"
            case("A13.blocked", [S+"route.py", L+"blocked.json", str(fail)], 1,
                 lambda r: r["status"] == "no_path" and not fail.exists())
            log[-1]["command"][-1] = fail.name

        case("A11.rename", [S+"check.py", "topology", L+"readback.enet", L+"renamed.csv"], 1,
             lambda r: r["comparable_pins"] == 6 and not r["excluded_count"]
             and r["differences_count"] == 2 and r["lost_pairs"] == r["gained_pairs"] == 0
             and r["rename_candidates_sample"] == [dict(expected="LED_A", actual="INDICATOR_A", pins=2)])
        case("A11.rewire", [S+"check.py", "topology", L+"readback.enet", L+"pcb-wrong.csv"], 1,
             lambda r: r["differences_count"] == 1 and not r["rename_candidates_count"]
             and r["lost_pairs"] == 1 and r["gained_pairs"] == 2
             and r["splits_sample"][0]["net"] == "LED_A" and r["merges_sample"][0]["net"] == "GND"
             and r["differences_sample"] == [dict(ref="D1", pin="2", expected="LED_A", actual="GND")])
        with tempfile.TemporaryDirectory() as tmp:
            html = Path(tmp) / "local-review.html"

            def review(r):
                page = html.read_text(encoding="utf-8")
                return (r["differences_count"] == 3 and r["shared_deviation"] == 1
                        and r["pad_count_mismatches"] == 2 and r["pad_net_conflicts"] == 1
                        and r["expected_pads"] == r["actual_pads"] == 7
                        and page.count("<article ") == 3 and tmp not in page
                        and all("<b>"+pin+"</b>" in page for pin in ("D1.2", "R1.2", "J1.2")))

            case("A17.report", [S+"check.py", "handoff", L+"expected-pads.csv", L+"wrong.csv",
                                L+"pads-mixed.json", "--physical", "--limit", "1", "--html", str(html)],
                 1, review)
            log[-1]["command"][-1] = html.name
            log[-1]["result"]["html"] = html.name

        paired = [S+"check.py", "handoff", L+"expected-pads.csv"]
        strict = ["--physical", "--require-pair"]
        case("A18.foreign", paired+[L+"schematic.json", L+"pads-other.json", *strict], 2,
             lambda r: r["error"] == "焊盘快照并非原理图关联的 PCB" and "match" not in r)
        case("A18.unknown", paired+[L+"readback.enet", L+"pads.json", *strict], 2,
             lambda r: "缺少图板关联信息" in r["error"] and "match" not in r)
        case("A18.paired", paired+[L+"schematic.json", L+"pads.json", *strict], 0,
             lambda r: r["pairing"] == "matched" and r["match"] and r["matching_pins"] == 6
             and r["expected_pads"] == r["actual_pads"] == 7)
        nc = [S+"check.py", "handoff", L+"expected-nc.csv", L+"schematic-nc.json",
              L+"pads-nc.json", *strict, "--nc-list"]
        case("A22.blank", nc+[L+"nc-none.json"], 1,
             lambda r: not r["match"] and r["pairing"] == "matched" and r["matching_logical_pins"] == 7
             and r["matching_pins"] == 6 and r["nc_issues"] == r["differences_count"] == 1
             and r["blank_pins_sample"] == [["J1", "3"]]
             and r["differences_sample"][0]["type"] == "nc_undocumented")
        case("A22.declared", nc+[L+"nc-list.json"], 0,
             lambda r: r["match"] and r["nc_matched"] == r["nc_declared"] == r["blank_pads"] == 1
             and r["nc_issues"] == 0 and r["matching_pins"] == 7 and r["actual_pads"] == 8)
        case("A22.missing", paired+[L+"schematic.json", L+"pads.json", *strict,
                                    "--nc-list", L+"nc-list.json"], 1,
             lambda r: not r["match"] and r["nc_issues"] == 1 and r["matching_pins"] == 6
             and r["differences_count"] == 1 and r["differences_sample"][0]["type"] == "nc_missing"
             and all(r["differences_sample"][0][k] is None for k in ("expected", "schematic", "pcb")))
        case("A24.install", [S+"selftest.py", "--json"], 0,
             lambda r: r["status"] == "passed" and r["scope"] == "offline_samples_only"
             and r["package"]["files"] >= 152
             and r["schematic"] == dict(length=36, bends=4, crossings=0)
             and r["handoff"] == dict(ref="D1", pin="2", type="shared_deviation",
                                       expected="LED_A", schematic="GND", pcb="GND")
             and r["pcb"] == dict(passing_mil=["12", "13", "14"], target_gap_mil=6))
        with tempfile.TemporaryDirectory() as tmp:
            view = Path(tmp) / "local-preview-route.svg"
            source, request = N+"neighbor.esch2", N+"reroute.json"
            saved = [(ROOT / f).read_bytes() for f in (source, request)]
            case("A25.route-view", [S+"preview.py", "route", source, request, str(view), "--json"], 0,
                 lambda r: r == dict(status="preview_only", kind="route", fileLine=5, original_length=20,
                                     planned_length=36, bends=4, visible_neighbors=1, margin=1)
                 and saved == [(ROOT / f).read_bytes() for f in (source, request)]
                 and view.read_bytes() == (ROOT / "docs/images/preview-route.svg").read_bytes()
                 and all(s not in view.read_bytes() for s in (b"LED_A", b"GND", b"<script", b"href=")))
            log[-1]["command"][-2] = view.name
        with tempfile.TemporaryDirectory() as tmp:
            view = Path(tmp) / "local-preview-smd.svg"
            source, request = N+"pads.epcb2", N+"change.json"
            saved = [(ROOT / f).read_bytes() for f in (source, request)]
            case("A26.pad-view", [S+"preview.py", "smd", source, request, str(view),
                                   "--minimum-mil", "8", "--json"], 0,
                 lambda r: r == dict(status="preview_only", kind="smd", fileLine=5, pad_line=11,
                                     shape="RECT", before_mil=10, after_mil=7, below=True, contact=False,
                                     off_layer=1, components_not_expanded=0)
                 and saved == [(ROOT / f).read_bytes() for f in (source, request)]
                 and view.read_bytes() == (ROOT / "docs/images/preview-smd.svg").read_bytes()
                 and all(s not in view.read_bytes() for s in (b"VCC_3V3", b"GND", b"<script", b"href=")))
            log[-1]["command"][-4] = view.name
        data = "jlceda-design/assets/selftest/"
        with tempfile.TemporaryDirectory() as tmp:
            html = Path(tmp) / "local-uart.html"

            def swapped(r):
                page = html.read_text(encoding="utf-8")
                return (r["pairing"] == "matched" and not r["match"]
                        and r["matching_pins"] == 4 and r["differences_count"] == 2
                        and r["shared_deviation"] == 2 and r["swap_candidates_count"] == 1
                        and r["swap_candidates_sample"] == [
                            dict(ref="J2", type="shared_deviation", pins=["2", "3"],
                                 expected=["MCU_TX", "MCU_RX"], observed=["MCU_RX", "MCU_TX"])]
                        and page.count("<article ") == 2 and "疑似两脚互换 · 1 组" in page
                        and "J2.2　MCU_TX → MCU_RX" in page and "J2.3　MCU_RX → MCU_TX" in page)

            case("A27.uart", [S+"check.py", "handoff", data+"uart-expected.csv", data+"uart-sch.json",
                              data+"uart-pads.json", "--physical", "--require-pair", "--html", str(html)],
                 1, swapped)
            log[-1]["command"][-1] = html.name
            log[-1]["result"]["html"] = html.name
        endpoints = [S+"check.py", "endpoints"]
        case("A28.logical", endpoints+[data+"wrong.csv"], 1,
             lambda r: r["review_needed"] and r["logical_pins"] == 6 and r["singletons_count"] == 1
             and r["singletons_sample"] == [dict(ref="R1", pin="2", net="LED_A")]
             and not r["case_variants_count"] and not r["blank_pins_count"])
        case("A28.physical", endpoints+[data+"uart-case.json", "--physical"], 1,
             lambda r: r["review_needed"] and r["logical_pins"] == 6 and r["physical_pads"] == 7
             and r["named_nets"] == 4 and r["singletons_count"] == 2 and not r["blank_pins_count"]
             and r["singletons_sample"] == [dict(net="MCU_TX", ref="U1", pin="5", pads=1),
                                            dict(net="MCU_Tx", ref="J2", pin="2", pads=2)]
             and r["case_variants_count"] == 1
             and r["case_variants_sample"] == [[dict(s, pins=1) for s in r["singletons_sample"]]])
        case("A28.enet", endpoints+[L+"readback.enet"], 0,
             lambda r: not r["review_needed"] and r["logical_pins"] == 6 and r["named_nets"] == 3
             and not r["singletons_count"] and not r["case_variants_count"] and not r["blank_pins_count"])
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "local-tee.json"
            fixture = data+"tee.json"
            before = (ROOT / fixture).read_bytes()

            def tee(r):
                plan = json.loads(output.read_bytes())
                return (r["status"] == "planned" and r["junction"] == plan["junction"] == [56, 46]
                        and r["segments"] == 9 and r["bends"] == 6 and r["length"] == 50
                        and r["trunk_length"] == 32 and r["branch_length"] == 18
                        and plan["source_lines"] == [[50, 40, 54, 40, 54, 46, 56, 46],
                                                    [56, 46, 68, 46, 68, 40, 70, 40],
                                                    [60, 60, 60, 56, 56, 56, 56, 46]]
                        and before == (ROOT / fixture).read_bytes())

            case("A30.tee", [S+"route.py", "--tee", fixture, str(output)], 0, tee)
            log[-1]["command"][-1] = output.name
            case("A30.check", [S+"check.py", "wires", str(output)], 0,
                 lambda r: r["geometry_ok"] and r["terminal_count"] == 3 and r["orthogonal_segments"] == 9
                 and not r["crossings_without_junction_count"] and not r["separate_groups_by_net_count"])
            log[-1]["command"][-1] = output.name
        spi = [data+"spi-"+f for f in ("expected.csv", "sch.json", "pads.json", "fixed-sch.json", "fixed-pads.json")]
        saved = [(ROOT / f).read_bytes() for f in spi]
        case("A34.endpoints", endpoints+[spi[2], "--physical"], 0,
             lambda r: not r["review_needed"] and r["logical_pins"] == r["physical_pads"] == 10
             and r["named_nets"] == 5)
        handoff = [S+"check.py", "handoff", spi[0]]
        flags = ["--physical", "--require-pair"]
        with tempfile.TemporaryDirectory() as tmp:
            html = Path(tmp) / "local-spi.html"

            def cycle(r):
                page = html.read_text(encoding="utf-8")
                return (r["pairing"] == "matched" and r["matching_pins"] == 7 and not r["match"]
                        and r["shared_deviation"] == r["differences_count"] == 3 and not r["swap_candidates_count"]
                        and r["cycle_candidates_count"] == 1 and r["cycle_candidates_sample"] == [
                            dict(ref="J3", type="shared_deviation", pins=["2", "3", "4"], pin_count=3,
                                 expected=["SCK", "MOSI", "MISO"], observed=["MOSI", "MISO", "SCK"])]
                        and page.count("<article ") == 3 and "疑似多脚轮换 · 1 组" in page
                        and "J3.4　MISO → SCK" in page)

            case("A34.cycle", handoff+spi[1:3]+flags+["--html", str(html)], 1, cycle)
            log[-1]["command"][-1] = html.name
            log[-1]["result"]["html"] = html.name
        case("A34.fixed", handoff+spi[3:]+flags, 0,
             lambda r: r["pairing"] == "matched" and r["match"] and not r["cycle_candidates_count"]
             and r["matching_pins"] == 10 and saved == [(ROOT / f).read_bytes() for f in spi])
        for name, source, blocked in [("A35.tee-view", "tee-neighbor.esch2", True),
                                      ("A35.clear", "straight.esch2", False)]:
            with tempfile.TemporaryDirectory() as tmp:
                view = Path(tmp) / ("local-preview-tee.svg" if blocked else "local-preview-clear.svg")
                inputs = [N+source, N+"tee-order.json"]
                saved = [(ROOT / f).read_bytes() for f in inputs]

                def tee_preview(r):
                    svg = view.read_bytes()
                    return (r["status"] == "preview_only" and r["kind"] == "tee"
                            and r["draft_junction"] == [56, 46] and r["third"] == [60, 60]
                            and r["junction"] == ([64, 46] if blocked else [56, 46])
                            and r["draft_conflicts"] == int(blocked)
                            and r["conflict_lines"] == ([8] if blocked else [])
                            and r["degree"] == 3 and r["segments"] == 9
                            and r["trunk_length"] == 32 and r["branch_length"] == 18
                            and (not blocked or svg == (ROOT / "docs/images/preview-tee.svg").read_bytes())
                            and all(s not in svg for s in (b"LED_A", b"GND", b"TP1", b"<script", b"href="))
                            and saved == [(ROOT / f).read_bytes() for f in inputs])

                case(name, [S+"preview.py", "tee", *inputs, str(view), "--json"], 0, tee_preview)
                log[-1]["command"][-2] = view.name
        for name, board, order, cuts, kind, gap in [
                ("A36.pad", "corner-pad.epcb2", "cut-pad-30.json", [15, 20, 25, 29], "PAD", 7.727922),
                ("A36.via", "corner.epcb2", "cut-50.json", [20, 30, 40], "VIA", 6.213203)]:
            with tempfile.TemporaryDirectory() as tmp:
                view = Path(tmp) / ("local-preview-chamfer.svg" if kind == "PAD" else "local-preview-via-cut.svg")
                inputs = [N+board, N+order]
                original = [(ROOT / f).read_bytes() for f in inputs]

                def cut_preview(r):
                    svg = view.read_bytes()
                    target = r["options"][-1]
                    near = target["nearest"][kind]
                    return (r["status"] == "preview_only" and r["target_status"] == "target_blocked"
                            and r["passing_mil"] == cuts and near["below"] and near["after_mil"] == gap
                            and near["fileLine"] == (10 if kind == "PAD" else 9)
                            and target["violations"] == 1
                            and (svg == (ROOT / "docs/images/preview-chamfer.svg").read_bytes()
                                 if kind == "PAD" else "无比较对象".encode() in svg)
                            and all(s not in svg for s in (b"VCC_3V3", b"GND", b"<script", b"href="))
                            and original == [(ROOT / f).read_bytes() for f in inputs])

                case(name, [S+"preview.py", "chamfer", *inputs, str(view), "--alternatives-mil",
                            *map(str, cuts), "--json"], 0, cut_preview)
                log[-1]["command"][6] = view.name
        usb = [data+"usb-"+f for f in ("expected.csv", "sch.json", "pads.json", "fixed-sch.json", "fixed-pads.json")]
        saved_usb = [(ROOT / f).read_bytes() for f in usb]
        case("A37.basic", endpoints+[usb[1]], 0,
             lambda r: not r["review_needed"] and r["logical_pins"] == 8 and r["named_nets"] == 3
             and not r["singletons_count"] and "single_device_nets_count" not in r)
        peer = dict(net="USB_DP", ref="J1", pin_count=2, pins=["A6", "B6"])
        case("A37.sch", endpoints+[usb[1], "--device-peers"], 1,
             lambda r: r["review_needed"] and r["single_device_nets_count"] == 1
             and not r["singletons_count"] and r["single_device_nets_sample"] == [peer])
        case("A37.pcb", endpoints+[usb[2], "--physical", "--device-peers"], 1,
             lambda r: r["review_needed"] and r["single_device_nets_count"] == 1
             and r["physical_pads"] == r["logical_pins"] == 8
             and r["single_device_nets_sample"] == [dict(peer, pad_counts=[1, 1])])
        usb_check = [S+"check.py", "handoff", usb[0]]
        case("A37.trace", usb_check+usb[1:3]+["--physical", "--require-pair"], 1,
             lambda r: r["pairing"] == "matched" and r["differences_count"] == r["shared_deviation"] == 2
             and r["matching_pins"] == 6 and [(p["ref"], p["pin"]) for p in r["differences_sample"]]
             == [("ESD1", "1"), ("U1", "05")]
             and all(p["expected"] == "USB_DP" and p["schematic"] == p["pcb"] == "USB_D_P"
                     for p in r["differences_sample"]))
        case("A37.fixed", usb_check+usb[3:]+["--physical", "--require-pair"], 0,
             lambda r: r["pairing"] == "matched" and r["match"] and r["matching_pins"] == 8
             and not r["differences_count"] and saved_usb == [(ROOT / f).read_bytes() for f in usb])
        spi_links = [S+"check.py", "links", data+"spi-links.csv"]
        usb_links = [S+"check.py", "links", data+"usb-links.csv"]
        tables = [ROOT / cmd[-1] for cmd in (spi_links, usb_links)]
        saved_tables = [p.read_bytes() for p in tables]

        def shifted(r):
            return (not r["match"] and r["outside_pins"] == 4 and r["comparable_pins"] == 6
                    and r["lost_pairs"] == r["gained_pairs"] == r["split_groups"] == r["merged_nets"] == 3
                    and r["differences_sample"][0]["group"] == "clock"
                    and r["differences_sample"][0]["witness"][0]["net"] == "MOSI")

        case("A38.sch", spi_links+[spi[1]], 1, shifted)
        case("A38.pcb", spi_links+[spi[2], "--physical"], 1,
             lambda r: shifted(r) and r["differences_sample"][0]["witness"][0]["pads"] == 1)
        case("A38.pcb-fixed", spi_links+[spi[4], "--physical"], 0,
             lambda r: r["match"] and r["matched_groups_count"] == 3 and r["outside_pins"] == 4
             and r["matched_groups_sample"][0] == dict(group="clock", net="SCK", pins=2))
        case("A38.split", usb_links+[usb[1]], 1,
             lambda r: not r["match"] and r["lost_pairs"] == 4 and r["gained_pairs"] == 0
             and r["differences_count"] == 1 and r["differences_sample"][0]["group"] == "D+"
             and r["matched_groups_sample"] == [dict(group="D-", net="USB_DM", pins=4)])
        case("A38.sch-fixed", usb_links+[usb[3]], 0,
             lambda r: r["match"] and r["matched_groups_count"] == 2 and r["comparable_pins"] == 8
             and saved_tables == [p.read_bytes() for p in tables]
             and saved_usb == [(ROOT / f).read_bytes() for f in usb])
        for name, command, file, code, count, marker in [
                ("A39.pcb", spi_links+[spi[2], "--physical", "--limit", "0"], "local-spi-map.html",
                 1, 3, 'data-type="split merge"'),
                ("A39.fixed", spi_links+[spi[4], "--physical"], "local-spi-fixed.html", 0, 3, 'data-type="ok"'),
                ("A39.sch", usb_links+[usb[1]], "local-usb-map.html", 1, 2, "USB_D_P")]:
            with tempfile.TemporaryDirectory() as tmp:
                html = Path(tmp) / file
                source = [ROOT / command[2], ROOT / command[3]]
                saved = [f.read_bytes() for f in source]

                def link_report(r):
                    page = html.read_text(encoding="utf-8")
                    return (r["match"] == (code == 0) and page.count("<article ") == count
                            and marker in page and "接口引脚分组核对" in page
                            and str(ROOT) not in page and "https://" not in page
                            and (name != "A39.pcb" or ("differences_sample" not in r
                                 and page.count(marker) == 3 and "J3.2" in page and "U1.14" in page))
                            and (name != "A39.fixed" or page.count(marker) == 3)
                            and saved == [f.read_bytes() for f in source])

                case(name, command+["--html", str(html)], code, link_report)
                log[-1]["command"][-1] = file
                log[-1]["result"]["html"] = file
        for name, signal, pulls, issue in [("sda", "SDA", ["1800,5", "1800,5"], "sink"),
                                            ("scl", "SCL", ["4700,5"], "rise"),
                                            ("candidate", "SCL", ["2200,5"], None)]:
            cmd = [S+"calc.py", "i2c", "--signal", signal, "--vmax-v", "3.6", "--vol-v", "0.4",
                   "--sink-ma", "3", "--cap-pf", "100", "--rise-ns", "300"]
            for value in pulls:
                cmd.extend(["--pullup", value])
            case("A42."+name, cmd, int(bool(issue)),
                 lambda r: r["signal"] == signal and r["pullups"] == len(pulls)
                 and r["issues"] == ([issue] if issue else [])
                 and (r["sink_margin_ma"] < 0) == (issue == "sink")
                 and (r["rise_margin_ns"] < 0) == (issue == "rise")
                 and 1066 < r["allowed_min_ohm"] < 1067 and 3540 < r["allowed_max_ohm"] < 3541)
        for label, rate, orders, hits, last in [
                ("dc", 50000, 2, [1, 2], ["0", "1000"]),
                ("outside", 48000, 2, [], ["15000", "17000"]),
                ("third", 48000, 3, [3], ["0", "1500"])]:
            case("A43."+label, [S+"calc.py", "alias-band", "--sample-hz", str(rate),
                               "--source-hz", "399500,400500", "--band-hz", "0,1000",
                               "--harmonics", str(orders)], int(bool(hits)),
                 lambda r: r["in_band"] == hits and len(r["rows"]) == orders
                 and r["rows"][-1]["observed_hz"] == last
                 and r["rows"][-1]["includes_dc"] == bool(hits)
                 and r["rows"][-1]["overlap_hz"] == (["0", "1000"] if hits else None))
        for label, cycles, step, code, residual, first in [
                ("short", "47.5", "1", 1, 2.025034, 59.5),
                ("long", "59.5", "1", 0, 0.295972, 59.5),
                ("small", "47.5", "0.125", 0, 0.253129, 47.5)]:
            case("A44."+label, [S+"calc.py", "adc-settle", "--bits", "12", "--divider-ohm",
                               "100000,100000", "--series-ohm", "1000", "--switch-ohm", "1000",
                               "--sample-pf", "10", "--clock-mhz", "12", "--cycles", cycles,
                               "--step-fs", step, "--budget-lsb", "0.5", "--alternatives", "47.5", "59.5"],
                 code, lambda r: r["total_ohm"] == 52000 and r["tau_us"] == 0.52
                 and r["shortest_passing_cycles"] == first and len(r["options"]) == 2
                 and r["selected"]["cycles"] == float(cycles)
                 and r["selected"]["meets_budget"] == (code == 0)
                 and abs(r["selected"]["residual_lsb"]-residual) < 1e-6)
        mapping = [data+"usb-map.csv", data+"usb-map-sch.json"]
        for label, source, code in [("swap", data+"usb-map-swap.json", 1), ("ok", usb[4], 0)]:
            inputs = mapping+[source]
            saved = [(ROOT / f).read_bytes() for f in inputs]

            def mapped(r):
                return (r["pairing"] == "matched" and r["match"] == (not code)
                        and r["expected_pins"] == r["actual_pins"] == 2 and not r["pin_errors"]
                        and r["expected_pads"] == r["actual_pads"] == 4
                        and r["outside_pins"] == r["outside_pads"] == 4
                        and r["pad_number_errors"] == r["differences_count"] == 2*code
                        and [(x["pin"], x["pad"], x["type"]) for x in r.get("differences_sample", [])]
                        == ([("D+", "B6", "pad_net"), ("D-", "B7", "pad_net")] if code else [])
                        and saved == [(ROOT / f).read_bytes() for f in inputs])

            case("A45."+label, [S+"check.py", "pin-map", *inputs], code, mapped)
            with tempfile.TemporaryDirectory() as tmp:
                page = Path(tmp)/("local-pad-"+label+".html")

                def map_page(r):
                    html = page.read_text(encoding="utf8")
                    return (r["match"] == (not code) and r["differences_count"] == 2*code
                            and "differences_sample" not in r and html.count("<article ") == 4
                            and html.count('data-type="issue pad_net"') == 2*code
                            and html.count('data-type="ok"') == 4-2*code
                            and all(t in html for t in ("J1.D+ → J1.B6", "J1.D- → J1.B7", "J1-B6", "J1-A7"))
                            and str(ROOT) not in html and "https://" not in html
                            and saved == [(ROOT / f).read_bytes() for f in inputs])

                case("A46."+label, [S+"check.py", "pin-map", *inputs, "--limit", "0", "--html", str(page)],
                     code, map_page)
                log[-1]["command"][-1] = page.name
                log[-1]["result"]["html"] = page.name
        for label, cable, panel, code in [("cross", "cross", "panel-pads.json", 1),
                                          ("pcb", "ok", "panel-pads-bad.json", 1),
                                          ("ok", "ok", "panel-pads.json", 0)]:
            inputs = [data + f for f in ("harness.json", f"harness-{cable}.csv", "main-sch.json",
                                         "main-pads.json", "panel-sch.json", panel)]
            saved = [(ROOT / f).read_bytes() for f in inputs]

            def wiring(r):
                if not (r["match"] == (code == 0) and r["cores"] == r["observed_pairs"] == 4
                        and r["unlisted_contacts"] == 0 and r["matching_cores"] == (2 if code else 4)
                        and saved == [(ROOT / f).read_bytes() for f in inputs]):
                    return False
                cross = 2 if label == "cross" else 0
                if not (r["missing_pairs"] == r["unexpected_pairs"] == r["cable_affected_cores"] == cross
                        and r["board_endpoint_errors"] == (2 if label == "pcb" else 0)
                        and r["differences_count"] == (2 * code + cross)):
                    return False
                if code:
                    rows = r["differences_sample"][:2]
                    flags = ["pair_not_recorded", "unexpected_peer"] if cross else ["b_pad_net"]
                    return ([x["id"] for x in rows] == ["to-panel", "to-main"]
                            and all(x["issues"] == flags for x in rows))
                return True

            case("A47."+label, [S+"check.py", "harness", *inputs], code, wiring)
        for label, plan, pcb, code in [("unlisted", "harness.json", "mounts-pads.json", 1),
                                       ("wrong", "harness-mounts.json", "mounts-bad.json", 1),
                                       ("ok", "harness-mounts.json", "mounts-pads.json", 0)]:
            inputs = [data + f for f in (plan, "harness-ok.csv", "main-sch.json", "main-pads.json",
                                         "mounts-sch.json", pcb)]
            saved = [(ROOT / f).read_bytes() for f in inputs]

            def fixtures(r):
                if not (r["match"] == (code == 0) and r["matching_cores"] == r["observed_pairs"] == 4
                        and r["board_endpoint_errors"] == r["cable_affected_cores"] == 0
                        and saved == [(ROOT / f).read_bytes() for f in inputs]):
                    return False
                if label == "unlisted":
                    return (r["unlisted_contacts"] == r["differences_count"] == 2
                            and [x["pin"] for x in r["differences_sample"]] == ["MP", "SH"])
                if not (r["mount_groups"] == 2 and r["unlisted_contacts"] == 0
                        and r["mount_errors"] == r["differences_count"] == code):
                    return False
                if not code:
                    return True
                row = r["differences_sample"][0]
                return (row["issues"] == ["pad_net"] and row["actual_count"] == 2
                        and row["net"] == row["actual_pin_net"] == "CHASSIS"
                        and row["wrong_pads"] == [dict(id="shell-right", pin="SH", net="GND")])

            case("A48."+label, [S+"check.py", "harness", *inputs], code, fixtures)
        clock = [data + "clock-" + name for name in ("expected.csv", "sch.json", "pads.json",
                                                     "fixed-sch.json", "fixed-pads.json")]
        saved = [(ROOT / f).read_bytes() for f in clock]
        screen = [S+"check.py", "endpoints"]
        case("A49.base", screen+[clock[1], "--device-peers"], 0,
             lambda r: not r["review_needed"] and r["named_nets"] == 1 and "same_net_pairs_count" not in r)
        pair = dict(ref="R7", pins=["1", "2"], net="SPI_CLK", external_pins=2)
        case("A49.sch", screen+[clock[1], "--two-pin"], 1,
             lambda r: r["review_needed"] and r["two_pin_refs"] == r["two_pin_comparable"] == 1
             and r["same_net_pairs_sample"] == [pair] and r["singletons_count"] == 0)
        case("A49.pcb", screen+[clock[2], "--two-pin", "--physical"], 1,
             lambda r: r["physical_pads"] == r["logical_pins"] == 4
             and r["same_net_pairs_sample"] == [dict(pair, pad_counts=[1, 1])])
        compare_clock = [S+"check.py", "handoff", clock[0]]
        paired = ["--physical", "--require-pair"]
        case("A49.shared", compare_clock+clock[1:3]+paired, 1,
             lambda r: r["pairing"] == "matched" and r["shared_deviation"] == r["differences_count"] == 2
             and [(x["ref"], x["pin"]) for x in r["differences_sample"]] == [("R7", "2"), ("U2", "5")])
        case("A49.fixed", screen+[clock[3], "--two-pin"], 0,
             lambda r: r["named_nets"] == 2 and r["two_pin_comparable"] == 1 and not r["same_net_pairs_count"])
        case("A49.paired", compare_clock+clock[3:]+paired, 0,
             lambda r: r["pairing"] == "matched" and r["matching_pins"] == 4 and r["match"]
             and saved == [(ROOT / f).read_bytes() for f in clock])
        for label, sch, pads, expected in [
                ("both", "pair-cross-sch.json", "pair-cross-pads.json", ["schematic_crossed", "pcb_crossed"]),
                ("pcb", "pair-sch.json", "pair-cross-pads.json", ["pcb_crossed", "snapshot_difference"]),
                ("ok", "pair-sch.json", "pair-pads.json", [])]:
            inputs = [data + name for name in ("pair.csv", sch, pads)]
            saved = [(ROOT / f).read_bytes() for f in inputs]

            def polarity(r):
                if not (r["pairing"] == "matched" and r["pairs"] == 1 and r["match"] == (not expected)
                        and r["matching_pairs"] == int(not expected) and r["differences_count"] == int(bool(expected))
                        and saved == [(ROOT / f).read_bytes() for f in inputs]):
                    return False
                if not expected:
                    return True
                row = r["differences_sample"][0]
                return (row["issues"] == expected and row["pair"] == "D0" and row["pcb"] == "crossed"
                        and [e["pin"] for e in row["endpoints"]] == ["07", "08", "12", "11"]
                        and row["endpoints"][2]["pad_nets"] == ["D0_N"])

            case("A50."+label, [S+"check.py", "polarity", *inputs], int(bool(expected)), polarity)
        for label, state, before, after in [
                ("cross", "crossed", "straight", "crossed"),
                ("double", "double_crossed", "crossed", "crossed"),
                ("bypass", "shared_net", "straight", "straight"),
                ("ok", "straight", "straight", "straight")]:
            inputs = [data + name for name in ("pair.csv", "series-sch.json", "series-"+label+".json", "series.csv")]
            saved = [(ROOT / f).read_bytes() for f in inputs]

            def coupled(r):
                if not (r["pairing"] == "matched" and r["series_pairs"] == r["pairs"] == 1
                        and r["match"] == (label == "ok") and r["matching_pairs"] == int(label == "ok")
                        and r["differences_count"] == int(label != "ok")
                        and saved == [(ROOT / f).read_bytes() for f in inputs]):
                    return False
                if label == "ok":
                    return True
                row = r["differences_sample"][0]
                return (row["schematic"] == "straight" and row["pcb"] == state
                        and row["issues"] == ["pcb_"+state, "snapshot_difference"]
                        and row["pcb_segments"] == dict(before=before, after=after,
                                                       shared_nets=["TX_P"] if label == "bypass" else [])
                        and [e["pin"] for e in row["endpoints"]] == ["07", "08", "1", "2", "2", "1", "12", "11"])

            case("A51."+label, [S+"check.py", "polarity", *inputs[:3], "--series", inputs[3]],
                 int(label != "ok"), coupled)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "local-lead.json"
            required = [dict(id=x, minimum=4, actual=4) for x in ("R1.2", "D1.2")]
            case("A54.plan", [S+"route.py", data+"lead.json", str(output)], 0,
                 lambda r: r["leads"] == required and r["bends"] == 4 and r["length"] == 32
                 and json.loads(output.read_bytes())["source_line"] == [50,40,54,40,54,46,66,46,66,40,70,40])
            log[-1]["command"][-1] = output.name
            case("A54.check", [S+"check.py", "wires", str(output)], 0,
                 lambda r: r["geometry_ok"] and r["orthogonal_segments"] == 5
                 and not r["crossings_without_junction_count"] and not r["separate_groups_by_net_count"])
            log[-1]["command"][-1] = output.name
            blocked = Path(tmp) / "local-lead-blocked.json"
            case("A54.blocked", [S+"route.py", data+"lead-blocked.json", str(blocked)], 1,
                 lambda r: r["status"] == "no_path" and not blocked.exists())
            log[-1]["command"][-1] = blocked.name
            fail = Path(tmp) / "local-tee-corner.json"
            out = Path(tmp) / "local-tee-retry.json"
            case("A55.corner", [S+"route.py", "--tee", data+"tee-corner.json", str(fail)], 1,
                 lambda r: r["status"] == "no_path" and not fail.exists())
            log[-1]["command"][-1] = fail.name
            case("A55.retry", [S+"route.py", "--tee", data+"tee-retry.json", str(out)], 0,
                 lambda r: r["junction"] == [54, 44] and r["length"] == 30 and r["bends"] == 4
                 and r["comparison"]["selected"] == "alternative" and r["comparison"]["initial_length"] is None
                 and json.loads(out.read_bytes())["source_lines"][2] == [54,46,54,44])
            log[-1]["command"][-1] = out.name
            case("A55.check", [S+"check.py", "wires", str(out)], 0,
                 lambda r: r["geometry_ok"] and r["terminal_count"] == 3 and r["orthogonal_segments"] == 7
                 and not r["crossings_without_junction_count"] and not r["separate_groups_by_net_count"])
            log[-1]["command"][-1] = out.name
        labels = [data+"label-"+name for name in ("sch.json", "pads.json", "fixed.json", "links.csv")]
        label_saved = [(ROOT / f).read_bytes() for f in labels]
        audit = ["--label-audit"]

        def label_check(r):
            flags = r["label_flags_sample"]
            return (r["logical_pins"] == 8 and r["named_nets"] == 4 and r["singletons_count"] == 0
                    and r["label_groups_count"] == r["label_flags_count"] == 2
                    and [row["changes"][0]["code"] for row in flags] == ["U+FF3F", "U+200B"]
                    and all(row["changes"][0]["position"] == 4 and row["pins"] == 2 for row in flags)
                    and [row["ref"] for row in flags] == ["D1", "C2"])

        case("A57.base", screen+[labels[0]], 0,
             lambda r: r["named_nets"] == 4 and not r["review_needed"] and "label_flags_count" not in r)
        case("A57.sch", screen+[labels[0]]+audit, 1, label_check)
        case("A57.pcb", screen+[labels[1], "--physical"]+audit, 1,
             lambda r: label_check(r) and r["physical_pads"] == 9)
        check_groups = [S+"check.py", "links", labels[3]]
        case("A57.split", check_groups+[labels[0], "--limit", "0"], 1,
             lambda r: r["split_groups"] == 2 and r["lost_pairs"] == 8 and not r["merged_nets"])
        case("A57.fixed", screen+[labels[2]]+audit, 0,
             lambda r: r["named_nets"] == 2 and r["label_flags_count"] == r["label_groups_count"] == 0)
        case("A57.links", check_groups+[labels[2], "--limit", "0"], 0,
             lambda r: r["match"] and r["matched_groups_count"] == 2 and r["selected_pins"] == 8
             and label_saved == [(ROOT / f).read_bytes() for f in labels])
        gap_inputs = [data+"gap-"+name+".json" for name in ("sheet", "board", "fixed")]
        gap_saved = [(ROOT / path).read_bytes() for path in gap_inputs]
        box_test = [S+"check.py", "bounds"]
        clearances = ["--item-gap", "2", "--keepout-gap", "3", "--edge-gap", "2"]
        case("A58.base", box_test+[gap_inputs[0]], 0,
             lambda r: r["geometry_ok"] and "gaps_count" not in r)
        case("A58.sheet", box_test+[gap_inputs[0], "--item-gap", "6"], 1,
             lambda r: r["errors_count"] == 1 and r["unit"] == "10mil"
             and r["errors_sample"][0]["code"] == "ITEM_GAP"
             and r["errors_sample"][0]["objects"] == ["U1", "CLK_LABEL"]
             and r["errors_sample"][0]["points"] == [["30", "30"], ["33", "34"]]
             and r["errors_sample"][0]["squared"] == "25")
        case("A58.diagonal", box_test+[gap_inputs[0], "--item-gap", "5"], 0,
             lambda r: r["geometry_ok"] and r["gaps_sample"][0]["at_minimum"] == 1)
        case("A58.edge", box_test+[gap_inputs[1]]+clearances, 1,
             lambda r: r["errors_count"] == 1 and r["errors_sample"][0]["code"] == "EDGE_GAP"
             and r["errors_sample"][0]["boundary"] == "xmin"
             and r["errors_sample"][0]["objects"] == ["J1"]
             and [s["compared"] for s in r["gaps_sample"]] == [1, 3, 3])
        case("A58.fixed", box_test+[gap_inputs[2]]+clearances, 0,
             lambda r: r["geometry_ok"] and r["unit"] == "mm" and r["gaps_count"] == 3
             and all(s["at_minimum"] == 1 for s in r["gaps_sample"])
             and [s["closest"]["squared"] for s in r["gaps_sample"]] == ["4", "9", "4"]
             and gap_saved == [(ROOT / path).read_bytes() for path in gap_inputs])
        text_files = [data+name for name in ("text-direct.json", "text-boxes.json", "lead.json")]
        text_saved = [(ROOT / path).read_bytes() for path in text_files]
        direct, boxes, request = text_files
        wire_test = [S+"check.py", "wires"]
        case("A59.base", wire_test+[direct], 0,
             lambda r: r["geometry_ok"] and r["terminal_count"] == 2 and "text_ok" not in r)
        case("A59.cover", wire_test+[direct, "--text-boxes", boxes], 1,
             lambda r: r["geometry_ok"] and not r["text_ok"] and r["text_issues_count"] == 1
             and r["text_issues_sample"][0]["code"] == "TEXT_OVERLAP"
             and r["text_issues_sample"][0]["text"] == "LED_NOTE"
             and r["text_issues_sample"][0]["points"] == [["57", "40"], ["57", "40"]])
        with tempfile.TemporaryDirectory() as tmp:
            rerouted = Path(tmp) / "local-text-wire.json"
            case("A59.plan", [S+"route.py", request, str(rerouted)], 0,
                 lambda r: r["status"] == "planned" and r["segments"] == 5
                 and json.loads(rerouted.read_bytes())["terminals"] == json.loads(text_saved[0])["terminals"])
            log[-1]["command"][-1] = rerouted.name
            copy = rerouted.read_bytes()
            case("A59.clear", wire_test+[str(rerouted), "--text-boxes", boxes], 0,
                 lambda r: r["geometry_ok"] and r["text_ok"] and r["text_pairs"] == r["text_at_minimum"] == 5
                 and r["closest_text_sample"][0]["gap"] == "2.500000" and not r["text_issues_count"]
                 and not r["text_skipped_segments"] and not r["separate_groups_by_net_count"]
                 and not r["crossings_without_junction_count"] and rerouted.read_bytes() == copy
                 and text_saved == [(ROOT / path).read_bytes() for path in text_files])
            log[-1]["command"][-3] = rerouted.name

        text_jobs = [data+f for f in ("text-path.json", "text-path-tee.json", "text-path-boxes.json")]
        text_inputs = [(ROOT / path).read_bytes() for path in text_jobs]
        text_args = ["--text-boxes", text_jobs[2]]
        with tempfile.TemporaryDirectory() as tmp:
            plain = Path(tmp) / "local-no-text.json"
            case("A61.base", [S+"route.py", text_jobs[0], str(plain)], 0,
                 lambda r: r["length"] == 20 and r["segments"] == 1 and "text_clearance" not in r)
            log[-1]["command"][-1] = plain.name
            case("A61.cover", wire_test+[str(plain)]+text_args, 1,
                 lambda r: r["geometry_ok"] and not r["text_ok"] and r["text_issues_count"] == 1
                 and r["text_issues_sample"][0]["text"] == "LED_NOTE")
            log[-1]["command"][-3] = plain.name
            for index, label in enumerate(("pair", "tee")):
                target = Path(tmp) / ("local-text-"+label+".json")
                flags = ["--tee"] if index else []
                def check_text_path(r):
                    summary = r["text_clearance"]
                    points = json.loads(target.read_bytes())["terminals"]
                    pins = json.loads(text_inputs[index])["pins"]
                    return (summary["boxes"] == 2 and summary["unit"] == "10mil"
                            and summary["closest"]["gap"] == "2.500000"
                            and points == [dict(id=p["id"], net=p["net"], at=[p["x"], p["y"]]) for p in pins]
                            and r["length"] == (52 if index else 32)
                            and (not index or (r["junction"] == [66, 46] and r["comparison"]["feasible"] == 4)))

                case("A61."+label, [S+"route.py"]+flags+text_args+[text_jobs[index], str(target)], 0,
                     check_text_path)
                log[-1]["command"][-1] = target.name
                target_saved = target.read_bytes()
                case("A61."+label+"-audit", wire_test+[str(target)]+text_args, 0,
                     lambda r: r["text_ok"] and r["geometry_ok"] and r["text_pairs"] == (18 if index else 10)
                     and not r["text_issues_count"] and not r["separate_groups_by_net_count"]
                     and not r["crossings_without_junction_count"] and target.read_bytes() == target_saved
                     and text_inputs == [(ROOT / path).read_bytes() for path in text_jobs])
                log[-1]["command"][-3] = target.name
    if not cli:
        print("SKIP native CLI cases (add --cli or --extended to run JLCEDA Pro)")
        return

    tool = [S+"native.py"]
    case("A1.bad", tool+["validate", N+"orphan.esch2"], 1,
         lambda r: any(p.get("code") == "LINE_GROUP_DANGLING" and p.get("fileLine") == 5
                       and p.get("field") == "lineGroup" and p.get("severity") == "error"
                       for p in r["baseline"]["problems"]))
    case("A1.fixed", tool+["validate", N+"base.esch2"], 0, lambda r: r["baseline"]["ok"])
    pair = [N+"base.epcb2", N+"change.json"]
    def valid_target(r):
        return (r["baseline"]["ok"] and r["candidate"]["ok"] and r["target"] == dict(
            document="bbbcdef012345678", id="b000000000000002", net="VCC_3V3",
            layer="1", from_mil="10", to_mil="16"))

    case("A3", tool+["audit", *pair, N+"drift.epcb2"], 1,
         lambda r: valid_target(r) and not r["exact"] and r["unexpected_count"] == 1
         and r["unexpected"][0]["fileLine"] == 7 and r["unexpected"][0]["fields"] == ["width"]
         and r["unexpected"][0]["id"] == "b000000000000003"
         and r["unexpected"][0]["net"] == "GND" and r["unexpected"][0]["locked"] is True
         and r["unexpected"][0]["expected_mil"] == "18" and r["unexpected"][0]["actual_mil"] == "12")
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "preview.epcb2"
        base = (ROOT / pair[0]).read_bytes()
        for name, action in [("A2.write", "widen"), ("A2.read", "audit")]:
            case(name, tool+[action, *pair, str(dest)], 0,
                 lambda r: valid_target(r) and r["mode"] == action and r["exact"]
                 and dest.read_bytes() == (ROOT / N / "expected.epcb2").read_bytes()
                 and base == (ROOT / pair[0]).read_bytes())
            log[-1]["command"][-1] = "preview.epcb2"

        if not extended:
            return

        straight = N+"straight.esch2"
        instruction = N+"reroute.json"
        original_page = (ROOT / straight).read_bytes()
        routed = Path(tmp) / "local-preview-route.esch2"

        def correct_route(r):
            route = r["reroute"]
            return (r["exact"] and r["candidate"]["ok"] and r["candidate"]["records"] == 10
                    and route["net"] == "LED_A" and route["endpoints"] == [[50, 40], [70, 40]]
                    and route["added"] == 4 and route["length"] == 32 and route["bends"] == 4
                    and r["candidate_groups"]["segments"] == 5
                    and r["candidate_groups"]["status"] == "connected"
                    and (ROOT / straight).read_bytes() == original_page)

        for label, action in [("A14.write", "reroute-wire"), ("A14.audit", "audit-route")]:
            case(label, tool+[action, straight, instruction, str(routed)], 0, correct_route)
            log[-1]["command"][-1] = routed.name
        wrong = Path(tmp) / "local-preview-route-wrong.esch2"
        wrong.write_bytes(routed.read_bytes().replace(b'"value":"LED_A"', b'"value":"GND"'))
        case("A14.wrong", tool+["audit-route", straight, instruction, str(wrong)], 1,
             lambda r: r["candidate"]["ok"] and r["candidate_groups"]["status"] == "connected"
             and not r["exact"] and r["unexpected_count"] == 1
             and r["unexpected"][0]["fileLine"] == 6 and r["unexpected"][0]["fields"] == ["value"]
             and r["unexpected"][0]["expected_net"] == "LED_A" and r["unexpected"][0]["actual_net"] == "GND"
             and (ROOT / straight).read_bytes() == original_page)
        log[-1]["command"][-1] = wrong.name

        neighbor = N+"neighbor.esch2"
        base_page = (ROOT / neighbor).read_bytes()
        detour = Path(tmp) / "local-detour.esch2"
        case("A23.intercept", tool+["reroute-wire", neighbor, instruction, str(detour)], 2,
             lambda r: "第 8 行线段距离不足或接触" in r["error"] and not detour.exists()
             and (ROOT / neighbor).read_bytes() == base_page)
        log[-1]["command"][-1] = detour.name

        def detour_ok(r):
            info = r["reroute"]
            scan = info["line_avoidance"]
            return (r["exact"] and r["candidate"]["ok"] and r["candidate"]["records"] == 13
                    and info["length"] == 36 and info["bends"] == 4 and info["net"] == "LED_A"
                    and scan["points"] == [[50, 40], [54, 40], [54, 32], [68, 32], [68, 40], [70, 40]]
                    and scan["considered"] == 1 and scan["closest"]["fileLine"] == 8
                    and scan["closest"]["distance"] > scan["margin"] == 1
                    and r["candidate_groups"]["status"] == "connected"
                    and (ROOT / neighbor).read_bytes() == base_page
                    and detour.read_bytes().splitlines()[5:9] == base_page.splitlines()[5:9])

        for label, action in [("A23.write", "reroute-wire"), ("A23.audit", "audit-route")]:
            case(label, tool+[action, neighbor, instruction, str(detour), "--avoid-lines"], 0, detour_ok)
            log[-1]["command"][-2] = detour.name
        case("A23.contacts", tool+["wire-groups", str(detour), "--contacts"], 0,
             lambda r: r["wire_groups"]["groups"] == 2 and r["contacts"]["segments"] == 6
             and r["contacts"]["crossing_count"] == r["contacts"]["review_count"] == 0)
        log[-1]["command"][-2] = detour.name

        lead_page = Path(tmp) / "local-lead.esch2"
        lead_order = data+"lead-order.json"
        source_page = data+"neighbor.esch2"
        page_bytes = (ROOT / source_page).read_bytes()
        for label, action in [("write", "reroute-wire"), ("audit", "audit-route")]:
            case("A54."+label, tool+[action, source_page, lead_order, str(lead_page), "--avoid-lines"], 0,
                 lambda r: r["exact"] and r["candidate"]["ok"] and not r["candidate"]["warnings"]
                 and r["reroute"]["leads"] == required and r["reroute"]["length"] == 36
                 and r["reroute"]["line_avoidance"]["points"] == [[50,40],[54,40],[54,32],[66,32],[66,40],[70,40]]
                 and r["candidate_groups"]["status"] == "connected"
                 and lead_page.read_bytes().splitlines()[5:9] == page_bytes.splitlines()[5:9]
                 and (ROOT / source_page).read_bytes() == page_bytes)
            log[-1]["command"][-2] = lead_page.name
        case("A54.contacts", tool+["wire-groups", str(lead_page), "--contacts"], 0,
             lambda r: r["contacts"]["segments"] == 6 and r["contacts"]["review_count"] == 0
             and r["contacts"]["crossing_count"] == 0)
        log[-1]["command"][-2] = lead_page.name

        tee_src, tee_order = N+"tee-neighbor.esch2", N+"tee-order.json"
        tee_page = Path(tmp) / "local-tee.esch2"
        tee_before = (ROOT / tee_src).read_bytes()
        order_before = (ROOT / tee_order).read_bytes()

        def tee_matches(r):
            info = r["reroute"]
            node, avoid = info["tee"], info["line_avoidance"]
            return (r["exact"] and r["candidate"]["ok"] and r["candidate_groups"]["status"] == "connected"
                    and node["at"] == [64, 46] and node["degree"] == node["leaves"] == 3
                    and node["fileLines"] == [11, 12, 17] and node["third"]["at"] == [60, 60]
                    and info["segments"] == 9 and info["added"] == 8 and info["net"] == "LED_A"
                    and avoid["closest"]["fileLine"] == 8 and avoid["closest"]["distance"] > 1
                    and tee_page.read_bytes().splitlines()[5:9] == tee_before.splitlines()[5:9]
                    and (ROOT / tee_src).read_bytes() == tee_before
                    and (ROOT / tee_order).read_bytes() == order_before)

        for label, action in [("A31.write", "reroute-wire"), ("A31.audit", "audit-route")]:
            case(label, tool+[action, tee_src, tee_order, str(tee_page), "--tee"], 0, tee_matches)
            log[-1]["command"][-2] = tee_page.name
        case("A31.contacts", tool+["wire-groups", str(tee_page), "--contacts"], 0,
             lambda r: r["wire_groups"]["groups"] == 2 and r["contacts"]["segments"] == 10
             and r["contacts"]["crossing_count"] == r["contacts"]["review_count"] == 0)
        log[-1]["command"][-2] = tee_page.name
        retry = Path(tmp) / "local-tee-retry.esch2"
        retry_inputs = [data+"tee-neighbor.esch2", data+"tee-retry-order.json"]
        retry_saved = [(ROOT / f).read_bytes() for f in retry_inputs]
        for label, action in [("write", "reroute-wire"), ("audit", "audit-route")]:
            case("A55."+label, tool+[action, *retry_inputs, str(retry), "--tee"], 0,
                 lambda r: r["exact"] and r["candidate"]["ok"] and not r["candidate"]["warnings"]
                 and r["reroute"]["comparison"]["selected"] == "alternative"
                 and r["reroute"]["tee"]["at"] == [54, 44] and r["reroute"]["tee"]["degree"] == 3
                 and r["candidate_groups"]["status"] == "connected"
                 and retry.read_bytes().splitlines()[5:9] == retry_saved[0].splitlines()[5:9]
                 and retry_saved == [(ROOT / f).read_bytes() for f in retry_inputs])
            log[-1]["command"][-2] = retry.name
        case("A55.contacts", tool+["wire-groups", str(retry), "--contacts"], 0,
             lambda r: r["contacts"]["segments"] == 8 and r["contacts"]["review_count"] == 0
             and r["contacts"]["crossing_count"] == 0)
        log[-1]["command"][-2] = retry.name
        shifted = Path(tmp) / "local-tee-shift.esch2"
        shifted.write_bytes(tee_page.read_bytes().replace(b'"startY":60,', b'"startY":61,', 1))
        case("A31.shift", tool+["audit-route", tee_src, tee_order, str(shifted), "--tee"], 1,
             lambda r: r["candidate"]["ok"] and r["candidate_groups"]["status"] == "connected"
             and not r["exact"] and r["unexpected_count"] == 1
             and r["unexpected"][0]["fileLine"] == 15 and r["unexpected"][0]["fields"] == ["startY"])
        log[-1]["command"][-2] = shifted.name

        def gap(r):
            groups = r["wire_groups"]
            issue = groups["issues"][0]
            left, right = issue["sample"]
            return (r["baseline"]["ok"] and groups["issues_count"] == 1
                    and issue["code"] == "DISCONNECTED_ENDPOINTS" and issue["components"] == 2
                    and left["fileLine"] == 5 and left["end"] == ["139", "100"]
                    and right["fileLine"] == 6 and right["start"] == ["140", "100"])

        for name, code in [("bends", 1), ("eased", 0)]:
            src = N+name+".epcb2"
            saved = (ROOT / src).read_bytes()

            def angles(r):
                b = r["bends"]
                branch, = b["branch_sample"]
                if not (r["baseline"]["ok"] and not r["baseline"]["warnings"]
                        and (ROOT / src).read_bytes() == saved and b["branches"] == 1
                        and branch["net"] == "GND" and branch["degree"] == 3
                        and all(s["locked"] for s in branch["segments"])):
                    return False
                if not code:
                    return (b["status"] == "no_flagged_pairs" and b["pairs"] == b["inner_135"] == 4
                            and not b["issue_sample"])
                return (b["status"] == "review" and b["pairs"] == 2 and b["acute"] == b["right"] == 1
                        and [(x["kind"], x["layer"], x["net"], x["at_mil"],
                              [s["fileLine"] for s in x["segments"]]) for x in b["issue_sample"]]
                        == [("right", 1, "VCC_3V3", ["300", "200"], [5, 6]),
                            ("acute", 2, "GND", ["300", "200"], [8, 9])])

            case("A29."+name, tool+["bends", src], code, angles)

        for name, code in [("contacts", 1), ("eased", 0)]:
            src = N+name+".epcb2"
            saved = (ROOT / src).read_bytes()

            def contact_check(r):
                b = r["bends"]
                c = b["contacts"]
                if not (r["baseline"]["ok"] and not r["baseline"]["warnings"]
                        and b["status"] == "no_flagged_pairs" and (ROOT / src).read_bytes() == saved):
                    return False
                if not code:
                    return c["status"] == "clear" and c["review_count"] == 0 and b["branches"] == 1
                cross, = c["samples"]["different_net"]
                return (c["status"] == "review" and c["review_count"] == 3
                        and c["counts"]["same_net"] == {"UNSPLIT_T": 1, "OVERLAP": 1}
                        and cross["code"] == "CROSSING" and cross["at"] == ["180", "200"]
                        and cross["layer"] == 1 and [s["fileLine"] for s in cross["segments"]] == [5, 14])

            case("A40."+name, tool+["bends", src, "--contacts"], code, contact_check)

        for name, code in [("spacing", 1), ("spacing-ok", 0)]:
            src = N+name+".epcb2"
            saved = (ROOT / src).read_bytes()

            def spacing_check(r):
                info = r["spacing"]
                if not (r["baseline"]["ok"] and not r["baseline"]["warnings"]
                        and info["pairs"] == 4 and (ROOT / src).read_bytes() == saved):
                    return False
                if not code:
                    return (info["status"] == "within_limit" and info["below"] == 0
                            and info["counts"]["at_minimum"] == 4)
                kinds = ["overlap", "touching", "below_minimum", "at_minimum"]
                hits = [info["samples"][k][0] for k in kinds]
                return (info["status"] == "review" and info["below"] == 3
                        and info["counts"] == dict.fromkeys(kinds, 1)
                        and [hit["signed_gap_mil"] for hit in hits] == [-1, 0, 5, 6]
                        and [hit["segments"][1]["fileLine"] for hit in hits] == [7, 8, 9, 10])

            case("A41."+name, tool+["spacing", src, "--min-clearance-mil", "6"], code, spacing_check)

        near = data+"via-near.epcb2"
        limit = data+"via-limit.epcb2"
        via_sources = [(ROOT / f).read_bytes() for f in (near, limit)]

        def via_sources_unchanged():
            return via_sources == [(ROOT / f).read_bytes() for f in (near, limit)]

        case("A56.lines", tool+["spacing", near, "--min-clearance-mil", "9"], 0,
             lambda r: via_sources_unchanged() and r["spacing"]["pairs"] == 1 and r["spacing"]["below"] == 0
             and r["spacing"]["status"] == "within_limit")
        for label, file, code, kind in [("near", near, 1, "below_minimum"), ("limit", limit, 0, "at_minimum")]:
            def check_via_spacing(r):
                info = r["via_spacing"]
                sample = info["samples"][kind][0]
                return (via_sources_unchanged() and r["baseline"]["ok"] and not r["baseline"]["warnings"]
                        and info["status"] == ("review" if code else "within_limit")
                        and info["pairs"] == info["inner_only_vias"] == info["counts"][kind] == 1
                        and info["unresolved_count"] == 0 and info["below"] == code
                        and sample["line"]["fileLine"] == 5 and sample["line"]["net"] == "VCC_3V3"
                        and sample["via"]["fileLine"] == 8 and sample["via"]["net"] == "GND"
                        and sample["layer"] == 1 and sample["signed_gap_mil"] == 9-code)

            case("A56."+label, tool+["via-spacing", file, "--min-via-clearance-mil", "9"], code,
                 check_via_spacing)

        drills = [data+name+".epcb2" for name in ("drill-near", "drill-limit", "via-limit")]
        drill_sources = [(ROOT / f).read_bytes() for f in drills]
        drill_rules = ["--min-drill-gap-mil", "8", "--min-ring-mil", "5"]
        case("A60.line", tool+["via-spacing", drills[0], "--min-via-clearance-mil", "9"], 0,
             lambda r: r["via_spacing"]["pairs"] == 2 and r["via_spacing"]["below"] == 0)
        for label, file, code, kind in [("near", drills[0], 1, "below_minimum"),
                                        ("limit", drills[1], 0, "at_minimum")]:
            def drill_check(r):
                info = r["via_drills"]
                sample = info["samples"][kind][0]
                return (r["baseline"]["ok"] and not r["baseline"]["warnings"]
                        and info["status"] == ("review" if code else "within_limit")
                        and info["normal_vias"] == 2 and info["pairs"] == info["counts"][kind] == 1
                        and info["pairs_below"] == info["rings_below"] == code
                        and info["rings_at_minimum"] == 2-code
                        and info["narrowest_ring"]["ring_mil"] == str(5-code)
                        and sample["same_net"] is True and sample["signed_gap_mil"] == 8-code
                        and [v["fileLine"] for v in sample["vias"]] == [8, 9])

            case("A60."+label, tool+["via-drills", file]+drill_rules, code, drill_check)
        case("A60.blind", tool+["via-drills", drills[2]]+drill_rules, 1,
             lambda r: r["via_drills"]["status"] == "unsupported_via"
             and r["via_drills"]["unsupported_count"] == 1 and r["via_drills"]["pairs"] == 0
             and r["via_drills"]["unsupported"][0]["fileLine"] == 10
             and drill_sources == [(ROOT / f).read_bytes() for f in drills])

        for label, file, code in [("detour", "length.epcb2", 1), ("ok", "length-ok.epcb2", 0)]:
            inputs = [data+file, data+"length.json"]
            saved = [(ROOT / f).read_bytes() for f in inputs]

            def check_lengths(r):
                info = r["pair_length"]
                if not (r["baseline"]["ok"] and not r["baseline"]["warnings"]
                        and info["n"]["length_mil"] == 400 and info["max_delta_mil"] == "10"
                        and saved == [(ROOT / f).read_bytes() for f in inputs]):
                    return False
                if code:
                    return (info["status"] == "over_limit" and info["longer"] == "p"
                            and info["p"]["segments"] == 5 and info["p"]["diagonal_projection_mil"] == "40"
                            and abs(info["delta_mil"] - 16.568542494924) < 1e-10)
                return (info["status"] == "within_limit" and info["longer"] == "equal"
                        and info["delta_mil"] == 0 and info["margin_mil"] == 10)

            case("A52."+label, tool+["pair-length", *inputs], code, check_lengths)

        for label, file, code, length_over, skew_over, delta in [
                ("equal", "length-ok.epcb2", 1, False, True, 0),
                ("long", "length.epcb2", 1, True, False, 16.5685424949238),
                ("both", "skew.epcb2", 0, False, False, 8.2842712474619)]:
            inputs = [data+file, data+"skew.json"]
            saved = [(ROOT / f).read_bytes() for f in inputs]

            def check_skew(r):
                result = r["pair_length"]
                t = result["timing"]
                low, high = t["p_minus_n_ps"]
                return (r["baseline"]["ok"] and not r["baseline"]["warnings"]
                        and result["status"] == ("over_limit" if code else "within_limit")
                        and result["length_status"] == ("over_limit" if length_over else "within_limit")
                        and t["status"] == ("over_limit" if skew_over else "within_limit")
                        and t["worst_later"] == "n" and t["max_skew_ps"] == "3"
                        and abs(low - (delta * 0.0254 * 5.8 - 4)) < 1e-12
                        and abs(high - (delta * 0.0254 * 6.2 - 2)) < 1e-12
                        and abs(t["worst_skew_ps"] + low) < 1e-12
                        and abs(t["margin_ps"] - (3 + low)) < 1e-12
                        and saved == [(ROOT / f).read_bytes() for f in inputs])

            case("A53."+label, tool+["pair-length", *inputs], code, check_skew)

        corner = N+"corner.epcb2"
        original_corner = (ROOT / corner).read_bytes()
        blocked_cut = Path(tmp) / "local-cut-50.epcb2"
        cut = Path(tmp) / "local-cut-30.epcb2"
        case("A32.block", tool+["chamfer", corner, N+"cut-50.json", str(blocked_cut)], 1,
             lambda r: not blocked_cut.exists() and r["chamfer"]["status"] == "blocked"
             and r["chamfer"]["failed_lines"] == [9] and "created" not in r
             and r["chamfer"]["closest"]["VIA"]["after_mil"] == 6.213203)
        log[-1]["command"][-1] = blocked_cut.name

        def cut_ok(r):
            c = r["chamfer"]
            before, after = original_corner.splitlines(), cut.read_bytes().splitlines()
            return (r["exact"] and r["candidate"]["ok"] and c["violations"] == 0
                    and c["inner_angles"] == [135, 135] and c["diagonal_mil"] == [[270, 200], [300, 230]]
                    and c["closest"]["VIA"]["before_mil"] == 25
                    and c["closest"]["VIA"]["after_mil"] == 20.355339
                    and before[:4] == after[:4] and before[6:] == after[6:9] and len(after) == 10
                    and original_corner == (ROOT / corner).read_bytes())

        for label, action in [("A32.write", "chamfer"), ("A32.audit", "audit-chamfer")]:
            case(label, tool+[action, corner, N+"cut-30.json", str(cut)], 0, cut_ok)
            log[-1]["command"][-1] = cut.name
        case("A32.bends", tool+["bends", str(cut)], 0,
             lambda r: r["bends"]["inner_135"] == r["bends"]["pairs"] == 2
             and r["bends"]["status"] == "no_flagged_pairs")
        log[-1]["command"][-1] = cut.name

        pad_source = N+"corner-pad.epcb2"
        pad_original = (ROOT / pad_source).read_bytes()
        pad_order = N+"cut-pad-30.json"
        pad_blocked = Path(tmp) / "local-pad-30.epcb2"
        pad_out = Path(tmp) / "local-pad-20.epcb2"
        case("A33.options", tool+["chamfer-options", pad_source, pad_order,
                                  "--alternatives-mil", "15", "20", "25", "29"], 1,
             lambda r: r["comparison"]["passing_mil"] == [15, 20, 25, 29]
             and r["comparison"]["status"] == "target_blocked"
             and r["comparison"]["options"][-2]["closest"]["PAD"]["after_mil"] == 8.435029
             and "candidate" not in r and pad_original == (ROOT / pad_source).read_bytes())
        case("A33.block", tool+["chamfer", pad_source, pad_order, str(pad_blocked)], 1,
             lambda r: not pad_blocked.exists() and r["chamfer"]["failed_lines"] == [10]
             and r["chamfer"]["closest"]["PAD"]["after_mil"] == 7.727922)
        log[-1]["command"][-1] = pad_blocked.name
        for label, action in [("A33.write", "chamfer"), ("A33.audit", "audit-chamfer")]:
            case(label, tool+[action, pad_source, N+"cut-pad-20.json", str(pad_out)], 0,
                 lambda r: r["exact"] and r["candidate"]["ok"] and r["chamfer"]["off_layer_pads"] == 1
                 and r["chamfer"]["closest"]["PAD"]["after_mil"] == 14.79899
                 and pad_out.read_bytes().splitlines()[7:11] == pad_original.splitlines()[7:11]
                 and pad_original == (ROOT / pad_source).read_bytes())
            log[-1]["command"][-1] = pad_out.name

        case("A8.gap", tool+["wire-groups", N+"gap.esch2"], 1, gap)
        case("A8.base", tool+["wire-groups", N+"base.esch2"], 0,
             lambda r: r["wire_groups"]["status"] == "connected"
             and r["wire_groups"]["groups"] == 1 and r["wire_groups"]["segments"] == 3
             and not r["wire_groups"]["issues_count"])

        page = Path(tmp) / "local-preview-wire.esch2"
        broken = N+"gap.esch2"
        original = (ROOT / broken).read_bytes()
        for label, action in [("A12.write", "repair-wire"), ("A12.audit", "audit-wire")]:
            case(label, tool+[action, broken, N+"repair.json", str(page)], 0,
                 lambda r: r["mode"] == action and r["exact"] and r["candidate"]["ok"]
                 and r["repair"]["fileLine"] == 5 and r["repair"]["field"] == "endX"
                 and r["repair"]["before"]["issues_count"] == 1
                 and r["candidate_groups"]["status"] == "connected"
                 and original == (ROOT / broken).read_bytes()
                 and page.read_bytes() == (ROOT / N / "base.esch2").read_bytes())
            log[-1]["command"][-1] = page.name

        def trial(name, source, expected_code, via_limit=None):
            path = Path(tmp) / (name + ".epcb2")
            old = (ROOT / N / source).read_bytes()
            args = tool + ["widen", N+source, N+"change.json", str(path), "--min-clearance-mil", "6"]
            if via_limit:
                args.extend(["--min-via-clearance-mil", via_limit])

            def evidence(r):
                if not (valid_target(r) and r["exact"] and (ROOT / N / source).read_bytes() == old):
                    return False
                if expected_code == 1:
                    if path.exists() or "created" in r:
                        return False
                elif path.read_bytes() != old.replace(b'"width":10,', b'"width":16,', 1):
                    return False
                lines = r["clearance"]
                if via_limit:
                    via = r["via_clearance"]
                    return (lines["status"] == "within_limit" and via["off_layer"] == 1
                            and via["unresolved_count"] == 0 and via["compared"] == 1
                            and via["closest"]["fileLine"] == 8 and via["closest"]["before_mil"] == 9
                            and via["closest"]["after_mil"] == 6 and via["newly_below"] == expected_code
                            and via["status"] == ("below_minimum" if expected_code else "within_limit"))
                return (lines["closest"]["fileLine"] == 7 and lines["newly_below"] == expected_code
                        and lines["closest"]["before_mil"] == (8 if expected_code else 86)
                        and lines["closest"]["after_mil"] == (5 if expected_code else 83)
                        and lines["status"] == ("below_minimum" if expected_code else "within_limit"))

            case(name, args, expected_code, evidence)
            log[-1]["command"][6] = path.name

        trial("A9.tight", "tight.epcb2", 1)
        trial("A9.base", "base.epcb2", 0)
        trial("A10.via", "vias.epcb2", 1, "7")
        trial("A10.boundary", "vias.epcb2", 0, "6")

        pads = N+"pads.epcb2"
        baseline = (ROOT / pads).read_bytes()
        safe = Path(tmp) / "local-preview-pad.epcb2"
        refused = Path(tmp) / "local-preview-pad-tight.epcb2"

        def pad_trial(label, action, dest, limit, code):
            def evidence(r):
                smd = r["smd_clearance"]
                near = smd["closest"]
                if not (valid_target(r) and r["exact"] and (ROOT / pads).read_bytes() == baseline
                        and r["clearance"]["closest"]["after_mil"] == 83
                        and r["via_clearance"]["closest"]["after_mil"] == 6
                        and r["clearance"]["status"] == r["via_clearance"]["status"] == "within_limit"
                        and smd["compared"] == smd["off_layer"] == 1 and smd["unresolved_count"] == 0
                        and near["fileLine"] == 11 and near["net"] == "GND" and near["shape"] == "RECT"
                        and near["before_mil"] == 10 and near["after_mil"] == 7
                        and smd["newly_below"] == smd["violations"] == code
                        and smd["status"] == ("below_minimum" if code else "within_limit")):
                    return False
                if dest == refused:
                    return not dest.exists() and "created" not in r
                return dest.read_bytes() == baseline.replace(b'"width":10}', b'"width":16}', 1)

            args = tool+[action, pads, N+"change.json", str(dest), "--min-clearance-mil", "6",
                         "--min-via-clearance-mil", "6", "--min-smd-clearance-mil", limit]
            case(label, args, code, evidence)
            log[-1]["command"][6] = dest.name

        pad_trial("A15.corner", "widen", refused, "8", 1)
        pad_trial("A15.equal", "widen", safe, "7", 0)
        pad_trial("A15.audit", "audit", safe, "8", 1)

        def dc_trial(label, action, source, code):
            path = Path(tmp) / (label+".epcb2")
            old = (ROOT / N / source).read_bytes()
            expected = old.replace(b'"width":10,', b'"width":16,', 1)
            if action == "audit":
                path.write_bytes(expected)

            def evidence(r):
                dc = r["dc_budget"]
                if not (valid_target(r) and r["exact"] and (ROOT / N / source).read_bytes() == old
                        and r["clearance"]["status"] == "within_limit"
                        and r["clearance"]["closest"]["after_mil"] == 83
                        and dc["max_drop_mv"] == 50 and dc["saved_mv"] == 8.5505508
                        and dc["target"]["after_mv"] == 14.250918
                        and dc["legs"]["return"]["after_mv"] == 19.001224
                        and dc["legs"]["supply"]["segments"] == 2):
                    return False
                if code:
                    peak = dc["largest_drop"]["segments"][0]
                    if not (dc["status"] == "over_budget" and dc["after_mv"] == 56.0536108
                            and peak["fileLine"] == 8 and peak["locked"] and peak["width_mil"] == 5
                            and "created" not in r):
                        return False
                    return not path.exists() if action == "widen" else path.read_bytes() == expected
                return (dc["status"] == "within_limit" and dc["after_mv"] == 44.6528764
                        and dc["largest_drop"]["segments"][0]["fileLine"] == 7
                        and dc["smallest_area"]["segments"][0]["fileLine"] == 8
                        and path.read_bytes() == expected)

            case(label, tool+[action, N+source, N+"change.json", str(path), "--min-clearance-mil", "6",
                              "--dc-budget", N+"budget.json"], code, evidence)
            log[-1]["command"][6] = path.name

        dc_trial("A19.block", "widen", "series.epcb2", 1)
        dc_trial("A19.audit", "audit", "series.epcb2", 1)
        dc_trial("A19.allow", "widen", "series-wide.epcb2", 0)

        def contact_trial(label, name, code):
            src = N + name + ".esch2"
            snapshot = (ROOT / src).read_bytes()

            def evidence(r):
                groups, hits = r["wire_groups"], r["contacts"]
                event = hits["review" if code else "crossings"][0]
                return (r["baseline"]["ok"] and groups["status"] == "connected" and groups["groups"] == 2
                        and hits["status"] == ("review" if code else "clear")
                        and hits["review_count"] == code and hits["crossing_count"] == 1-code
                        and event["code"] == ("UNSPLIT_T" if code else "CROSSING")
                        and event["at"] == ["60", "40"]
                        and [(e["fileLine"], e["net"]) for e in event["lines"]] == [(5, "LED_A"), (8, "GND")]
                        and (ROOT / src).read_bytes() == snapshot)

            case(label, tool+["wire-groups", src, "--contacts"], code, evidence)

        contact_trial("A20.touch", "touch", 1)
        contact_trial("A20.cross", "cross", 0)

        widths = N+"widths.epcb2"
        inputs = [ROOT / f for f in (widths, N+"change.json", N+"budget.json", N+"change-14.json")]
        saved = [p.read_bytes() for p in inputs]
        limits = ["--dc-budget", N+"budget.json", "--min-clearance-mil", "6", "--min-via-clearance-mil", "7"]

        def unchanged():
            return saved == [p.read_bytes() for p in inputs]

        def comparison(r):
            c = r["comparison"]
            options = c["options"]
            vias = [o["nearest"]["via_clearance"] for o in options]
            return (unchanged() and r["baseline"]["ok"] and "created" not in r and "candidate" not in r
                    and r["target"]["to_mil"] == "16" and c["status"] == "alternatives_only"
                    and c["passing_mil"] == ["12", "13", "14"]
                    and [o["width_mil"] for o in options] == ["11", "12", "13", "14", "15", "16"]
                    and [o["failed"] for o in options] == [["dc_budget"], [], [], [],
                                                           ["via_clearance"], ["via_clearance"]]
                    and options[0]["drop_mv"] == 51.1305664 and options[-1]["drop_mv"] == 44.6528764
                    and all(v["net"] == "SENSE" and v["fileLine"] == 10 for v in vias)
                    and [v["after_mil"] for v in vias] == [8.5, 8, 7.5, 7, 6.5, 6])

        case("A21.options", tool+["width-options", widths, N+"change.json", "--alternatives-mil",
                                  "11", "12", "13", "14", "15", *limits], 1, comparison)
        selected = Path(tmp) / "local-width-14.epcb2"
        case("A21.boundary", tool+["widen", widths, N+"change-14.json", str(selected), *limits], 0,
             lambda r: unchanged() and r["exact"] and r["target"]["to_mil"] == "14"
             and r["dc_budget"]["status"] == r["via_clearance"]["status"] == "within_limit"
             and r["via_clearance"]["closest"]["after_mil"] == 7
             and r["dc_budget"]["after_mv"] == log[-1]["result"]["comparison"]["options"][3]["drop_mv"]
             and selected.read_bytes() == saved[0].replace(b'"width":10,', b'"width":14,', 1))
        log[-1]["command"][6] = selected.name


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--offline", action="store_true", help="运行全部离线案例，不调用专业版 CLI")
    ap.add_argument("--cli", action="store_true", help="包括嘉立创原生文件实测，须安装官方桌面 CLI")
    ap.add_argument("--extended", action="store_true", help="含 CLI、正交接线、三脚 T 接规划与原生副本与同页邻线避障、端点修复与接触检查、PCB 外层转角与倒角副本、邻线、过孔及独立贴片焊盘净距、网表拓扑、实体焊盘、图板关联、双脚互换、单脚网、悬空清单、供电回路压降及线宽比较验收")
    ap.add_argument("--report", type=Path, help="仅写入新文件，含命令和实际输出")
    args = ap.parse_args()
    if args.offline and (args.cli or args.extended):
        ap.error("--offline 不能与 --cli 或 --extended 一起使用")
    if args.extended:
        args.cli = True
    log = []
    result = dict(started=datetime.now(timezone.utc).isoformat(), python=platform.python_version(),
                  platform=platform.system(), cli=None, cases=log)
    try:
        if args.cli:
            exe = shutil.which("lceda-pro") or shutil.which("easyeda-pro")
            if not exe:
                raise ValueError("未找到嘉立创专业版 CLI，请检查 PATH")
            version = subprocess.run([exe, "--help"], capture_output=True, timeout=45, check=True,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            result["cli"] = version.stdout.decode("utf-8-sig").strip().splitlines()[0]
            print(result["cli"], flush=True)
        verify(args.cli, log, args.extended or args.offline)
        if args.report:
            with args.report.open("x", encoding="utf-8", newline="\n") as fp:
                json.dump(result, fp, ensure_ascii=False, indent=2)
                fp.write("\n")
    except (ValueError, KeyError, TypeError, IndexError, OSError, subprocess.SubprocessError) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"PASS {len(log)}/{len(log)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
