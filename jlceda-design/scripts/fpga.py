"""Read-only reconciliation of one FPGA's planned ports, fitted I/O, bank rails and board nets."""
import argparse
import json
from pathlib import Path
import csv
import sys

sys.dont_write_bytecode = True
from design_fields import assignments
from vendor.check_exports import pins, require


def rows(path, header):
    data = assignments(path, header)
    for i, row in enumerate(data, 2):
        if "mv" in header.split(","):
            require(row["mv"].isascii() and row["mv"].isdecimal() and int(row["mv"]) > 0,
                    f"{path.name} row {i}: mv must be a positive integer")
            row["mv"] = int(row["mv"])
    return data


def keyed(records, key):
    result = {}
    for row in records:
        require(row[key] not in result, f"duplicate {key}: {row[key]}")
        result[row[key]] = row
    return result


def reconcile(args):
    sources = [args.plan, args.fitted, args.rails, args.board]
    for i, source in enumerate(sources):
        for other in sources[:i]:
            require(not source.samefile(other), "separate inputs are required")
    plan = keyed(rows(args.plan, "port,pin,net,bank,standard,mv"), "port")
    actual = keyed(rows(args.fitted, "port,pin,bank,standard"), "port")
    rails = keyed(rows(args.rails, "bank,pin,net,mv"), "pin")
    board_all, _ = pins(args.board, False)
    board = {pin: net for (ref, pin), net in board_all.items() if ref == args.ref}
    require(board, f"missing board designator: {args.ref}")
    peers = {}
    for (ref, pin), net in board_all.items():
        if net and ref != args.ref:
            peers.setdefault(net, []).append(f"{ref}.{pin}")
    rail_by_bank, voltage_by_net = {}, {}
    for r in rails.values():
        b, n, mv = r["bank"], r["net"], r["mv"]
        require(rail_by_bank.setdefault(b, (n, mv)) == (n, mv), f"conflicting rails for bank {b}")
        require(voltage_by_net.setdefault(n, mv) == mv, f"conflicting mv for {n}")
    issues = []

    def issue(kind, item, expected, observed):
        if expected != observed:
            issues.append(dict(code=kind, item=item, expected=expected, actual=observed))

    for source, ports in [("PLAN", plan), ("FITTED", actual)]:
        used = {}
        for label, r in ports.items():
            p = r["pin"]
            if p in used:
                issue(source + "_PIN_REUSED", p, used[p], label)
            if p in rails:
                issue(source + "_SUPPLY_PIN", p, "bank supply", label)
            used[p] = label
    for p, r in rails.items():
        issue("RAIL_NET", p, r["net"], board.get(p))
    for port in sorted(plan.keys() | actual.keys()):
        a, b = plan.get(port), actual.get(port)
        if not a or not b:
            issue("PORT_SET", port, bool(a), bool(b))
            if not a:
                continue
        bank = a["bank"]
        issue("BOARD_NET", port + "@" + a["pin"], a["net"], board.get(a["pin"]))
        if bank not in rail_by_bank:
            issue("MISSING_RAIL", bank, "bank supply", None)
        else:
            issue("BANK_MV", port + "@" + bank, a["mv"], rail_by_bank[bank][1])
        if b:
            for key in ("pin", "bank", "standard"):
                issue(key.upper(), port, a[key], b[key])
                if key == "pin" and a[key] != b[key]:
                    net = board.get(b[key])
                    other = peers.get(net, [])
                    issues[-1].update(planned_net=a["net"], fitted_board_net=net,
                                      peer_count=len(other), peer_sample=other[:3])
    unlisted = board.keys() - set(rails) - {r["pin"] for r in plan.values()}
    return dict(ref=args.ref, planned_ports=len(plan), fitted_ports=len(actual),
                supply_pins=len(rails), listed_banks=len(rail_by_bank),
                board_pins=len(board), other_board_pins=len(unlisted),
                other_board_pin_details=[dict(pin=p, net=board[p]) for p in sorted(unlisted)],
                fitted_net_peers={n: peers.get(n, []) for n in sorted({
                    d["fitted_board_net"] for d in issues if d.get("fitted_board_net")})},
                match=not issues, differences_count=len(issues), differences=issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("plan", type=Path, help="port,pin,net,bank,standard,mv")
    parser.add_argument("fitted", type=Path, help="port,pin,bank,standard (effective I/O report)")
    parser.add_argument("rails", type=Path, help="bank,pin,net,mv (one row per bank supply pin)")
    parser.add_argument("board", type=Path, help="board CSV or supported .enet")
    parser.add_argument("--ref", required=True, help="FPGA designator, e.g. U1")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--report", type=Path, help="new JSON file, full differences")
    args = parser.parse_args()
    try:
        require(args.limit >= 0, "limit must be nonnegative")
        report = reconcile(args)
        if args.report:
            with args.report.open("x", encoding="utf-8") as out:
                json.dump(report, out, ensure_ascii=False, indent=2)
                out.write("\n")
            report["report"] = str(args.report)
        report.pop("fitted_net_peers")
        report["other_board_pin_sample"] = report.pop("other_board_pin_details")[:args.limit]
        report["sample"] = report.pop("differences")[:args.limit]
        status = int(not report["match"])
    except (OSError, csv.Error, ValueError) as exc:
        report, status = {"error": str(exc)}, 2
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return status


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
