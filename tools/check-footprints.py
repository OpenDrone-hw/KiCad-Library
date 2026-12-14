#!/usr/bin/env python3
"""Lint the footprint library and the symbol-to-footprint links. Read only.

Fails on:
  - a 3D model path not under ${OPENDRONE_LIB}/3dmodel/
  - a 3D model file missing from 3dmodel/
  - a footprint attribute that does not match its pads, by KiCad's own rule
    (FOOTPRINT::GetLikelyAttribute): any plated through-hole pad needs
    through_hole, otherwise any SMD copper pad needs smd. Heatsink, fiducial,
    castellated and mechanical pads do not count. Exceptions: ATTR_EXEMPT
  - a footprint with no F.CrtYd (or B.CrtYd) outline. Exceptions: COURTYARD_EXEMPT
  - a symbol Footprint field that is not OpenDrone:<existing footprint>
  - (warning only) an exposed or drain pad of 2 x 2 mm or more that opens fully
    to F.Paste: SMD copper pad, both sides >= 2 mm, in a footprint with 5 or
    more copper pads. Windowpane it with paste-only pads (issue #40)
  - symbol pin numbers that differ from the footprint's numbered copper pads,
    unless the symbol is listed in PIN_PAD_EXEMPT with the reason

Needs sexpdata (pip install sexpdata). Run from anywhere:
    python3 tools/check-footprints.py
"""

import pathlib
import sys

try:
    import sexpdata
except ImportError:
    sys.exit("check-footprints needs sexpdata: pip install sexpdata")

ROOT = pathlib.Path(__file__).resolve().parent.parent
FOOTPRINTS = ROOT / "footprint" / "OpenDrone.pretty"
SYMBOLS = ROOT / "symbol" / "OpenDrone.kicad_sym"
MODELS = ROOT / "3dmodel"
MODEL_PREFIX = "${OPENDRONE_LIB}/3dmodel/"

# symbol -> reason its pin numbers may differ from its footprint's pad numbers
PIN_PAD_EXEMPT = {
}

# footprint -> reason its attribute may differ from KiCad's likely attribute
ATTR_EXEMPT = {
    "Receiver": "SMT-placed module land with plated locating holes; through_hole would move "
                "its Fabrication Toolkit CPL origin from the anchor to the box centre",
    "TF-SMD_TF-PUSH": "SMT card socket with plated locating pegs; same CPL origin reason",
    "USB-C_SMD-TYPE-C-31-M-12_1": "SMT USB-C with THT shell legs; same CPL origin reason",
    "USB-TYPE-C-SMD_TYPE-C-16P-QTWT": "SMT USB-C with plated locating pegs; same CPL origin reason",
}

# footprint -> reason it has no courtyard
COURTYARD_EXEMPT = {
    "4in1ESC": "board outline (Edge.Cuts) footprint; a courtyard would overlap every part",
    "4in1ESC30x30": "board outline (Edge.Cuts) footprint; a courtyard would overlap every part",
    "AIO_outline": "board outline (Edge.Cuts) footprint; a courtyard would overlap every part",
}

# footprint -> reason a pad of 2 x 2 mm or more may print full paste
PASTE_FULL_OK = {
    "Receiver": "module land pads, not a thermal pad",
}

# pad properties KiCad leaves out of the likely attribute
IGNORED_PAD_PROPS = {"pad_prop_heatsink", "pad_prop_fiducial_glob", "pad_prop_fiducial_loc",
                     "pad_prop_castellated", "pad_prop_mechanical"}


def name(node):
    return str(node[0]) if isinstance(node, list) and node and isinstance(node[0], sexpdata.Symbol) else None


def children(node, tag):
    return [c for c in node if name(c) == tag]


def child(node, tag):
    found = children(node, tag)
    return found[0] if found else None


def walk(node):
    if isinstance(node, list):
        yield node
        for c in node:
            yield from walk(c)


def load(path):
    return sexpdata.loads(path.read_text(encoding="utf-8"))


def footprint_facts(path):
    tree = load(path)
    facts = {"models": [], "pads": [], "attr": None, "courtyard": False}
    attr = child(tree, "attr")
    if attr is not None:
        facts["attr"] = [str(a) for a in attr[1:]]
    for c in tree[1:]:
        tag = name(c)
        if tag == "model":
            facts["models"].append(str(c[1]))
        elif tag == "pad":
            layers = child(c, "layers")
            layers = [str(x) for x in layers[1:]] if layers else []
            prop = child(c, "property")
            size = child(c, "size")
            at = child(c, "at")
            rot = float(at[3]) if at is not None and len(at) > 3 else 0.0
            w, h = (float(size[1]), float(size[2])) if size is not None else (0.0, 0.0)
            prims = child(c, "primitives")
            if str(c[3]) == "custom" and prims is not None:
                xs, ys = [], []
                for node in walk(prims):
                    if name(node) in ("xy", "start", "end"):
                        xs.append(float(node[1]))
                        ys.append(float(node[2]))
                if xs:
                    w, h = max(w, max(xs) - min(xs)), max(h, max(ys) - min(ys))
            if round(rot) % 180 == 90:
                w, h = h, w
            facts["pads"].append({"number": str(c[1]), "type": str(c[2]), "layers": layers,
                                  "prop": str(prop[1]) if prop is not None else None, "w": w, "h": h})
        elif tag and tag.startswith("fp_"):
            layer = child(c, "layer")
            if layer is not None and str(layer[1]) in ("F.CrtYd", "B.CrtYd"):
                facts["courtyard"] = True
    return facts


def is_copper(pad):
    return any(l.endswith(".Cu") or l == "*.Cu" for l in pad["layers"])


def paste_warnings(fp, f, warnings):
    copper = [p for p in f["pads"] if is_copper(p)]
    if len(copper) < 5 or fp in PASTE_FULL_OK:
        return
    for p in copper:
        if p["type"] == "smd" and "F.Paste" in p["layers"] and min(p["w"], p["h"]) >= 2.0:
            warnings.append(f"{fp}: pad {p['number']} {p['w']:.2f} x {p['h']:.2f} mm prints full paste")


def check_footprints(errors, warnings):
    facts = {}
    for path in sorted(FOOTPRINTS.glob("*.kicad_mod")):
        fp = path.stem
        f = facts[fp] = footprint_facts(path)
        for model in f["models"]:
            if not model.startswith(MODEL_PREFIX):
                errors.append(f"{fp}: model path not under {MODEL_PREFIX}: {model}")
            elif not (MODELS / model[len(MODEL_PREFIX):]).is_file():
                errors.append(f"{fp}: model file missing: {model}")
        types = {p["type"] for p in f["pads"]
                 if p["prop"] not in IGNORED_PAD_PROPS and (p["type"] != "smd" or is_copper(p))}
        kind = [a for a in (f["attr"] or []) if a in ("smd", "through_hole")]
        if "thru_hole" in types:
            want = "through_hole"
        elif "smd" in types:
            want = "smd"
        else:
            want = None
        if want and kind != [want] and fp not in ATTR_EXEMPT:
            errors.append(f"{fp}: attribute {kind or 'none'} but pads need {want}")
        if not f["courtyard"] and fp not in COURTYARD_EXEMPT:
            errors.append(f"{fp}: no F.CrtYd outline")
        paste_warnings(fp, f, warnings)
    return facts


def symbol_facts():
    tree = load(SYMBOLS)
    symbols = {}
    for sym in children(tree, "symbol"):
        props = {str(p[1]): str(p[2]) for p in children(sym, "property")}
        pins = set()
        for node in walk(sym[2:]):
            if name(node) == "pin":
                number = child(node, "number")
                if number is not None:
                    pins.add(str(number[1]))
        extends = child(sym, "extends")
        symbols[str(sym[1])] = {"props": props, "pins": pins,
                                "extends": str(extends[1]) if extends else None}
    for s in symbols.values():
        if s["extends"] and not s["pins"]:
            s["pins"] = symbols.get(s["extends"], {}).get("pins", set())
    return symbols


def check_symbols(errors, footprints):
    symbols = symbol_facts()
    for sym in sorted(PIN_PAD_EXEMPT):
        if sym not in symbols:
            errors.append(f"PIN_PAD_EXEMPT names missing symbol: {sym}")
    for sym, s in sorted(symbols.items()):
        ref = s["props"].get("Footprint", "")
        if not ref:
            if s["pins"]:
                errors.append(f"symbol {sym}: empty Footprint field")
            continue
        if not ref.startswith("OpenDrone:"):
            errors.append(f"symbol {sym}: footprint {ref} is not OpenDrone:")
            continue
        fp = ref[len("OpenDrone:"):]
        if fp not in footprints:
            errors.append(f"symbol {sym}: footprint {ref} has no .kicad_mod")
            continue
        if sym in PIN_PAD_EXEMPT:
            continue
        pads = {p["number"] for p in footprints[fp]["pads"] if p["number"] and is_copper(p)}
        if s["pins"] != pads:
            only_pins = sorted(s["pins"] - pads)
            only_pads = sorted(pads - s["pins"])
            errors.append(f"symbol {sym} vs {fp}: pins without pad {only_pins}, pads without pin {only_pads}")
    return symbols


def main():
    errors, warnings = [], []
    footprints = check_footprints(errors, warnings)
    for table, label in ((ATTR_EXEMPT, "ATTR_EXEMPT"), (COURTYARD_EXEMPT, "COURTYARD_EXEMPT"),
                         (PASTE_FULL_OK, "PASTE_FULL_OK")):
        for fp in sorted(set(table) - set(footprints)):
            errors.append(f"{label} names missing footprint: {fp}")
    symbols = check_symbols(errors, footprints)
    for w in warnings:
        print(f"warning: {w}")
    if errors:
        print("footprint check failed:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"footprint check passed: {len(footprints)} footprints, {len(symbols)} symbols, "
          f"exemptions: {len(PIN_PAD_EXEMPT)} pin/pad, {len(ATTR_EXEMPT)} attribute, "
          f"{len(COURTYARD_EXEMPT)} courtyard")
    return 0


if __name__ == "__main__":
    sys.exit(main())
