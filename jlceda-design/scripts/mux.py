"""Check declared exclusive resources per simultaneous operating profile (offline)."""
import argparse
import csv
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from design_fields import assignments
from vendor.check_exports import require


def read(path, header):
    fields = header.split(",")
    for row in assignments(path, header):
        yield tuple(row[key] for key in fields)


def analyze(inventory, allocation):
    require(not inventory.samefile(allocation), "provide two distinct inputs")
    modes, owners, issues = {}, {}, []
    for resource, mode in read(inventory, "resource,mode"):
        options = modes.setdefault(resource, set())
        require(mode not in options, f"duplicate inventory entry: {resource}/{mode}")
        options.add(mode)
    seen, profiles = set(), {}
    for row in read(allocation, "profile,resource,mode,consumer"):
        require(row not in seen, f"duplicate assignment: {row}")
        seen.add(row)
        profile, resource, mode, consumer = row
        require(profiles.setdefault(profile.casefold(), profile) == profile,
                f"ambiguous profile spelling: {profile}")
        entry = dict(profile=profile, resource=resource, mode=mode, consumer=consumer)
        if resource not in modes:
            issues.append(dict(code="UNKNOWN_RESOURCE", **entry))
        elif mode not in modes[resource]:
            issues.append(dict(code="UNLISTED_MODE", **entry))
        key = profile, resource
        if key in owners:
            issues.append(dict(code="RESOURCE_BUSY", previous=owners[key], **entry))
        else:
            owners[key] = dict(mode=mode, consumer=consumer)
    return dict(profiles=len(profiles), declared_resources=len(modes), assignments=len(seen),
                conflict_count=len(issues), conflicts=issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("inventory", type=Path, help="resource,mode")
    parser.add_argument("allocation", type=Path, help="profile,resource,mode,consumer")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--report", type=Path, help="full JSON, new file only")
    args = parser.parse_args()
    try:
        require(args.limit >= 0, "limit must be nonnegative")
        report = analyze(args.inventory, args.allocation)
        if args.report:
            with args.report.open("x", encoding="utf-8") as out:
                json.dump(report, out, ensure_ascii=False, indent=2)
                out.write("\n")
            report["report"] = str(args.report)
        report["sample"] = report.pop("conflicts")[:args.limit]
        code = int(report["conflict_count"] > 0)
    except (OSError, csv.Error, ValueError) as exc:
        report, code = dict(error=str(exc)), 2
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
