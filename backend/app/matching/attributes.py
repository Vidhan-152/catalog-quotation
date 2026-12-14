"""Normalize order and catalog wording without blurring ratings or product types."""

import re
from dataclasses import dataclass, field
from decimal import Decimal

_CURRENT = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(ax?)(?!\w)", re.I)
_MODULES = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:modal(?:s)?|mod(?:s|ules?)?|m)\b", re.I)
_POLES = re.compile(
    r"\b(?:(4\s*(?:poles?|p)\s+tpn)\b|(spn|tpn|[1-4]p\s*\+\s*(?:n\s*\+\s*e|n|e)|[st]p\s*\+\s*n)\b|"
    r"(sp|dp|tp|fp)\b|(single|double|triple|four|[1-4])\s*[- ]?\s*poles?\b|([1-4])p\b)",
    re.I,
)
_WAYS = re.compile(r"\b(\d{1,2})\s*[- ]?ways?\b", re.I)
_CURVE = re.compile(r"\b(?:([bcdkz])[- ]*curve|curve[- ]*([bcdkz]))\b", re.I)
_IP = re.compile(r"\bip\s*([0-6x][0-9x])\b", re.I)
_VOLTAGE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)*)\s*v\b", re.I)
_SENSITIVITY = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*ma\b", re.I)
_PINS = re.compile(r"\b(\d{1,2})[- ]*pins?\b", re.I)
_GANGS = re.compile(r"\b(\d{1,2})[- ]*gangs?\b", re.I)
_RCD_TYPE = re.compile(r"\b(?:(ac|si)\s+type|type\s+(ac|si))\b", re.I)
_WORDS = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?", re.I)
_POLE_VALUES = {"sp": "1", "dp": "2", "tp": "3", "fp": "4", "single": "1", "double": "2",
                "triple": "3", "four": "4", "spn": "spn", "tpn": "tpn"}
_FINISH = re.compile(
    r"\b(?:molded\s+(?:volcanic\s+gr[ae]y|polar\s+white)|pewter\s+gr[ae]y\s+metal|"
    r"metal\s+gold\s+hairline\s+light\s+wood|pearl\s+black\s+glass|"
    r"(?:volcanic|warm|coke)\s+gr[ae]y|polar\s+white|satin\s+silver|silver\s+bronze|"
    r"aqua\s+glass|oak\s+wood|black\s+metal|sandy\s+beige|mocha\s+brown|anthracite|"
    r"red/red/red|red|blue|green|orange|pristine\s+gr[ae]y|dark\s+gr[ae]y|painted\s+white|gr[ae]y|white|"
    r"antique\s+(?:bronze|brass)|frosted\s+silver|champagne\s+mist|stainless\s+steel|"
    r"jet\s+black|dark\s+(?:bronze|wood)|light\s+wood|wine\s+gold|metal\s+gold\s+hairline)\b",
    re.I,
)
_TYPES = [
    ("afdd", r"\bafdds?\b|\barc fault detection devices?\b"),
    ("vigi block", r"\bvigi blocks?\b|\brcd add[- ]on modules?\b"),
    ("plaque", r"\b(?:functional )?plaques?\b"),
    ("surge cartridge", r"\b(?:spare|replacement) cartridges?\b"),
    ("auxiliary", r"\bauxiliar(?:y|ies)\b"),
    ("surge protection", r"\bspds?\b|\bsurge (?:protection(?: devices?)?|arresters?)\b"),
    ("distribution board", r"\b(?:distribution boards?|dbs?)\b"),
    ("usb charger", r"\busb chargers?\b"),
    ("occupancy sensor", r"\boccupancy sensors?\b"),
    ("timer", r"\btimers?\b|\btime switches?\b"),
    ("contactor", r"\bcontactors?\b"),
    ("relay", r"\brelays?\b"),
    ("mcb", r"\bmcb(?:s)?\b|\bminiature circuit breakers?\b"),
    ("rcbo", r"\brcbo(?:s)?\b"),
    ("rccb", r"\brccb(?:s)?\b|\bresidual current circuit breakers?\b"),
    ("mccb", r"\bmccb(?:s)?\b"),
    ("fan regulator", r"\bfan (?:speed )?regulators?\b"),
    ("dimmer", r"\bdimmers?\b"),
    ("tv socket", r"\btv sockets?\b"),
    ("switched socket", r"\bswitched sockets?\b|\bsockets? with switch\b"),
    ("socket", r"\bsockets?\b"),
    ("plug", r"\bplugs?\b"),
    ("box", r"\bboxes\b|\bbox\b"),
    ("plate", r"\b(?:cover |face)?plates?\b|\bcover frames?\b"),
    ("bell push", r"\bbell push\b"),
    ("motor starter", r"\bmotor starter\b"),
    ("isolator", r"\bisolators?\b"),
    ("switch", r"\bswitch(?:es)?\b"),
    ("chime", r"\bchimes?\b|\bbuzzers?\b"),
    ("thermostat", r"\bthermostats?\b"),
    ("sensor", r"\bsensors?\b"),
    ("enclosure", r"\benclosures?\b"),
]
_TYPES = [(kind, re.compile(pattern, re.I)) for kind, pattern in _TYPES]
_FILLER = {"a", "an", "the", "of", "for", "with", "in", "modular", "finish", "colour", "color"}
_CODE = re.compile(r"(?=[a-z0-9._/+*()-]{4,}\Z)(?=.*[a-z])(?=.*\d)[a-z0-9][a-z0-9._/+*()-]*", re.I)


def normalized(text: str) -> str:
    return " ".join(_WORDS.findall(text.casefold()))


def reference_token(text: str) -> str | None:
    if re.fullmatch(r"\d{4,}", text):
        return text
    if _CODE.fullmatch(text) and not re.fullmatch(r"\d+(?:\.\d+)?[a-z]{1,3}", text, re.I):
        return text
    return None


@dataclass
class Attributes:
    kind: str | None = None
    current: set[tuple[Decimal, str]] = field(default_factory=set)
    poles: set[str] = field(default_factory=set)
    modules: set[str] = field(default_factory=set)
    ways: set[str] = field(default_factory=set)
    finish: set[str] = field(default_factory=set)
    curve: set[str] = field(default_factory=set)
    ip: set[str] = field(default_factory=set)
    voltage: set[Decimal] = field(default_factory=set)
    voltage_ranges: set[tuple[Decimal, Decimal]] = field(default_factory=set)
    sensitivity: set[Decimal] = field(default_factory=set)
    pins: set[str] = field(default_factory=set)
    gangs: set[str] = field(default_factory=set)
    rcd_type: set[str] = field(default_factory=set)
    words: set[str] = field(default_factory=set)


def _pole_values(text: str) -> set[str]:
    values = {"".join(groups).lower() for groups in _POLES.findall(text)}
    neutral = {"1p+n": "spn", "sp+n": "spn", "3p+n": "tpn", "tp+n": "tpn"}
    return {"tpn" if re.fullmatch(r"4\s*(?:poles?|p)\s+tpn", value)
            else _POLE_VALUES.get(value, neutral.get(re.sub(r"\s+", "", value), value))
            for value in values}


def attributes(text: str, specs: dict | None = None, *, fallback_kind: str = "") -> Attributes:
    kind = next((kind for kind, pattern in _TYPES if pattern.search(text)), None)
    if kind is None and fallback_kind:
        kind = next((kind for kind, pattern in _TYPES if pattern.search(fallback_kind)), None)
    parsed = Attributes(kind=kind)
    parsed.current = {(Decimal(value), unit.casefold()) for value, unit in _CURRENT.findall(text)}
    parsed.poles = _pole_values(text)
    parsed.modules = {format(Decimal(value).normalize(), "f") for value in _MODULES.findall(text)}
    parsed.ways = set(_WAYS.findall(text))
    parsed.finish = {normalized(value).replace("gray", "grey") for value in _FINISH.findall(text)}
    parsed.curve = {"".join(match).lower() for match in _CURVE.findall(text)}
    parsed.ip = {value.lower() for value in _IP.findall(text)}
    parsed.voltage = {Decimal(value.strip()) for ratings in _VOLTAGE.findall(text) for value in ratings.split("/")}
    parsed.sensitivity = {Decimal(value) for value in _SENSITIVITY.findall(text)}
    parsed.rcd_type = {"".join(parts).upper() for parts in _RCD_TYPE.findall(text)}
    parsed.pins = set(_PINS.findall(text))
    parsed.gangs = set(_GANGS.findall(text))
    for key, raw in (specs or {}).items():
        value = str(raw).strip()
        key = normalized(key)
        if key in {"current", "current rating", "rated current", "rating a", "amps", "ampere", "current a", "in rated current a", "rated current a"}:
            amps = _CURRENT.findall(value)
            if not amps and re.fullmatch(r"\d+(?:\.\d+)?", value):
                amps = [(value, "a")]
            parsed.current.update((Decimal(number), unit.casefold()) for number, unit in amps)
        elif key in {"pole", "poles", "number of poles", "no of poles", "poles description", "pole description", "column group"}:
            if normalized(value) in _POLE_VALUES or value in {"1", "2", "3", "4"}:
                parsed.poles.add(_POLE_VALUES.get(normalized(value), value))
            if key != "column group" or _POLES.fullmatch(value):
                parsed.poles.update(_pole_values(value))
        elif key in {"modules", "module", "module count", "size modules", "no of modules"}:
            if re.fullmatch(r"\d+(?:\.\d+)?", value):
                parsed.modules = {format(Decimal(value).normalize(), "f")}
            else:
                parsed.modules.update(format(Decimal(count).normalize(), "f") for count in _MODULES.findall(value))
        elif key in {"ways", "way", "number of ways"}:
            parsed.ways.update(_WAYS.findall(value) or ([value] if value.isdecimal() else []))
        elif key in {"pins", "pin", "no of pins", "number of pins"}:
            parsed.pins.update(_PINS.findall(value) or ([value] if value.isdecimal() else []))
        elif key in {"gangs", "gang", "no of gangs", "number of gangs"}:
            parsed.gangs.update(_GANGS.findall(value) or ([value] if value.isdecimal() else []))
        if key == "rcd type":
            if value.upper() in {"AC", "SI"}:
                parsed.rcd_type.add(value.upper())
            parsed.rcd_type.update("".join(parts).upper() for parts in _RCD_TYPE.findall(value))
        if key == "column group" and _FINISH.fullmatch(value):
            parsed.finish.add(normalized(value).replace("gray", "grey"))
        elif key in {"finish", "color", "colour"} and value:
            parsed.finish = {normalized(value).replace("gray", "grey")}
        elif key in {"curve", "trip curve", "tripping curve"}:
            parsed.curve.update("".join(match).lower() for match in _CURVE.findall(value))
            if re.fullmatch(r"[bcdkz]", value, re.I):
                parsed.curve.add(value.lower())
        elif key in {"ip", "ip rating", "ip protection"}:
            parsed.ip.update(code.lower() for code in _IP.findall(value))
            if re.fullmatch(r"[0-6x][0-9x]", value, re.I):
                parsed.ip.add(value.lower())
        elif key in {"voltage", "voltage v", "rated voltage", "ue operational voltage v"}:
            parsed.voltage.update(Decimal(n.strip()) for ratings in _VOLTAGE.findall(value)
                                  for n in ratings.split("/"))
            if re.fullmatch(r"\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)*", value):
                parsed.voltage.update(Decimal(n.strip()) for n in value.split("/"))
            if bounds := re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:\.{2,3}|[–-])\s*(\d+(?:\.\d+)?)", value):
                lower, upper = (Decimal(n) for n in bounds.groups())
                if lower <= upper:
                    parsed.voltage_ranges.add((lower, upper))
        elif key in {"earth leakage sensitivity ma", "sensitivity", "sensitivity ma"}:
            parsed.sensitivity.update(Decimal(n) for n in _SENSITIVITY.findall(value))
            if re.fullmatch(r"\d+(?:\.\d+)?", value):
                parsed.sensitivity.add(Decimal(value))
    parsed.words = set(normalized(text).split())
    parsed.words.update(word for finish in parsed.finish for word in finish.split())
    return parsed


def description_words(text: str, kind: str | None) -> set[str]:
    for pattern in (_CURRENT, _POLES, _MODULES, _WAYS, _FINISH, _CURVE, _IP, _VOLTAGE, _SENSITIVITY, _PINS, _GANGS, _RCD_TYPE):
        text = pattern.sub(" ", text)
    for label, pattern in _TYPES:
        if label == kind:
            text = pattern.sub(" ", text)
            break
    return set(normalized(text).split()) - _FILLER


_ORDER_SPEC_PATTERNS = (
    ("Current", _CURRENT), ("Poles", _POLES), ("Modules", _MODULES), ("Ways", _WAYS), ("Finish", _FINISH),
    ("Curve", _CURVE), ("IP rating", _IP), ("Voltage", _VOLTAGE), ("Sensitivity", _SENSITIVITY),
    ("Pins", _PINS), ("Gangs", _GANGS), ("RCD type", _RCD_TYPE),
)


def order_spec_matches(text: str):
    """Yield verbatim parameter matches with their position in the order."""
    for key, pattern in _ORDER_SPEC_PATTERNS:
        for match in pattern.finditer(text):
            yield key, match


def order_specs(text: str) -> dict[str, str]:
    specs = {}
    for key, match in order_spec_matches(text):
        specs.setdefault(key, match.group())
    return specs


# Each spec has its own index so users can enter the parameters in any order.
FILTERS = {
    "current": "current rating",
    "poles": "pole count",
    "modules": "module count",
    "ways": "switch ways",
    "finish": "finish",
    "curve": "trip curve",
    "ip": "IP rating",
    "voltage": "voltage",
    "sensitivity": "earth-leakage sensitivity",
    "pins": "pin count",
    "gangs": "gang count",
    "rcd_type": "RCD type",
}


def indexed_values(fields: Attributes, key: str) -> set:
    values = getattr(fields, key)
    if key == "current" and fields.kind == "switch":
        return values | {(value, "a") for value, unit in values if unit == "ax"}
    if key == "finish":
        return values | {shade for shade in ("grey", "white")
                         if any(value.endswith(" " + shade) for value in values)}
    return values


def matches_parameter(fields: Attributes, key: str, requested: set) -> bool:
    found = indexed_values(fields, key)
    if key == "voltage":
        return all(value in found or any(low <= value <= high for low, high in fields.voltage_ranges)
                   for value in requested)
    if key == "current":
        return requested <= found
    return not requested.isdisjoint(found)
