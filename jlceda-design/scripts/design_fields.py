"""Validate explicit engineering assignments without renaming identifiers."""
from vendor.check_exports import table, require


UNRESOLVED = {"?", "-", "TBD", "TBC", "UNKNOWN", "UNASSIGNED", "<UNASSIGNED>",
              "N/A", "待核", "待定", "未知", "未分配"}


def assignments(path, header):
    data = table(path)
    fields = header.split(",")
    require(set(fields) <= set(data[0]), f"{path.name} needs {header}")
    for i, row in enumerate(data, 2):
        for key in fields:
            value = row[key]
            require(value and value.isprintable() and value.upper() not in UNRESOLVED
                    and not (key == "standard" and value.upper() in {"DEFAULT", "<DEFAULT>"}),
                    f"{path.name} row {i}: unresolved or hidden characters in {key}")
    return data
