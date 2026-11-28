# -*- coding: utf-8 -*-
"""
bambu_core.py — create a custom Bambu Studio filament that shows up in the AMS.

Faithful port of bambu_create_filament.py and fetch_3dfp.py (the
“bambu-custom-filament” skill): same rules, same algorithms (flattening
inherits/include, filament_id, overrides, file format). Parity tests
(tests/test_parity.py) compare the output byte for byte with the original
script.

Rules (Bambu Studio, AMSMaterialsSetting::get_filaments_info):
  * root preset: "inherits": ""
  * unique non-empty filament_id: "P" + md5("<Vendor> <Type> <Serial>@<uid>")[:7]
  * compatible_printers explicitly contains the system printer preset
  * name "<Alias> @<printer>"
Files: %APPDATA%/BambuStudio/user/<uid>/filament/base/<name>.json (+ .info),
sorted keys, indent 4, UTF-8 without BOM, CRLF.
"""
import datetime, hashlib, json, os, re, shutil, time

META_DROP = {"type", "name", "inherits", "from", "setting_id", "instantiation", "include",
             "description", "filament_id", "renamed_from", "alias", "version", "base_id"}

# Keys the GUI writes (full config) that are only defaults.
GUI_DEFAULTS = {
    "default_filament_colour": [""], "enable_overhang_bridge_fan": ["1"],
    "enable_pressure_advance": ["0"], "filament_change_length_nc": ["10"],
    "filament_notes": "", "first_x_layer_part_fan_speed": ["0"], "ironing_fan_speed": ["-1"],
    "overhang_threshold_participating_cooling": ["95%"], "pre_start_fan_time": ["0"],
    "pressure_advance": ["0.02"],
}

# filament_type values accepted by Bambu Studio (PrintConfig.cpp, filament_type enum).
FILAMENT_TYPES = ["PLA", "ABS", "ASA", "ASA-CF", "PETG", "PCTG", "TPU", "TPU-AMS", "PC", "PA",
                  "PA-CF", "PA-GF", "PA6-CF", "PLA-CF", "PET-CF", "PETG-CF", "PVA", "HIPS",
                  "PLA-AERO", "PPS", "PPS-CF", "PPA-CF", "PPA-GF", "ABS-GF", "ASA-AERO", "PE",
                  "PP", "EVA", "PHA", "BVOH", "PE-CF", "PP-CF", "PP-GF"]

# Characters rejected by the Create Filament dialog (cannot_input_key_for_filament +
# special_key) and characters forbidden in a Windows file name.
GUI_BLOCKED_CHARS = set(chr(c) for c in (9, 10, 13, 33, 35, 36, 37, 38, 40, 41, 42, 44, 46, 59,
                                         60, 62, 63, 64, 92, 94, 95, 124, 126)) | {"\v"}
WIN_FORBIDDEN_CHARS = set('<>:"/\\|?*')
FORBIDDEN_VENDORS = {"bambu", "generic"}


class CoreError(Exception):
    """Domain error; message is in French (current UI language)."""
    def __init__(self, code, message, **extra):
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra


def appdata():
    return os.environ.get("APPDATA") or os.path.expanduser("~/AppData/Roaming")


def default_studio_dir():
    return os.path.join(appdata(), "BambuStudio")


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def write_crlf(path, text):
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")  # UTF-8, no BOM, CRLF
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


# --------------------------------------------------------------------------- system presets
class SystemIndex:
    """Index of a vendor's system filament presets (system/<Vendor>/filament/**)."""
    def __init__(self, vendor_dir):
        self.vendor_dir = vendor_dir
        self.by_name = {}
        for root, _, files in os.walk(os.path.join(vendor_dir, "filament")):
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
        vj = os.path.join(os.path.dirname(vendor_dir), os.path.basename(vendor_dir) + ".json")
        if os.path.exists(vj):
            try:
                v = load_json(vj).get("version", "")
            except Exception:
                v = ""
            parts = [str(int(x)) for x in re.findall(r"\d+", v)[:4]]
            if len(parts) == 4:
                self.version = ".".join(parts)

    def flatten(self, name, _seen=None):
        """Resolve the inherits chain + include (PresetBundle::load_vendor_configs_from_json)."""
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

    def instantiable(self):
        return sorted(n for n, (_, d) in self.by_name.items()
                      if str(d.get("instantiation", "")).lower() == "true")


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
    for fid, names in existing.items():          # reuse the id if this filament name already has one
        if filament_name in names and fid.startswith("P"):
            return fid
    h = filament_name + ("@" + uid if uid else "")
    fid = "P" + hashlib.md5(h.encode("utf-8")).hexdigest()[:7]
    n = 1
    while fid in existing:
        fid = "P" + hashlib.md5((h + "#" + str(n)).encode("utf-8")).hexdigest()[:7]
        n += 1
    return fid


def apply_override(cfg, key, value, nvar=None):
    """Scalars stay scalars; vectors get the value on every extruder variant
    (length preserved) unless a list is provided."""
    cur = cfg.get(key)
    if isinstance(value, list):
        cfg[key] = [str(x) for x in value]
    elif isinstance(cur, list):
        cfg[key] = [str(value)] * max(len(cur), 1)
    elif cur is None:
        cfg[key] = [str(value)]
    else:
        cfg[key] = str(value)


# --------------------------------------------------------------------------- values -> keys
def num(x):
    x = float(x)
    return str(int(x)) if x.is_integer() else ("%g" % x)


def build_overrides(rec, nozzle=None, nozzle_initial=None, bed_temp=None, cost=None,
                    base_nozzle=220.0, with_k=False, range_override=None):
    """Port of fetch_3dfp.build(): record (3dfp API fields) -> Bambu Studio keys."""
    ov, notes = {}, []
    tmin, tmax = rec.get("temp_min"), rec.get("temp_max")
    if range_override:
        a, _, b = str(range_override).partition("-")
        tmin, tmax = float(a), float(b or a)
    if tmin and tmax:
        ov["nozzle_temperature_range_low"] = [num(tmin)]
        ov["nozzle_temperature_range_high"] = [num(tmax)]
        n = float(nozzle) if nozzle else min(max(base_nozzle, tmin), tmax)
        ov["nozzle_temperature"] = num(n)
        ov["nozzle_temperature_initial_layer"] = num(nozzle_initial or n)
    elif nozzle:
        ov["nozzle_temperature"] = num(nozzle)
        ov["nozzle_temperature_initial_layer"] = num(nozzle_initial or nozzle)
    bmin, bmax = rec.get("bed_temp_min"), rec.get("bed_temp_max")
    bed = bed_temp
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
    if with_k and rec.get("k_value") is not None:
        k = float(rec["k_value"])
        if 0 < k < 1:
            ov["pressure_advance"] = [num(k)]
            ov["enable_pressure_advance"] = ["1"]
        else:
            notes.append("K = %s semble faux (attendu entre 0 et 1), ignoré" % k)
    if rec.get("rgb"):
        ov["default_filament_colour"] = ["#" + rec["rgb"].lstrip("#").upper()]
    if cost:
        ov["filament_cost"] = [num(cost)]
    if rec.get("dry_temp_max"):
        notes.append("séchage %s°C / %sh (info seulement, réglages AMS du preset de base conservés)"
                     % (rec.get("dry_temp_max"), rec.get("dry_time")))
    return ov, notes


# --------------------------------------------------------------------------- Studio tree
def _bool(v):
    return str(v).lower() in ("true", "1")


class StudioTree:
    """View of %APPDATA%/BambuStudio (system presets, user folders)."""
    def __init__(self, studio_dir=None):
        self.dir = os.path.abspath(studio_dir or default_studio_dir())
        self.system_dir = os.path.join(self.dir, "system")
        self.user_dir = os.path.join(self.dir, "user")
        self._idx = {}

    # ----- users
    def active_uid(self):
        conf = os.path.join(self.dir, "BambuStudio.conf")
        txt = ""
        if os.path.exists(conf):
            with open(conf, encoding="utf-8", errors="replace") as f:
                txt = f.read()
        m = re.search(r'"preset_folder"\s*:\s*"([^"]*)"', txt)
        return m.group(1) if m and m.group(1) else "default"

    def list_uids(self):
        active = self.active_uid()
        out = []
        if os.path.isdir(self.user_dir):
            for n in sorted(os.listdir(self.user_dir)):
                p = os.path.join(self.user_dir, n)
                if os.path.isdir(p) and UID_RE.match(n):
                    fil = os.path.join(p, "filament")
                    cnt = 0
                    if os.path.isdir(os.path.join(fil, "base")):
                        cnt = len([f for f in os.listdir(os.path.join(fil, "base")) if f.endswith(".json")])
                    out.append({"uid": n, "active": n == active, "custom_filaments": cnt})
        return {"active": active, "uids": out}

    def user_filament_dir(self, uid):
        return os.path.join(self.user_dir, uid, "filament")

    # ----- vendors / printers
    def vendors(self):
        if not os.path.isdir(self.system_dir):
            return []
        return sorted(n for n in os.listdir(self.system_dir)
                      if os.path.isdir(os.path.join(self.system_dir, n, "machine")))

    def index(self, vendor):
        if vendor not in self._idx:
            self._idx[vendor] = SystemIndex(os.path.join(self.system_dir, vendor))
        return self._idx[vendor]

    def _machines(self, vendor):
        res = {}
        for root, _, files in os.walk(os.path.join(self.system_dir, vendor, "machine")):
            for fn in files:
                if fn.lower().endswith(".json"):
                    try:
                        d = load_json(os.path.join(root, fn))
                    except Exception:
                        continue
                    if isinstance(d, dict) and d.get("name") and d.get("type") == "machine":
                        res[d["name"]] = d
        return res

    def list_printers(self, uid=None):
        printers = []
        sys_names = {}
        for v in self.vendors():
            for name, d in self._machines(v).items():
                if _bool(d.get("instantiation")):
                    nd = d.get("nozzle_diameter")
                    printers.append({"name": name, "vendor": v, "kind": "system",
                                     "model": d.get("printer_model", ""),
                                     "nozzle": nd[0] if isinstance(nd, list) and nd else (nd or ""),
                                     "system_name": name})
                    sys_names[name] = v
        # User printer presets are mapped to their root system preset
        # (the AMS compares compatible_printers to system names; see get_printer_names_by_printer_type_and_nozzle).
        uid = uid or self.active_uid()
        mdir = os.path.join(self.user_dir, uid, "machine")
        for root, _, files in os.walk(mdir):
            for fn in files:
                if not fn.endswith(".json"):
                    continue
                try:
                    d = load_json(os.path.join(root, fn))
                except Exception:
                    continue
                inh = d.get("inherits") or ""
                if d.get("name") and inh in sys_names:
                    printers.append({"name": d["name"], "vendor": sys_names[inh], "kind": "user",
                                     "model": "", "nozzle": "", "system_name": inh})
        printers.sort(key=lambda p: (p["kind"] != "system", p["vendor"] != "BBL", p["name"]))
        return printers

    def resolve_printer(self, printer, uid=None):
        for p in self.list_printers(uid):
            if p["name"] == printer:
                return p
        raise CoreError("PRINTER_UNKNOWN", "Imprimante inconnue dans Bambu Studio : %s" % printer)

    # ----- base filament presets
    def list_bases(self, printer, ftype=None, hint="", uid=None):
        p = self.resolve_printer(printer, uid)
        idx = self.index(p["vendor"])
        items = []
        for n in idx.instantiable():
            try:
                cfg = idx.flatten(n)
            except Exception:
                continue
            if p["system_name"] not in (cfg.get("compatible_printers") or []):
                continue
            ft = cfg.get("filament_type") or [""]
            items.append({"name": n, "filament_type": ft[0] if isinstance(ft, list) else ft,
                          "vendor": (cfg.get("filament_vendor") or [""])[0]})
        sug = guess_base(items, ftype, hint)
        for it in items:
            it["suggested"] = (it["name"] == sug)
        items.sort(key=lambda i: (not i["suggested"], i["vendor"] != "Generic", i["name"]))
        return {"printer": p, "bases": items, "suggested": sug}


UID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

_HINTS = [  # (keyword in the filament text, expected word in the base preset name)
    (r"\bsilk\b|soie", "Silk"),
    (r"high ?speed|\bhs\b|rapid|hyper|fast|\bhf\b|high ?flow", "High Speed"),
    (r"\bhf\b|high ?flow|rapid|high ?speed|\bhs\b", "HF"),
    (r"for ams", "for AMS"),
]


def guess_base(items, ftype, hint=""):
    """Pick a base preset: Generic <type> [variant] compatible with the printer."""
    if not items:
        return None
    ftype = (ftype or "PLA").upper()
    hint = hint or ""
    gens = [i for i in items if i["vendor"] == "Generic" or i["name"].startswith("Generic ")]
    pool = [i for i in gens if (i["filament_type"] or "").upper() == ftype]
    if not pool:
        pool = [i for i in items if (i["filament_type"] or "").upper() == ftype]
    if not pool:
        pool = [i for i in gens if (i["filament_type"] or "").upper() == "PLA"] or items

    def alias(i):
        return i["name"].split(" @")[0]
    for rx, word in _HINTS:
        if re.search(rx, hint, re.I):
            for i in pool:
                if word.lower() in alias(i).lower():
                    return i["name"]
    # otherwise the “simplest” preset: shortest alias (e.g. "Generic PETG")
    return sorted(pool, key=lambda i: (len(alias(i)), i["name"]))[0]["name"]


# --------------------------------------------------------------------------- validation
def clean_label(s, what):
    if not isinstance(s, str):
        raise CoreError("INVALID", "%s manquant" % what)
    s = s.strip()
    if not s:
        raise CoreError("INVALID", "%s vide" % what)
    if len(s) > 48:
        raise CoreError("INVALID", "%s trop long (48 caractères max)" % what)
    bad = sorted(set(c for c in s if c in GUI_BLOCKED_CHARS or c in WIN_FORBIDDEN_CHARS or ord(c) < 32))
    if bad:
        raise CoreError("INVALID", "%s contient des caractères refusés par Bambu Studio : %s"
                        % (what, " ".join(repr(c) for c in bad)))
    return s


def filament_alias(vendor, ftype, serial):
    return "%s %s %s" % (vendor, "PLA Aero" if ftype == "PLA-AERO" else ftype, serial)


# --------------------------------------------------------------------------- plan / write
class Plan:
    pass


def prepare(tree, uid, vendor, ftype, serial, base, printer, overrides, notes=None,
            allow_incompatible=False):
    """Build the preset (without writing). Returns a Plan."""
    vendor = clean_label(vendor, "Marque")
    serial = clean_label(serial, "Série")
    if vendor.lower() in FORBIDDEN_VENDORS:
        raise CoreError("INVALID", '« Bambu » et « Generic » ne peuvent pas être utilisés comme marque '
                        '(règle de Bambu Studio).')
    if vendor.isdigit():
        raise CoreError("INVALID", "La marque ne peut pas être un nombre.")
    if ftype not in FILAMENT_TYPES:
        raise CoreError("INVALID", "Type de filament inconnu de Bambu Studio : %s" % ftype)
    if not UID_RE.match(uid or ""):
        raise CoreError("INVALID", "Identifiant de dossier utilisateur invalide.")
    if not os.path.isdir(os.path.join(tree.user_dir, uid)):
        raise CoreError("UID_UNKNOWN", "Dossier utilisateur Bambu Studio introuvable : user\\%s" % uid)

    p = tree.resolve_printer(printer, uid)
    sys_printer = p["system_name"]
    idx = tree.index(p["vendor"])
    if base not in idx.by_name:
        raise CoreError("BASE_UNKNOWN", "Preset de base introuvable : %s" % base)
    cfg = idx.flatten(base)
    cfg.pop("_filament_id", None)
    for k, v in GUI_DEFAULTS.items():
        cfg.setdefault(k, v)
    warnings = list(notes or [])
    comp = cfg.get("compatible_printers") or []
    if sys_printer not in comp:
        if not allow_incompatible:
            raise CoreError("BASE_INCOMPATIBLE", "Le preset %s n'est pas prévu pour %s." % (base, sys_printer))
        warnings.append("%s absent des imprimantes compatibles du preset de base" % sys_printer)

    fname = filament_alias(vendor, ftype, serial)
    name = "%s @%s" % (fname, sys_printer)
    base_cfg = json.loads(json.dumps(cfg))
    nvar = len(cfg.get("filament_extruder_variant") or [1])
    for k, v in overrides.items():
        if k.startswith("_"):
            continue
        apply_override(cfg, k, v, nvar)

    user_fil = tree.user_filament_dir(uid)
    ids = all_filament_ids(idx, user_fil)
    fid = make_filament_id(fname, uid if uid != "default" else "", ids)

    cfg["filament_vendor"] = [vendor]
    cfg["filament_type"] = [ftype]
    cfg["compatible_printers"] = [sys_printer]
    cfg.setdefault("compatible_printers_condition", "")
    cfg.setdefault("compatible_prints", [])
    cfg.setdefault("compatible_prints_condition", "")
    cfg["filament_settings_id"] = [name]
    cfg["filament_id"] = fid
    cfg["inherits"] = ""
    cfg["from"] = "User"
    cfg["name"] = name
    cfg["version"] = idx.version
    text = json.dumps(dict(sorted(cfg.items())), indent=4, ensure_ascii=False) + "\n"
    json.loads(text)  # Studio deletes unreadable files

    base_dir = os.path.join(user_fil, "base")
    pl = Plan()
    pl.uid, pl.name, pl.alias, pl.filament_id = uid, name, fname, fid
    pl.printer, pl.base, pl.cfg, pl.text = sys_printer, base, cfg, text
    pl.user_fil, pl.base_dir = user_fil, base_dir
    pl.json_path = os.path.join(base_dir, name + ".json")
    pl.info_path = os.path.join(base_dir, name + ".info")
    pl.warnings = warnings
    pl.nvar = nvar
    pl.diff = [{"key": k, "base": base_cfg.get(k), "new": cfg.get(k)}
               for k in sorted(overrides) if not k.startswith("_") and base_cfg.get(k) != cfg.get(k)]
    _assert_inside(pl.json_path, user_fil)
    _assert_inside(pl.info_path, user_fil)
    return pl


def _assert_inside(path, root):
    rp, rr = os.path.realpath(path), os.path.realpath(root)
    if os.path.commonpath([rp, rr]) != rr or os.path.dirname(rp) != os.path.join(rr, "base"):
        raise CoreError("PATH", "Chemin de sortie refusé (hors du dossier filament utilisateur).")


def find_conflicts(plan):
    """File already present, or another preset of the same name under user/<uid>/filament."""
    out = []
    if os.path.exists(plan.json_path):
        out.append(plan.json_path)
    for root, _, files in os.walk(plan.user_fil):
        for fn in files:
            p = os.path.join(root, fn)
            if fn.endswith(".json") and p != plan.json_path:
                try:
                    if load_json(p).get("name") == plan.name:
                        out.append(p)
                except Exception:
                    pass
    return out


def backup(plan, backup_root):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    bk = os.path.join(backup_root, "filament_%s_%s" % (plan.uid, stamp))
    n = 1
    while os.path.exists(bk):
        bk = os.path.join(backup_root, "filament_%s_%s_%d" % (plan.uid, stamp, n)); n += 1
    os.makedirs(backup_root, exist_ok=True)
    if os.path.isdir(plan.user_fil):
        shutil.copytree(plan.user_fil, bk)
    else:
        os.makedirs(bk)
    return bk


def info_text(now=None):
    return "sync_info = \nuser_id = \nsetting_id = \nbase_id = \nupdated_time = %d\n" % int(now or time.time())


def write(plan):
    os.makedirs(plan.base_dir, exist_ok=True)
    write_crlf(plan.json_path, plan.text)
    write_crlf(plan.info_path, info_text())


def read_info(path):
    res = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                k, sep, v = line.partition("=")
                if sep:
                    res[k.strip()] = v.strip()
    return res


def status(tree, uid, name):
    """After Studio relaunch: is the file still there? setting_id PFUS… (synced)?"""
    base_dir = os.path.join(tree.user_filament_dir(uid), "base")
    jp, ip = os.path.join(base_dir, name + ".json"), os.path.join(base_dir, name + ".info")
    _assert_inside(jp, tree.user_filament_dir(uid))
    info = read_info(ip)
    sid = info.get("setting_id", "")
    readable = False
    if os.path.exists(jp):
        try:
            readable = load_json(jp).get("name") == name
        except Exception:
            readable = False
    return {"json_exists": os.path.exists(jp), "json_valid": readable,
            "info_exists": os.path.exists(ip), "setting_id": sid,
            "synced": sid.startswith("PFUS")}
