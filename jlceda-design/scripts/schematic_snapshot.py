"""Project a supported JLCEDA file onto logical pins and the source/target identity."""
import json

from vendor.check_exports import require, unique_object


def text(value):
    return type(value) is str and value and value == value.strip()


def validate_source(source):
    require(isinstance(source, dict) and set(source) == {"version", "project", "document", "schematic", "pcb"}
            and type(source["version"]) is int and source["version"] == 1
            and all(text(source[k]) for k in ("project", "document", "schematic", "pcb")),
            "原理图快照版本或来源字段无效")


def pins(data):
    """Reject ambiguous logical pin identities, including repeated multi-unit keys."""
    require(isinstance(data, dict) and isinstance(data.get("components"), dict)
            and data["components"], "网表缺少 components 对象")
    result = {}
    for obj in data["components"].values():
        require(isinstance(obj, dict) and isinstance(obj.get("props"), dict), "缺少器件属性")
        ref = obj["props"].get("Designator")
        table = obj.get("pinInfoMap")
        require(text(ref), "器件位号缺失或有首尾空白")
        require(isinstance(table, dict) and table and "pins" not in obj,
                "仅支持明确的 pinInfoMap，请复核导出格式，不猜测 pins 的含义")
        for key, pin in table.items():
            require(isinstance(pin, dict), "无效引脚记录")
            number = pin.get("number", key)
            net = pin.get("net")
            require((type(number) is int or text(number)) and (text(net) or net == ""),
                    "脚号或网名缺失、类型异常或有首尾空白")
            pair = ref, str(number)
            require(pair not in result, "重复的位号与脚号，请核对多单元映射")
            result[pair] = net
    require(any(result.values()), "未找到已分配网络的引脚")
    return result


def project(value):
    """Drop unrelated attributes and library data. Do not turn NC into an assumed net."""
    source = dict(version=1, **{k: value[k] for k in ("project", "document", "schematic", "pcb")})
    validate_source(source)
    raw = value["netlist"]
    require(type(raw) is str, "没有取得网表文本")
    data = json.loads(raw.lstrip("\ufeff"), object_pairs_hook=unique_object)
    original = pins(data)
    if "projectId" in data:
        require(data["projectId"] == source["project"], "网表内的工程 ID 与目标不符")
    components = {}
    for (ref, number), net in sorted(original.items()):
        obj = components.setdefault(ref, dict(props=dict(Designator=ref), pinInfoMap={}))
        obj["pinInfoMap"][number] = dict(number=number, net=net)
    output = dict(jlcedaDesign=source, components=components)
    require(pins(output) == original, "精简前后引脚网络不一致")
    return output, original


def handoff(path, board, strict):
    """Read paired snapshots in one pass. Traditional .enet / CSV inputs remain supported."""
    from vendor.check_exports import pins as read_pins, read

    if path.suffix.lower() in (".json", ".enet"):
        data = json.loads(read(path), object_pairs_hook=unique_object)
        if isinstance(data, dict) and "jlcedaDesign" in data:
            source = data["jlcedaDesign"]
            validate_source(source)
            require(source["project"] == board["project"], "原理图与焊盘快照来自不同工程")
            require(source["pcb"] == board["document"], "焊盘快照并非原理图关联的 PCB")
            return pins(data), "matched"
    require(not strict, "缺少图板关联信息，请提供 eda.py enet 生成的原理图快照")
    return read_pins(path, False)[0], "unverified"
