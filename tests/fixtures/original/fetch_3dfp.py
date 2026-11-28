#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fetch_3dfp.py - turn 3dfilamentprofiles.com data into Bambu Studio filament keys
(overrides JSON for bambu_create_filament.py).

Two sources (the site's Terms forbid scraping; its HTML is behind a Vercel bot check):
  1) Official API (paid: $3.99/month or Patreon): key in env THREEDFP_API_KEY
        python fetch_3dfp.py --id 479 -o sunlu.json
        python fetch_3dfp.py --search "SUNLU PLA+ 2.0 White"          (lists ids)
        python fetch_3dfp.py --id 479 --profile P2S -o sunlu.json     (uses the site's own
                                                    generated Bambu preset values too)
  2) Manual: copy the numbers from the filament page by hand
        python fetch_3dfp.py --manual --temp 195-220 --bed 50-65 --density 1.21 \
              --flow 0.96 --mvs 22 --k 0.025 --soft 54 --dry 50/12 --rgb FFFFFF -o sunlu.json

Choices: nozzle_temperature = --nozzle, else the base default (220 for PLA) clamped into the
range; bed temps = --bed-temp, else midpoint rounded to 5 °C. Pressure advance is only written
with --with-k (Bambu calibrates PA per printer/nozzle; the AMS slot K-value is separate).
"""
import argparse, json, os, sys, urllib.parse, urllib.request

API = "https://3dfilamentprofiles.com/api/v1"

def api_get(path, params=None):
    key = os.environ.get("THREEDFP_API_KEY")
    if not key:
        sys.exit("THREEDFP_API_KEY not set (API needs a paid 3dfp subscription). Use --manual instead.")
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key,
                                               "User-Agent": "bambu-filament-skill/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def rng(s):
    a, _, b = str(s).partition("-")
    return float(a), float(b or a)

def num(x):
    x = float(x)
    return str(int(x)) if x.is_integer() else ("%g" % x)

def build(rec, a):
    ov, notes = {}, []
    tmin, tmax = rec.get("temp_min"), rec.get("temp_max")
    if a.range_override:
        tmin, tmax = rng(a.range_override)
    if tmin and tmax:
        ov["nozzle_temperature_range_low"] = [num(tmin)]
        ov["nozzle_temperature_range_high"] = [num(tmax)]
        n = float(a.nozzle) if a.nozzle else min(max(a.base_nozzle, tmin), tmax)
        ov["nozzle_temperature"] = num(n)
        ov["nozzle_temperature_initial_layer"] = num(a.nozzle_initial or n)
    elif a.nozzle:
        ov["nozzle_temperature"] = num(a.nozzle)
        ov["nozzle_temperature_initial_layer"] = num(a.nozzle_initial or a.nozzle)
    bmin, bmax = rec.get("bed_temp_min"), rec.get("bed_temp_max")
    bed = a.bed_temp
    if bed is None and bmin and bmax:
        bed = 5 * round((bmin + bmax) / 2 / 5)
    if bed is not None:
        for k in ("hot_plate_temp", "hot_plate_temp_initial_layer",
                  "textured_plate_temp", "textured_plate_temp_initial_layer"):
            ov[k] = [num(bed)]
    if rec.get("density"):
        d = rec["density"]
        ov["filament_density"] = [num(d / 1000 if d > 20 else d)]
    if rec.get("flow_ratio"):
        ov["filament_flow_ratio"] = num(rec["flow_ratio"])
    if rec.get("max_volumetric_speed"):
        ov["filament_max_volumetric_speed"] = num(rec["max_volumetric_speed"])
    if rec.get("softening_temp"):
        ov["temperature_vitrification"] = [num(rec["softening_temp"])]
    if rec.get("chamber_temp"):
        ov["chamber_temperatures"] = [num(rec["chamber_temp"])]
    if a.with_k and rec.get("k_value") is not None:
        k = float(rec["k_value"])
        if 0 < k < 1:
            ov["pressure_advance"] = [num(k)]
            ov["enable_pressure_advance"] = ["1"]
        else:
            notes.append("k_value %s looks wrong (expected 0-1), skipped" % k)
    if rec.get("rgb"):
        ov["default_filament_colour"] = ["#" + rec["rgb"].lstrip("#").upper()]
    if a.cost:
        ov["filament_cost"] = [num(a.cost)]
    if rec.get("dry_temp_max"):
        notes.append("drying %s°C / %sh (info only; AMS drying keys left as base)" %
                     (rec.get("dry_temp_max"), rec.get("dry_time")))
    return ov, notes

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", type=int); ap.add_argument("--search")
    ap.add_argument("--profile", help="also pull the site's generated Bambu preset for printer (e.g. P2S)")
    ap.add_argument("--manual", action="store_true")
    ap.add_argument("--temp"); ap.add_argument("--bed"); ap.add_argument("--density", type=float)
    ap.add_argument("--flow", type=float); ap.add_argument("--mvs", type=float); ap.add_argument("--k", type=float)
    ap.add_argument("--soft", type=float); ap.add_argument("--dry"); ap.add_argument("--rgb")
    ap.add_argument("--nozzle", type=float); ap.add_argument("--nozzle-initial", type=float)
    ap.add_argument("--range-override", help="nozzle range to use instead of the site's, e.g. 205-245")
    ap.add_argument("--bed-temp", type=float); ap.add_argument("--cost", type=float)
    ap.add_argument("--base-nozzle", type=float, default=220)
    ap.add_argument("--with-k", action="store_true")
    ap.add_argument("-o", "--out")
    a = ap.parse_args()

    if a.search:
        r = api_get("/filaments", {"q": a.search, "limit": 25})
        for f in r.get("data", []):
            print(f["id"], f["brand_name"], f["material"], f.get("material_type"), f["color"], f.get("rgb"), f["url"])
        return
    if a.manual:
        rec = {}
        if a.temp: rec["temp_min"], rec["temp_max"] = rng(a.temp)
        if a.bed: rec["bed_temp_min"], rec["bed_temp_max"] = rng(a.bed)
        rec.update({"density": a.density, "flow_ratio": a.flow, "max_volumetric_speed": a.mvs,
                    "k_value": a.k, "softening_temp": a.soft, "rgb": a.rgb})
        if a.dry: rec["dry_temp_max"], _, rec["dry_time"] = a.dry.partition("/")
        src = "manual"
    elif a.id:
        rec = api_get("/filaments/%d" % a.id); src = rec.get("url")
    else:
        sys.exit("give --id, --search or --manual")
    ov, notes = build(rec, a)
    if a.profile and a.id:
        p = api_get("/filaments/%d/profile" % a.id, {"slicer": "bambu", "printer": a.profile,
                                                     "nozzle": "0.4", "pressure_advance": str(a.with_k).lower()})
        for k, v in p.get("preset", {}).items():
            if k not in ("type", "name", "inherits", "from", "filament_settings_id", "version",
                         "filament_id", "setting_id", "compatible_printers"):
                ov.setdefault(k, v)
        notes += p.get("warnings", []) + ["site profile based on: %s" % p.get("inherits")]
    ov["_source"] = src
    ov["_notes"] = notes
    txt = json.dumps(ov, indent=2, ensure_ascii=False)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(txt)
    print(txt)

if __name__ == "__main__":
    main()
