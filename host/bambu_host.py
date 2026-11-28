# -*- coding: utf-8 -*-
"""
Chrome native-messaging host “com.bapt.bambu_filament_injector”.
Protocol: each message is a 4-byte length (native endianness, little-endian) plus UTF-8 JSON.
One request per launch (chrome.runtime.sendNativeMessage), but the loop accepts several messages.

Writes: only under %APPDATA%/BambuStudio/user/<uid>/filament/base/ (presets) and
%LOCALAPPDATA%/BambuFilamentInjector/ (backups, log). Nothing is ever sent to the
printer; no preset is deleted.
"""
import json, os, re, struct, sys, time, traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bambu_core as core  # noqa: E402
import studio_win  # noqa: E402

VERSION = "1.0.1"
MAX_IN = 1024 * 1024
MAX_OUT = 1024 * 1024 - 64


def data_dir():
    d = os.environ.get("BFI_DATA_DIR")
    if not d:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
        d = os.path.join(base, "BambuFilamentInjector")
    return d


def studio_dir():
    return os.environ.get("BFI_STUDIO_DIR") or core.default_studio_dir()


def log(msg):
    try:
        os.makedirs(data_dir(), exist_ok=True)
        with open(os.path.join(data_dir(), "host.log"), "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except OSError:
        pass


# --------------------------------------------------------------------------- protocol
def read_message(stream):
    raw = stream.read(4)
    if not raw:
        return None
    if len(raw) < 4:
        raise ValueError("en-tête tronqué")
    n = struct.unpack("<I", raw)[0]
    if n > MAX_IN:
        raise ValueError("message trop gros")
    data = b""
    while len(data) < n:
        chunk = stream.read(n - len(data))
        if not chunk:
            raise ValueError("message tronqué")
        data += chunk
    return json.loads(data.decode("utf-8"))


def encode_message(obj):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_OUT:
        data = json.dumps({"ok": False, "code": "TOO_BIG", "error": "Réponse trop volumineuse"}).encode("utf-8")
    return struct.pack("<I", len(data)) + data


def write_message(stream, obj):
    stream.write(encode_message(obj))
    stream.flush()


# --------------------------------------------------------------------------- validation
class Invalid(core.CoreError):
    def __init__(self, msg):
        super().__init__("INVALID", msg)


RANGES = {  # key: (min, max, label)
    "nozzle_min": (150, 450, "Température buse min"), "nozzle_max": (150, 450, "Température buse max"),
    "nozzle_temp": (150, 450, "Température buse"), "nozzle_temp_initial": (150, 450, "Température buse 1re couche"),
    "bed_min": (0, 150, "Plateau min"), "bed_max": (0, 150, "Plateau max"), "bed_temp": (0, 150, "Plateau"),
    "density": (0.5, 3500, "Densité"), "diameter": (1.0, 3.5, "Diamètre"),
    "flow_ratio": (0.5, 1.5, "Ratio de débit"), "max_volumetric_speed": (1, 100, "Débit volumétrique max"),
    "softening_temp": (30, 400, "Température de ramollissement"), "chamber_temp": (0, 90, "Température caisson"),
    "k_value": (0, 2, "Pressure advance (K)"), "cost_per_kg": (0, 10000, "Prix au kg"),
}


def _num(v, key):
    lo, hi, label = RANGES[key]
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise Invalid("%s : valeur invalide" % label)
    if isinstance(v, str):
        v = v.strip().replace(",", ".")
        if not re.match(r"^-?\d+(\.\d+)?$", v):
            raise Invalid("%s : « %s » n'est pas un nombre" % (label, v))
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise Invalid("%s : valeur invalide" % label)
    if not (lo <= f <= hi):
        raise Invalid("%s : %s hors limites (%s à %s)" % (label, core.num(f), lo, hi))
    return f


def _str(v, label, maxlen=200, required=True):
    if v is None or v == "":
        if required:
            raise Invalid("%s manquant" % label)
        return None
    if not isinstance(v, str) or len(v) > maxlen or any(ord(c) < 32 for c in v):
        raise Invalid("%s invalide" % label)
    return v


def _bool(v):
    return v is True


def parse_filament(req, tree):
    """Validate a dry_run/create request -> arguments for core.prepare plus options."""
    if not isinstance(req, dict):
        raise Invalid("requête invalide")
    uid = req.get("uid") or tree.active_uid()
    if not core.UID_RE.match(uid):
        raise Invalid("Identifiant utilisateur invalide")
    printer = _str(req.get("printer"), "Imprimante", 120)
    base = _str(req.get("base"), "Preset de base", 160)
    vendor = _str(req.get("vendor"), "Marque", 64)
    ftype = _str(req.get("type"), "Type", 16)
    serial = _str(req.get("serial"), "Série", 64)
    vals = req.get("values") or {}
    if not isinstance(vals, dict):
        raise Invalid("valeurs invalides")
    unknown = set(vals) - set(RANGES) - {"color"}
    if unknown:
        raise Invalid("Champs inconnus : %s" % ", ".join(sorted(unknown)))
    v = {k: _num(vals.get(k), k) for k in RANGES}
    color = vals.get("color")
    if color not in (None, ""):
        if not isinstance(color, str) or not re.match(r"^#?[0-9A-Fa-f]{6}$", color.strip()):
            raise Invalid("Couleur invalide (format #RRGGBB attendu)")
        color = color.strip()
    else:
        color = None
    opts = req.get("options") or {}
    if not isinstance(opts, dict):
        raise Invalid("options invalides")
    src = _str(req.get("source_url"), "URL source", 300, required=False)
    if src and not re.match(r"^https?://", src):
        raise Invalid("URL source invalide")

    if (v["nozzle_min"] is None) != (v["nozzle_max"] is None):
        raise Invalid("Donne la température buse min ET max (ou aucune)")
    if v["nozzle_min"] is not None and v["nozzle_min"] > v["nozzle_max"]:
        raise Invalid("Température buse min > max")
    if v["bed_min"] is not None and v["bed_max"] is not None and v["bed_min"] > v["bed_max"]:
        raise Invalid("Plateau min > max")

    rec = {"temp_min": v["nozzle_min"], "temp_max": v["nozzle_max"],
           "bed_temp_min": v["bed_min"], "bed_temp_max": v["bed_max"],
           "density": v["density"], "flow_ratio": v["flow_ratio"],
           "max_volumetric_speed": v["max_volumetric_speed"], "softening_temp": v["softening_temp"],
           "chamber_temp": v["chamber_temp"], "k_value": v["k_value"], "rgb": color}
    return {"uid": uid, "printer": printer, "base": base, "vendor": vendor, "type": ftype,
            "serial": serial, "rec": rec, "v": v, "with_k": _bool(opts.get("with_k")),
            "close_studio": _bool(opts.get("close_studio")), "relaunch": _bool(opts.get("relaunch")),
            "studio_exe": _str(opts.get("studio_exe"), "Chemin Studio", 260, required=False),
            "source_url": src}


def build_plan(tree, f):
    p = tree.resolve_printer(f["printer"], f["uid"])
    idx = tree.index(p["vendor"])
    if f["base"] not in idx.by_name:
        raise core.CoreError("BASE_UNKNOWN", "Preset de base introuvable : %s" % f["base"])
    base_cfg = idx.flatten(f["base"])
    bn = base_cfg.get("nozzle_temperature") or ["220"]
    try:
        base_nozzle = float(bn[0] if isinstance(bn, list) else bn)
    except ValueError:
        base_nozzle = 220.0
    v = f["v"]
    ov, notes = core.build_overrides(f["rec"], nozzle=v["nozzle_temp"], nozzle_initial=v["nozzle_temp_initial"],
                                     bed_temp=v["bed_temp"], cost=v["cost_per_kg"],
                                     base_nozzle=base_nozzle, with_k=f["with_k"])
    if v["diameter"] is not None and abs(v["diameter"] - 1.75) > 0.01:
        notes.append("Diamètre %s mm ≠ 1,75 mm : la valeur du preset de base est conservée." % core.num(v["diameter"]))
    if f["source_url"]:
        ov["filament_notes"] = "Importé depuis %s" % f["source_url"]
    plan = core.prepare(tree, f["uid"], f["vendor"], f["type"], f["serial"], f["base"], f["printer"], ov, notes)
    return plan


def plan_summary(plan, with_text=True):
    d = {"name": plan.name, "alias": plan.alias, "filament_id": plan.filament_id, "printer": plan.printer,
         "base": plan.base, "uid": plan.uid, "json_path": plan.json_path, "keys": len(plan.cfg),
         "variants": plan.nvar, "diff": plan.diff, "warnings": plan.warnings,
         "conflicts": core.find_conflicts(plan)}
    if with_text:
        d["json"] = plan.text
    return d


# --------------------------------------------------------------------------- commands
def cmd_ping(req, tree):
    return {"version": VERSION, "studio_dir": tree.dir, "studio_found": os.path.isdir(tree.dir),
            "system_found": bool(tree.vendors()), "python": sys.version.split()[0], "os": os.name}


def cmd_list_uids(req, tree):
    return tree.list_uids()


def cmd_list_printers(req, tree):
    uid = req.get("uid") or None
    if uid and not core.UID_RE.match(uid):
        raise Invalid("Identifiant utilisateur invalide")
    return {"printers": tree.list_printers(uid)}


def cmd_list_bases(req, tree):
    printer = _str(req.get("printer"), "Imprimante", 120)
    ftype = _str(req.get("type"), "Type", 16, required=False)
    hint = _str(req.get("hint"), "Indice", 200, required=False) or ""
    uid = req.get("uid") or None
    if uid and not core.UID_RE.match(uid):
        raise Invalid("Identifiant utilisateur invalide")
    return tree.list_bases(printer, ftype, hint, uid)


def cmd_studio_state(req, tree):
    return studio_win.state()


def cmd_dry_run(req, tree):
    f = parse_filament(req, tree)
    return plan_summary(build_plan(tree, f))


def cmd_create(req, tree):
    f = parse_filament(req, tree)
    plan = build_plan(tree, f)
    conflicts = core.find_conflicts(plan)
    if conflicts:
        raise core.CoreError("EXISTS", "Un filament « %s » existe déjà. Change la série (ou supprime l'ancien "
                                       "depuis Bambu Studio)." % plan.name, conflicts=conflicts)
    st = studio_win.state()
    exe = studio_win.find_exe(f["studio_exe"]) if f["studio_exe"] else None
    was_running = st["running"]
    if was_running:
        exe = exe or st.get("exe")
        if not f["close_studio"]:
            raise core.CoreError("STUDIO_RUNNING", "Bambu Studio est ouvert : il doit être fermé pendant l'écriture.",
                                 dirty=st["dirty"], title_known=st["title_known"], titles=st["titles"])
        ok, msg, ex2 = studio_win.close_if_clean()
        exe = exe or ex2
        if not ok:
            raise core.CoreError("STUDIO_NOT_CLOSED", msg, dirty=st["dirty"])
        if studio_win.state()["running"]:
            raise core.CoreError("STUDIO_NOT_CLOSED", "Bambu Studio tourne encore. Rien n'a été écrit.")
    bk = core.backup(plan, os.path.join(data_dir(), "backups"))
    core.write(plan)
    if core.load_json(plan.json_path).get("name") != plan.name:
        raise core.CoreError("WRITE", "Relecture du fichier écrit incorrecte.")
    log("created %r uid=%s backup=%s" % (plan.name, plan.uid, bk))
    res = plan_summary(plan, with_text=False)
    res.update({"backup": bk, "studio_was_running": was_running, "relaunched": False})
    if f["relaunch"]:
        ok, msg = studio_win.launch(exe or studio_win.find_exe())
        res.update({"relaunched": ok, "relaunch_message": msg})
    return res


def cmd_status(req, tree):
    uid = req.get("uid") or tree.active_uid()
    if not core.UID_RE.match(uid):
        raise Invalid("Identifiant utilisateur invalide")
    name = _str(req.get("name"), "Nom", 200)
    if any(c in core.WIN_FORBIDDEN_CHARS - {":"} for c in name) or ".." in name:
        raise Invalid("Nom invalide")
    r = core.status(tree, uid, name)
    r["studio_running"] = studio_win.state()["running"]
    return r


COMMANDS = {"ping": cmd_ping, "list_uids": cmd_list_uids, "list_printers": cmd_list_printers,
            "list_bases": cmd_list_bases, "studio_state": cmd_studio_state, "dry_run": cmd_dry_run,
            "create": cmd_create, "status": cmd_status}


def handle(req, tree=None):
    tree = tree or core.StudioTree(studio_dir())
    try:
        if not isinstance(req, dict) or req.get("cmd") not in COMMANDS:
            raise Invalid("Commande inconnue")
        res = COMMANDS[req["cmd"]](req, tree)
        res = dict(res)
        res["ok"] = True
        return res
    except core.CoreError as e:
        out = {"ok": False, "code": e.code, "error": e.message}
        out.update(e.extra)
        return out
    except Exception as e:  # pragma: no cover — safety net
        log("ERROR %s\n%s" % (e, traceback.format_exc()))
        return {"ok": False, "code": "INTERNAL", "error": "Erreur interne : %s" % e}


def main():
    if os.name == "nt":
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        print(json.dumps(handle({"cmd": "ping"}), ensure_ascii=True, indent=2))
        return
    inp, out = sys.stdin.buffer, sys.stdout.buffer
    while True:
        try:
            req = read_message(inp)
        except Exception as e:
            write_message(out, {"ok": False, "code": "PROTOCOL", "error": str(e)})
            return
        if req is None:
            return
        write_message(out, handle(req))


if __name__ == "__main__":
    main()
