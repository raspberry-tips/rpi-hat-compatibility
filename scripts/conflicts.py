"""Rule-based conflict check between board variants.

    python conflicts.py data/raw [pairs.json]

Internal severity codes are German: "konflikt" = conflict, "warnung" = warning,
"unklar" = unclear. The CSV files in data/ use the English terms.

Severities: "konflikt" (does not work together as stated), "warnung" (works only with
changes: jumper, other slot, optional feature off), "unklar" (a fact that matters is not
stated by the manufacturer). Missing facts are never treated as "no conflict".
"""
import itertools
import re
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from pinmap import normalise  # noqa: E402

BUS_PINS = {"i2c1": {2, 3}, "i2c0-id": {0, 1}, "spi0": {9, 10, 11}, "spi1": {19, 20, 21},
            "i2s": {18, 19, 20, 21}, "uart0": {14, 15}}
CS_PINS = {"spi0": {"CE0": 8, "CE1": 7}, "spi1": {"CE0": 18, "CE1": 17, "CE2": 16}}
SOFT = {"optional", "configurable"}
POWER = {"power-5v", "power-3v3", "ground"}


def norm_addr(a: str) -> str:
    a = a.strip().lower()
    try:
        return hex(int(a, 16))
    except ValueError:
        return a


# Which topics the manufacturer sources mention at all is precomputed per variant in the
# field "source_mentions" (the source texts themselves are not redistributed).
KEYWORDS = {"pcie": r"pcie|pci express|pci-e|m\.2|nvme|hailo|\bssd\b",
            "fan": r"\bfan\b|lüfter|cooler",
            "poe": r"\bpoe\b|power over ethernet"}
# only exclusive interfaces; shared buses (SPI, I2C) have their own CS/address rules
BUS_HINTS = {"i2s": (r"\bi2s\b|\bdac\b|\bcodec\b|\bamplifier\b", "I²S (Audio)"),
             "uart0": (r"\buart\b|\bgps\b|\bttys0\b|\brs485\b|\brs232\b|\bttyama", "die serielle Schnittstelle (UART)")}
def flag(board_id, v, key, field):
    """yes/no/unknown, or 'not-mentioned' when the sources never touch the topic."""
    val = v[field]["value"]
    if val == "unknown" and not v["source_mentions"][key]:
        return "not-mentioned"
    return val


def norm_cs(t):
    """Normalise a stated chip select to CE0/CE1/CE2/NONE/GPIOn; keep other text upper-cased."""
    u = t.upper()
    if re.search(r"\bNONE\b|NO CHIP SELECT|NOT CONNECTED|UNCONNECTED", u):
        return "NONE"
    m = re.search(r"\bC[ES]\s?([0-2])\b|SPI\d?[-_ ]?CE([0-2])", u)
    if m:
        return "CE" + (m.group(1) or m.group(2))
    m = re.search(r"GPIO\s?(\d+)|BCM\s?(\d+)", u)
    if m:
        g = int(m.group(1) or m.group(2))
        return {8: "CE0", 7: "CE1", 18: "CE0", 17: "CE1", 16: "CE2"}.get(g, f"GPIO{g}") if g in (7, 8) else f"GPIO{g}"
    return u.strip()


def pi_model(v):
    """'old' if the manufacturer names only Pi models before the Pi 5, '5' if it names the Pi 5, else 'any'."""
    txt = " ".join(m["model"] for m in v["compatible_pi_models"]).lower()
    if not txt or re.search(r"40.?pin|all |any |later|newer|series|und neuer", txt):
        return "any"
    if re.search(r"\b5\b|pi ?5|cm5", txt):
        return "5only" if not re.search(r"\b[234]\b|pi ?[234]|zero|3b|4b", txt) else "5"
    if re.search(r"\b[234]\b|pi ?[234]|zero|3b|4b", txt):
        return "old"
    return "any"


def resources(board_id, board, v):
    pins = {}
    for p in v["header_pins"]:
        n = normalise(p)
        if n["bcm_gpio"] >= 0 and n["function"] not in POWER:
            pins.setdefault(n["bcm_gpio"], []).append((n["function"], n["usage"], n.get("quote", "")))
    buses = {}
    for b in v["buses_used"]:
        buses.setdefault(b["bus"], []).append(b)
    # pins named only via bus count as used by that bus
    for bus, lst in buses.items():
        usage = "always" if any(b["usage"] in ("always", "unknown") for b in lst) else "optional"
        fn = bus.split("-")[0].rstrip("01")
        for g in BUS_PINS.get(bus, ()):
            pins.setdefault(g, []).append((fn, usage, lst[0].get("quote", "")))
        for b in lst:
            cs = CS_PINS.get(bus, {}).get(b["chip_select"].upper().strip())
            if cs is not None:
                pins.setdefault(cs, []).append(("spi-cs", b["usage"], b.get("quote", "")))
    # chip select stated only as a pin (GPIO8 = CE0, GPIO7 = CE1): fill it into the SPI0 bus entry
    if "spi0" in buses or any(u[0] == "spi" for g in (9, 10, 11) for u in pins.get(g, [])):
        css = [c for g, c in ((8, "CE0"), (7, "CE1")) if any(u[0] in ("spi", "spi-cs") for u in pins.get(g, []))]
        lst = buses.setdefault("spi0", [])
        if css and not any(e.get("chip_select") for e in lst):
            usage = "always" if any(u[1] == "always" for g in (7, 8) for u in pins.get(g, [])) else "optional"
            for c in css:
                lst.append({"bus": "spi0", "chip_select": c, "usage": usage, "note": "derived from stated pins", "quote": ""})
    for g, uses in pins.items():
        fns = {u[0] for u in uses}
        if fns & {"i2c"}:
            buses.setdefault("i2c1" if g in (2, 3) else "i2c-other", [])
        if fns & {"i2s"}:
            buses.setdefault("i2s", [])
        if fns & {"uart"} and g in (14, 15):
            buses.setdefault("uart0", [])
        if fns & {"spi"} and g in (9, 10, 11):
            buses.setdefault("spi0", [])
    # HAT spec: a HAT/HAT+/pHAT mounts on the 40-pin header; derive the position from the stated form factor
    mount, mount_derived = v["mount_position"]["value"], False
    if mount == "unknown":
        derived = {"HAT": "on-top", "HAT+": "on-top", "pHAT": "on-top", "bottom-board": "below-pi",
                   "case-with-boards": "inside-case"}.get(v["form_factor"]["value"])
        if derived:
            mount, mount_derived = derived, True
    return {
        "key": f"{board_id}#{v['variant_name']}", "board": board["board_name"], "variant": v["variant_name"],
        "pins": pins, "buses": buses,
        "i2c": {norm_addr(d["address"]): d for d in v["i2c_devices"]},
        "pcie": flag(board_id, v, "pcie", "uses_pcie_ffc"), "fan": flag(board_id, v, "fan", "uses_fan_connector"),
        "poe": flag(board_id, v, "poe", "uses_poe_header"), "powers": v["powers_the_pi"]["value"],
        "pi": pi_model(v),
        # board that takes power from the 40-pin header via a cable (e.g. DSI displays)
        "dsi": any(c.get("connector") == "dsi" for c in v["other_connectors_used"]),
        "dsi_access": v.get("dsi_access", {}).get("value", "unknown"),
        "header_power": any(p["function"] in ("power-5v", "power-3v3") for p in v["header_pins"]),
        # a case that only gives access to the GPIO pins is not proof that a HAT can be plugged on
        "case_access": mount == "inside-case" and v["gpio_passthrough"]["value"] == "yes"
        and not v["gpio_passthrough"]["passthrough_mentions_hat"],
        "mount": mount, "mount_derived": mount_derived, "passthrough": v["gpio_passthrough"]["value"],
        "eeprom": v["hat_eeprom"]["value"],
        "hatclass": v["hat_plus_class"]["value"] if v["hat_plus_class"]["value"] not in ("unknown", "none")
        else ("legacy-hat" if v["form_factor"]["value"] in ("HAT", "pHAT") else v["hat_plus_class"]["value"]),
        "bus_hint": {bus: label for bus, (rx, label) in BUS_HINTS.items()
                     if bus not in buses and v["source_mentions"][bus]},
        # board sits on / connects to the 40-pin header but the sources say nothing about its pins
        "header_unknown": mount in ("on-top", "inside-case", "unknown")
                          and v.get("no_gpio_signals", {}).get("value") != "yes"
        and not any(p["function"] not in POWER for p in v["header_pins"]),
    }


FN_DE = {"i2c": "I²C", "spi": "SPI", "spi-cs": "SPI-Chip-Select", "i2s": "I²S", "uart": "UART", "pwm": "PWM",
         "gpio-output": "GPIO-Ausgang", "gpio-input": "GPIO-Eingang", "gpio": "GPIO", "id-eeprom": "ID-EEPROM",
         "one-wire": "1-Wire", "other": "sonstige Funktion"}


def fnames(fs):
    return "/".join(FN_DE.get(f, f) for f in sorted(fs))


CONN = {"de": {"pcie": "den PCIe-Anschluss (FFC) des Pi 5", "fan": "den Lüfteranschluss des Pi 5", "poe": "den PoE-Header des Pi 5"},
        "en": {"pcie": "the Pi 5 PCIe connector (FFC)", "fan": "the Pi 5 fan header", "poe": "the Pi 5 PoE header"}}
BUSN = {"de": {"i2s": "die I²S-Audioschnittstelle", "uart0": "die serielle Schnittstelle an GPIO14/15"},
        "en": {"i2s": "the I²S audio interface", "uart0": "the serial port on GPIO14/15"}}
FN_EN = {"i2c": "I²C", "spi": "SPI", "spi-cs": "SPI chip select", "i2s": "I²S", "uart": "UART", "pwm": "PWM",
         "gpio-output": "GPIO output", "gpio-input": "GPIO input", "gpio": "GPIO", "id-eeprom": "ID EEPROM",
         "one-wire": "1-Wire", "other": "other function"}
MSG = {
 "de": {"conn_both": "Beide Boards brauchen {conn}, den es nur einmal gibt.",
        "conn_unk": "{x}: Ob das Board {conn} nutzt, gibt der Hersteller nicht an.",
        "bus_unk": "{x}: Ob das Board {bus} nutzt, gibt der Hersteller nicht an; {y} braucht sie.",
        "gpio_unk": "{x}: Der Hersteller gibt nicht an, welche GPIO-Pins das Board belegt.",
        "power_both": "Beide Boards versorgen den Pi mit Strom.",
        "bus_both": "Beide Boards nutzen {bus}; daran kann nur ein Board hängen.",
        "bus_both_opt": "Beide Boards können {bus} nutzen, bei einem Board aber nur optional.",
        "cs_same_opt": "Beide Boards können {bus} mit demselben Chip-Select nutzen ({cs}), bei einem Board nur optional oder umstellbar.",
        "cs_same": "Beide Boards nutzen {bus} mit demselben Chip-Select ({cs}).",
        "cs_unk": "Beide Boards nutzen {bus}; der Chip-Select ist nicht bei beiden angegeben.",
        "i2c_same": "Gleiche I²C-Adresse auf beiden Boards: {addr}.",
        "i2c_unk": "Beide Boards nutzen den I²C-Bus; die Adressen sind nicht bei beiden angegeben.",
        "gpio_both": "GPIO{g} wird von beiden belegt ({fa} bzw. {fb}).",
        "gpio_opt": "GPIO{g} wird von beiden belegt ({fa} bzw. {fb}); bei {x} nur optional oder umsteckbar.",
        "below_both": "Beide Boards werden unter den Pi montiert.",
        "stack_no": "Beide Boards sitzen auf der Stiftleiste, keins führt die Pins nach oben durch.",
        "stack_unk": "Beide Boards sitzen auf der Stiftleiste; ob eins die Pins nach oben durchführt, gibt der Hersteller nicht an.",
        "stack_ext": "{x} führt die Pins nicht von Haus aus durch; laut Hersteller lässt sich mit einer längeren Durchgangs-Stiftleiste (Stacking-Header) ein zweites Board aufstecken.",
        "mount_unk": "{x}: Wo das Board montiert wird (oben oder unter dem Pi), gibt der Hersteller nicht an.",
        "hat_std": "Beide sind Standard-HATs mit ID-EEPROM; laut HAT+-Spezifikation ist davon nur einer pro Pi vorgesehen. Ob sie trotzdem zusammen laufen, hängt von den Boards ab; die automatische Erkennung beim Start kann scheitern.",
        "hat_cls_unk": "Beide Boards haben ein ID-EEPROM, die HAT+-Klasse ist nicht bei beiden angegeben.",
        "eeprom_unk": "{x}: Ob ein HAT-EEPROM verbaut ist, gibt der Hersteller nicht an.",
        "pi_model": "{x} ist laut Hersteller für ältere Pi-Modelle gebaut, {y} braucht einen Raspberry Pi 5.",
        "pi_model_unk": "{x}: Der Hersteller nennt nur ältere Pi-Modelle; {y} braucht einen Raspberry Pi 5. Ob {x} am Pi 5 läuft, ist nicht angegeben.",
        "case_cable": "{x}: Ob sich {y} bei eingebautem Pi per Kabel anschließen lässt (DSI, GPIO), gibt der Hersteller nicht an.",
        "power_pins_both": "Beide Boards holen sich 5 V per Kabel von der Stiftleiste; der Pi hat dort nur zwei 5-V-Pins, und je nach Stecker verdeckt einer den zweiten.",
        "id_pins": "{x} nutzt GPIO 0/1 als Signalleitungen; dort erwartet der Pi das ID-EEPROM von {y}.",
        "case_below": "{x}: Ob {y} bei eingebautem Pi noch unter den Pi passt, gibt der Hersteller nicht an.",
        "case_unk": "{x}: Ob sich im Gehäuse ein HAT auf die Stiftleiste stecken lässt, gibt der Hersteller nicht an.",
        "cable_power_no": "{x} bekommt Strom per Kabel von der Stiftleiste; {y} deckt die Stiftleiste ohne Durchführung ab. Das Kabel lässt sich nur mit Adapter oder Stacking-Header anschließen.",
        "cable_power_unk": "{x} bekommt Strom per Kabel von der Stiftleiste; ob {y} die Pins dafür frei lässt oder durchführt, gibt der Hersteller nicht an.",
        "case_no": "{x}: Im Gehäuse lässt sich laut Hersteller kein HAT auf die Stiftleiste stecken.",
        "case_both": "Beides sind Gehäuse mit eigener Elektronik; ein Pi passt nur in eins davon.",
        "case_access": "{x}: Die GPIO-Pins sind am Gehäuse zugänglich; ob sich ein HAT direkt aufstecken lässt, gibt der Hersteller nicht an."},
 "en": {"conn_both": "Both boards need {conn}, and there is only one.",
        "conn_unk": "{x}: the manufacturer doesn't say whether the board uses {conn}.",
        "bus_unk": "{x}: the manufacturer doesn't say whether the board uses {bus}; {y} needs it.",
        "gpio_unk": "{x}: the manufacturer doesn't say which GPIO pins the board uses.",
        "power_both": "Both boards supply power to the Pi.",
        "bus_both": "Both boards use {bus}, and only one board can.",
        "bus_both_opt": "Both boards can use {bus}, but on one of them it's optional.",
        "cs_same_opt": "Both boards can use {bus} with the same chip select ({cs}); on one of them it's optional or can be changed.",
        "cs_same": "Both boards use {bus} with the same chip select ({cs}).",
        "cs_unk": "Both boards use {bus}, but the chip select isn't stated for both.",
        "i2c_same": "Same I²C address on both boards: {addr}.",
        "i2c_unk": "Both boards use the I²C bus, but the addresses aren't stated for both.",
        "gpio_both": "Both boards use GPIO{g} ({fa} and {fb}).",
        "gpio_opt": "Both boards use GPIO{g} ({fa} and {fb}); on {x} it's optional or can be moved.",
        "below_both": "Both boards mount underneath the Pi.",
        "stack_no": "Both boards sit on the GPIO header and neither passes the pins through.",
        "stack_unk": "Both boards sit on the GPIO header, and the manufacturers don't say whether either passes the pins through.",
        "stack_ext": "{x} doesn't pass the pins through as shipped, but the manufacturer says a second board can go on top with a longer pass-through header.",
        "mount_unk": "{x}: the manufacturer doesn't say where the board mounts (on top or under the Pi).",
        "hat_std": "Both are standard HATs with an ID EEPROM; the HAT+ specification allows only one per Pi. Whether they still work together depends on the boards; auto-detection at boot may fail.",
        "hat_cls_unk": "Both boards have an ID EEPROM, but the HAT+ class isn't stated for both.",
        "eeprom_unk": "{x}: the manufacturer doesn't say whether there's a HAT EEPROM.",
        "pi_model": "According to the manufacturer, {x} is built for older Pi models, while {y} needs a Raspberry Pi 5.",
        "pi_model_unk": "{x}: the manufacturer only lists older Pi models, and {y} needs a Raspberry Pi 5. Whether {x} works on a Pi 5 isn't stated.",
        "case_cable": "{x}: the manufacturer doesn't say whether {y} can be connected by cable (DSI, GPIO) with the Pi inside.",
        "power_pins_both": "Both boards take 5V from the GPIO header by cable; the Pi only has two 5V pins there, and depending on the plugs, one can block the other.",
        "id_pins": "{x} uses GPIO 0/1 as signal lines, where the Pi expects {y}'s ID EEPROM.",
        "case_below": "{x}: the manufacturer doesn't say whether {y} still fits under the Pi inside the case.",
        "case_unk": "{x}: the manufacturer doesn't say whether a HAT can be plugged onto the header inside the case.",
        "cable_power_no": "{x} takes power from the GPIO header by cable, and {y} covers the header without passing it through. The cable only fits with an adapter or a stacking header.",
        "cable_power_unk": "{x} takes power from the GPIO header by cable; the manufacturer doesn't say whether {y} leaves those pins free or passes them through.",
        "case_no": "{x}: according to the manufacturer, no HAT can be plugged onto the header inside the case.",
        "case_both": "Both are cases with their own electronics; a Pi only fits in one of them.",
        "case_access": "{x}: the GPIO pins are accessible on the case, but the manufacturer doesn't say whether a HAT can be plugged straight on."}}


def render(tpl, p, name_a, name_b, lang):
    q = dict(p)
    for k in ("x", "y"):
        if k in q:
            q[k] = name_a if q[k] == "a" else name_b
    if "conn" in q:
        q["conn"] = CONN[lang][q["conn"]]
    if "bus" in q and q["bus"] in BUSN[lang]:
        q["bus"] = BUSN[lang][q["bus"]]
    for k in ("fa", "fb"):
        if k in q:
            tab = FN_DE if lang == "de" else FN_EN
            q[k] = "/".join(tab.get(f, f) for f in q[k].split("/"))
    return tpl.format(**q)


def gpio_label(fn, g):
    return f"GPIO{g} ({fn})"


def check(a, b):
    out = []

    def add(sev, rule, key, **p):
        out.append({"severity": sev, "rule": rule, "key": key, "p": p,
                    "text": render(MSG["en"][key], p, a["board"], b["board"], "en")})

    side = lambda x: "a" if x is a else "b"  # noqa: E731
    for flag in ("pcie", "fan", "poe"):
        if a[flag] == "yes" and b[flag] == "yes":
            add("konflikt", flag, "conn_both", conn=flag)
        elif {a[flag], b[flag]} == {"yes", "unknown"}:
            other = b if a[flag] == "yes" else a
            add("unklar", flag, "conn_unk", conn=flag, x=side(other))
    # one board surely uses a bus, the other's sources touch the topic but do not say
    for x, y in ((a, b), (b, a)):
        for bus in y["bus_hint"]:
            if bus in x["buses"] and any(e["usage"] not in SOFT for e in x["buses"][bus] or [{"usage": "always"}]):
                add("unklar", f"bus-{bus}", "bus_unk", bus=bus, x=side(y), y=side(x))
    # GPIO data missing entirely on one side (only relevant if the other board uses GPIO signals)
    for x, y in ((a, b), (b, a)):
        if not x["pins"] and not x["buses"] and x["header_unknown"] and set(y["pins"]) - {0, 1}:
            add("unklar", "gpio-missing", "gpio_unk", x=side(x))
    if a["powers"] == "yes" and b["powers"] == "yes":
        add("warnung", "power", "power_both")

    def soft(x, bus):
        lst = x["buses"].get(bus, [])
        return bool(lst) and all(e["usage"] in SOFT for e in lst)

    for bus, rule in (("i2s", "i2s"), ("uart0", "uart")):
        if bus in a["buses"] and bus in b["buses"]:
            if soft(a, bus) or soft(b, bus):
                add("warnung", rule, "bus_both_opt", bus=bus)
            else:
                add("konflikt", rule, "bus_both", bus=bus)
    for bus in ("spi0", "spi1"):
        if bus in a["buses"] and bus in b["buses"]:
            ca_all = {norm_cs(x["chip_select"]) for x in a["buses"][bus] if x["chip_select"]}
            cb_all = {norm_cs(x["chip_select"]) for x in b["buses"][bus] if x["chip_select"]}
            ca, cb = ca_all - {"NONE"}, cb_all - {"NONE"}  # "NONE": board uses no chip select line
            if ("NONE" in ca_all or "NONE" in cb_all) and not (ca & cb):
                continue
            cs = ", ".join(sorted(ca & cb))
            if ca & cb and (soft(a, bus) or soft(b, bus)):
                add("warnung", "spi-cs", "cs_same_opt", bus=bus.upper(), cs=cs)
            elif ca & cb:
                add("konflikt", "spi-cs", "cs_same", bus=bus.upper(), cs=cs)
            elif not ca or not cb:
                add("unklar", "spi-cs", "cs_unk", bus=bus.upper())
    if "i2c1" in a["buses"] and "i2c1" in b["buses"]:
        shared = set(a["i2c"]) & set(b["i2c"])
        if shared:
            add("konflikt", "i2c-addr", "i2c_same", addr=", ".join(sorted(shared)))
        elif not a["i2c"] or not b["i2c"]:
            add("unklar", "i2c-addr", "i2c_unk")
    bus_fns = {"i2c", "spi", "i2s", "uart"}
    for g in sorted(set(a["pins"]) & set(b["pins"]) - {0, 1}):  # ID pins: HAT-EEPROM rule below
        ua, ub = a["pins"][g], b["pins"][g]
        fa = {"spi" if u[0] == "spi-cs" else u[0] for u in ua}
        fb = {"spi" if u[0] == "spi-cs" else u[0] for u in ub}
        if (fa | fb) <= bus_fns and fa == fb and "i2s" not in fa and "uart" not in fa:
            continue  # shared bus line, handled by bus rules above
        if fa & {"i2s", "uart"} and fa == fb:
            continue
        sa, sb = all(u[1] in SOFT for u in ua), all(u[1] in SOFT for u in ub)
        if sa or sb:
            add("warnung", "gpio", "gpio_opt", g=g, fa="/".join(sorted(fa)), fb="/".join(sorted(fb)), x="a" if sa else "b")
        else:
            add("konflikt", "gpio", "gpio_both", g=g, fa="/".join(sorted(fa)), fb="/".join(sorted(fb)))
    if a["mount"] == "below-pi" and b["mount"] == "below-pi":
        add("konflikt", "mount", "below_both")
    if a["mount"] == "inside-case" and b["mount"] == "inside-case":
        add("konflikt", "case", "case_both")
    for x, y in ((a, b), (b, a)):
        needs5 = y["pi"] == "5only" or y["pcie"] == "yes"
        if x["pi"] == "old" and needs5:
            if x["mount"] == "inside-case":
                add("konflikt", "pi-model", "pi_model", x=side(x), y=side(y))
            else:
                add("unklar", "pi-model", "pi_model_unk", x=side(x), y=side(y))
            break
    top = ("on-top", "inside-case")
    one_case = (a["mount"] == "inside-case") != (b["mount"] == "inside-case")
    other_mount = (b if a["mount"] == "inside-case" else a)["mount"] if one_case else None
    case_pair = one_case and other_mount in ("on-top", "unknown")
    if a["mount"] == b["mount"] == "cable-connected" and a["header_power"] and b["header_power"]:
        add("warnung", "cable-power", "power_pins_both")
    for x, y in ((a, b), (b, a)):
        if x["mount"] == "cable-connected" and x["header_power"] and y["mount"] in ("on-top", "unknown") and y["passthrough"] != "yes":
            if y["passthrough"] in ("no", "extender"):
                add("warnung", "cable-power", "cable_power_no", x=side(x), y=side(y))
            else:
                add("unklar", "cable-power", "cable_power_unk", x=side(x), y=side(y))
    if one_case and other_mount == "below-pi":
        case = a if a["mount"] == "inside-case" else b
        add("unklar", "stack", "case_below", x=side(case), y=side(b if case is a else a))
    if one_case and other_mount == "cable-connected":
        case = a if a["mount"] == "inside-case" else b
        cab = b if case is a else a
        # GPIO-only cable (jumper wires) into a case whose GPIO pins are reachable: nothing to check
        gpio_ok = case["passthrough"] == "yes" or not (cab["header_power"] or cab["pins"])
        dsi_ok = not cab["dsi"] or case["dsi_access"] == "yes"
        if not (dsi_ok and gpio_ok and cab["pcie"] != "yes"):
            add("unklar", "stack", "case_cable", x=side(case), y=side(cab))
    if case_pair:
        case = a if a["mount"] == "inside-case" else b
        if case["passthrough"] == "no":
            add("konflikt", "stack", "case_no", x=side(case))
        elif case["case_access"]:
            add("unklar", "stack", "case_access", x=side(case))
        elif case["passthrough"] != "yes":
            add("unklar", "stack", "case_unk", x=side(case))
    elif a["mount"] in top and b["mount"] in top:
        pa = a["passthrough"] == "yes" and not a["case_access"]
        pb = b["passthrough"] == "yes" and not b["case_access"]
        ext = a if a["passthrough"] == "extender" else b if b["passthrough"] == "extender" else None
        if not pa and not pb and ext is not None:
            add("warnung", "stack", "stack_ext", x=side(ext))
        elif a["passthrough"] == "no" and b["passthrough"] == "no":
            add("konflikt", "stack", "stack_no")
        elif not pa and not pb:
            case = a if a["case_access"] else b if b["case_access"] else None
            if case is not None:
                add("unklar", "stack", "case_access", x=side(case))
            else:
                add("unklar", "stack", "stack_unk")
    if "unknown" in (a["mount"], b["mount"]) and "cable-connected" not in (a["mount"], b["mount"]) \
            and not (a["mount"] in top and b["mount"] in top):
        unk = a if a["mount"] == "unknown" else b
        oth = b if unk is a else a
        # matters only if the other board also takes the header without pass-through, sits below, or is unknown too
        if (oth["mount"] in top and oth["passthrough"] != "yes") or oth["mount"] in ("below-pi", "unknown"):
            add("unklar", "mount", "mount_unk", x=side(unk))
    for x, y in ((a, b), (b, a)):
        if any(u[0] not in ("id-eeprom", "i2c") for g in (0, 1) for u in x["pins"].get(g, [])) and y["eeprom"] == "yes":
            add("konflikt", "id-pins", "id_pins", x=side(x), y=side(y))
    std = ("standard", "legacy-hat")
    if a["eeprom"] == "yes" and b["eeprom"] == "yes" and a["hatclass"] in std and b["hatclass"] in std:
        add("warnung", "hat-class", "hat_std")
    elif a["eeprom"] == "yes" and b["eeprom"] == "yes" and not ({a["hatclass"], b["hatclass"]} & {"stackable", "power"}):
        add("unklar", "hat-class", "hat_cls_unk")
    elif "unknown" in (a["eeprom"], b["eeprom"]) and "yes" in (a["eeprom"], b["eeprom"]) \
            and "cable-connected" not in (a["mount"], b["mount"]):
        x = a if a["eeprom"] == "unknown" else b
        add("unklar", "hat-class", "eeprom_unk", x=side(x))
    return out


def main():
    data_dir = Path(sys.argv[1])
    res = []
    for f in sorted(data_dir.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for v in d["variants"]:
            res.append(resources(f.stem, d, v))
    pairs = {}
    for a, b in itertools.combinations(res, 2):
        if a["key"].split("#")[0] == b["key"].split("#")[0]:
            continue
        found = check(a, b)
        pairs[f"{a['key']}|{b['key']}"] = found
    sev = {"konflikt": 0, "warnung": 0, "unklar": 0}
    clean = 0
    for k, lst in pairs.items():
        if not lst:
            clean += 1
        worst = {x["severity"] for x in lst}
        for s in sev:
            if s in worst:
                sev[s] += 1
                break
    print(f"{len(res)} variants, {len(pairs)} pairs; worst finding per pair: {sev}; no finding: {clean}")
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(pairs, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
