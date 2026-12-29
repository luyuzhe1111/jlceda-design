"""Validate a component pad snapshot without merging repeated pad numbers."""
from collections import defaultdict


def group(data):
    def text(x):
        return isinstance(x, str) and x and x == x.strip()

    def fields(row, names):
        if not isinstance(row, dict) or set(row) != set(names.split()):
            raise ValueError("焊盘快照字段应为 " + names)

    fields(data, "version kind project document components padCount")
    if (data["kind"] != "pads" or type(data["version"]) is not int or data["version"] != 1
            or not text(data["project"]) or not text(data["document"])):
        raise ValueError("快照类型、版本或工程身份异常")
    if not isinstance(data["components"], list) or not data["components"]:
        raise ValueError("没有器件可核对")
    refs, ids, grouped = set(), set(), defaultdict(list)
    for item in data["components"]:
        fields(item, "id ref pads")
        ref, uid = item["ref"], item["id"]
        if not text(ref) or not text(uid) or ref in refs or uid in ids:
            raise ValueError("器件位号或图元 ID 缺失、重复或格式异常")
        refs.add(ref)
        ids.add(uid)
        if not isinstance(item["pads"], list) or not item["pads"]:
            raise ValueError(f"{ref} 没有可核对的焊盘")
        seen = set()
        for pad in item["pads"]:
            fields(pad, "id pin net")
            pid, pin, net = pad["id"], pad["pin"], pad["net"]
            if not text(pid) or pid in seen or not text(pin) or (net != "" and not text(net)):
                raise ValueError(f"{ref} 焊盘编号、网络或器件内图元 ID 异常")
            seen.add(pid)
            grouped[ref, pin].append(pad)
    if type(data["padCount"]) is not int or sum(map(len, grouped.values())) != data["padCount"]:
        raise ValueError("实体焊盘总数与明细不一致")
    return grouped
