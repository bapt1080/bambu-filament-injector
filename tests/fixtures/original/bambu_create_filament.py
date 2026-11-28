#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
bambu_create_filament.py - create a Bambu Studio *custom filament* exactly like the
GUI "Create Filament" dialog (CreatePresetsDialog -> clone_presets_for_filament), so it
shows up in Device > AMS > slot > Filament list ("Custom" section).

What the GUI does (Bambu Studio 2.8/2.9 source):
  * name      = "<Vendor> <Type> <Serial> @<printer preset name>"
                e.g. "SUNLU PLA Plus 2.0 @Bambu Lab P2S 0.4 nozzle"
  * config    = full (flattened) config of the chosen system filament preset
  * inherits  = ""   (root user preset)  -> saved in user/<uid>/filament/base/
  * filament_vendor = [Vendor], filament_type = [Type], compatible_printers = [printer]
  * filament_id     = "P" + md5("<Vendor> <Type> <Serial>@<uid>")[:7]  (unique)
  * filament_settings_id = [name], from = "User"
  * .info : sync_info/user_id/setting_id/base_id empty, updated_time = now (UTC epoch)
    -> on next start (logged in, sync_user_preset=true) Studio uploads it and fills setting_id.

Run on the Windows PC with Bambu Studio CLOSED (Studio keeps presets in memory and
rewrites/deletes files on exit; a JSON it cannot parse is DELETED on start).
"""
import argparse, datetime, hashlib, json, os, re, shutil, subprocess, sys, time

META_DROP = {"type", "name", "inherits", "from", "setting_id", "instantiation", "include",
             "description", "filament_id", "renamed_from", "alias", "version", "base_id"}

# Keys the GUI writes (full config) that are only defaults, not set by system profiles.
# Studio fills them from its default preset anyway; written here to match GUI output.
GUI_DEFAULTS = {
    "default_filament_colour": [""], "enable_overhang_bridge_fan": ["1"],
    "enable_pressure_advance": ["0"], "filament_change_length_nc": ["10"],
    "filament_notes": "", "first_x_layer_part_fan_speed": ["0"], "ironing_fan_speed": ["-1"],
    "overhang_threshold_participating_cooling": ["95%"], "pre_start_fan_time": ["0"],
    "pressure_advance": ["0.02"],
}

def appdata():
    return os.environ.get("APPDATA") or os.path.expanduser("~/AppData/Roaming")

def studio_running():
    if os.name != "nt":
        return False
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq bambu-studio.exe", "/NH"],
                         capture_output=True, text=True).stdout
    return "bambu-studio.exe" in out.lower()

def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)

def write_crlf(path, text):
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")  # UTF-8, no BOM, CRLF
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)

class SystemIndex:
    def __init__(self, bbl_dir):
        self.by_name = {}
        for root, _, files in os.walk(os.path.join(bbl_dir, "filament")):
            for fn in files:
                if fn.lower().endswith(".json"):
                    p = os.path.join(root, fn)
                    try:
                        d = load_json(p)
                    except Exception:
                        continue
                    if isinstance(d, dict) and d.get("name"):
                        self.by_name[d["name"]] = (p, d)
        self.version = "2.0.0.0"
        vj = os.path.join(os.path.dirname(bbl_dir), "BBL.json")
        if os.path.exists(vj):
            v = load_json(vj).get("version", "")
            parts = [str(int(x)) for x in re.findall(r"\d+", v)[:4]]
            if len(parts) == 4:
                self.version = ".".join(parts)

    def flatten(self, name, _seen=None):
        """Resolve inherits chain + include templates, like PresetBundle::load_vendor_configs_from_json."""
        _seen = _seen or set()
        if name in _seen:
            raise ValueError("inherits loop at " + name)
        _seen.add(name)
        if name not in self.by_name:
            raise KeyError("system preset not found: " + name)
        _, d = self.by_name[name]
        cfg = self.flatten(d["inherits"], _seen) if d.get("inherits") else {}
        inc = d.get("include") or []
        if isinstance(inc, str):
            inc = [inc]
        for i in inc:
            if i in self.by_name:
                for k, v in self.by_name[i][1].items():
                    if k not in META_DROP:
                        cfg[k] = v
        for k, v in d.items():
            if k not in META_DROP:
                cfg[k] = v
        cfg["_filament_id"] = d.get("filament_id") or cfg.get("_filament_id")
        return cfg

def all_filament_ids(sysidx, user_fil_dir):
    ids = {}
    for n, (_, d) in sysidx.by_name.items():
        if d.get("filament_id"):
            ids.setdefault(d["filament_id"], set()).add(n.split(" @")[0])
    for root, _, files in os.walk(user_fil_dir):
        for fn in files:
            if fn.endswith(".json"):
                try:
                    d = load_json(os.path.join(root, fn))
                except Exception:
                    continue
                fid = d.get("filament_id")
                if isinstance(fid, str) and fid:
                    ids.setdefault(fid, set()).add(d.get("name", fn).split(" @")[0])
    return ids

def make_filament_id(filament_name, uid, existing):
    """Same as FilamentIdIndex::create_unique_id (Bambu Studio master)."""
    for fid, names in existing.items():          # reuse id if this filament name already has one
        if filament_name in names and fid.startswith("P"):
            return fid
    h = filament_name + ("@" + uid if uid else "")
    fid = "P" + hashlib.md5(h.encode("utf-8")).hexdigest()[:7]
    n = 1
    while fid in existing:
        fid = "P" + hashlib.md5((h + "#" + str(n)).encode("utf-8")).hexdigest()[:7]
        n += 1
    return fid

def apply_override(cfg, key, value, nvar):
    """value: str or list. Scalars stay scalars; vectors get the value on every extruder variant
    unless a list is given."""
    cur = cfg.get(key)
    if isinstance(value, list):
        cfg[key] = [str(x) for x in value]
    elif isinstance(cur, list):
        cfg[key] = [str(value)] * max(len(cur), 1)
    elif cur is None:
        cfg[key] = [str(value)]          # unknown key: Studio drops invalid keys on load
    else:
        cfg[key] = str(value)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vendor", required=True)
    ap.add_argument("--type", required=True, help="filament_type, e.g. PLA, PETG, ABS, TPU")
    ap.add_argument("--serial", required=True, help="e.g. 'Basic', 'Plus 2.0'")
    ap.add_argument("--base", required=True, help="system preset to clone, e.g. 'Generic PLA @BBL P2S'")
    ap.add_argument("--printer", required=True, help="printer preset, e.g. 'Bambu Lab P2S 0.4 nozzle'")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="override; VALUE may be a JSON list. Repeatable.")
    ap.add_argument("--overrides-json", help="JSON file {key: value} (e.g. from fetch_3dfp.py)")
    ap.add_argument("--uid", help="Bambu user folder id (default: preset_folder in BambuStudio.conf)")
    ap.add_argument("--studio-dir", default=os.path.join(appdata(), "BambuStudio"))
    ap.add_argument("--backup-dir", default=os.path.join(os.path.expanduser("~"), "work_pc"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="overwrite an existing preset with the same name")
    a = ap.parse_args()

    for s in (a.vendor, a.serial):
        if not s.strip():
            sys.exit("vendor/serial empty")
    if a.vendor.strip() in ("Bambu", "Generic"):
        sys.exit('"Bambu" or "Generic" cannot be used as vendor (GUI rule)')

    sd = a.studio_dir
    uid = a.uid
    if not uid:
        conf = os.path.join(sd, "BambuStudio.conf")
        txt = open(conf, encoding="utf-8").read() if os.path.exists(conf) else ""
        m = re.search(r'"preset_folder"\s*:\s*"([^"]*)"', txt)
        uid = m.group(1) if m and m.group(1) else "default"
    user_fil = os.path.join(sd, "user", uid, "filament")
    base_dir = os.path.join(user_fil, "base")

    sysidx = SystemIndex(os.path.join(sd, "system", "BBL"))
    if a.base not in sysidx.by_name:
        sys.exit("base preset not found in system/BBL: " + a.base)
    cfg = sysidx.flatten(a.base)
    cfg.pop("_filament_id", None)
    for k, v in GUI_DEFAULTS.items():
        cfg.setdefault(k, v)
    comp = cfg.get("compatible_printers") or []
    if a.printer not in comp:
        print("WARNING: %r not in base compatible_printers %r" % (a.printer, comp))

    vendor, ftype, serial = a.vendor.strip(), a.type.strip(), a.serial.strip()
    fname = "%s %s %s" % (vendor, "PLA Aero" if ftype == "PLA-AERO" else ftype, serial)
    name = "%s @%s" % (fname, a.printer)
    nvar = len(cfg.get("filament_extruder_variant") or [1])

    ov = {}
    if a.overrides_json:
        ov.update(load_json(a.overrides_json))
    for s in a.set:
        k, _, v = s.partition("=")
        v = v.strip()
        if v.startswith("["):
            v = json.loads(v)
        ov[k.strip()] = v
    for k, v in ov.items():
        if k.startswith("_"):
            continue
        apply_override(cfg, k, v, nvar)

    ids = all_filament_ids(sysidx, user_fil)
    fid = make_filament_id(fname, uid if uid != "default" else "", ids)

    cfg["filament_vendor"] = [vendor]
    cfg["filament_type"] = [ftype]
    cfg["compatible_printers"] = [a.printer]
    cfg.setdefault("compatible_printers_condition", "")
    cfg.setdefault("compatible_prints", [])
    cfg.setdefault("compatible_prints_condition", "")
    cfg["filament_settings_id"] = [name]
    cfg["filament_id"] = fid
    cfg["inherits"] = ""
    cfg["from"] = "User"
    cfg["name"] = name
    cfg["version"] = sysidx.version
    out = json.dumps(dict(sorted(cfg.items())), indent=4, ensure_ascii=False) + "\n"
    json.loads(out)  # sanity: Studio deletes unparsable files

    jpath = os.path.join(base_dir, name + ".json")
    ipath = os.path.join(base_dir, name + ".info")
    print("name        :", name)
    print("filament_id :", fid)
    print("file        :", jpath)
    print("keys        :", len(cfg), " variants:", nvar)
    for k in sorted(ov):
        if not k.startswith("_"):
            print("  override %-38s = %s" % (k, cfg.get(k)))
    if a.dry_run:
        dd = os.path.join(a.backup_dir, "dryrun")
        os.makedirs(dd, exist_ok=True)
        write_crlf(os.path.join(dd, name + ".json"), out)
        print("dry-run: written to", dd)
        return

    if studio_running():
        sys.exit("REFUSED: Bambu Studio is running. Close it (after saving the project) and retry.")
    if os.path.exists(jpath) and not a.force:
        sys.exit("REFUSED: preset already exists (use --force to overwrite): " + jpath)
    for d in (user_fil,):
        for root, _, files in os.walk(d):
            for fn in files:
                if fn.endswith(".json") and os.path.join(root, fn) != jpath:
                    try:
                        if load_json(os.path.join(root, fn)).get("name") == name:
                            sys.exit("REFUSED: another file already defines " + name)
                    except Exception:
                        pass

    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    bk = os.path.join(a.backup_dir, "filament_backup_" + stamp)
    shutil.copytree(user_fil, bk)
    print("backup      :", bk)

    os.makedirs(base_dir, exist_ok=True)
    write_crlf(jpath, out)
    info = "sync_info = \nuser_id = \nsetting_id = \nbase_id = \nupdated_time = %d\n" % int(time.time())
    write_crlf(ipath, info)
    print("OK - start Bambu Studio; the filament appears under Custom in the AMS slot menu.")

if __name__ == "__main__":
    main()
