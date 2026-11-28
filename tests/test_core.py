"""Host-logic tests against a fake %APPDATA%/BambuStudio built from the real BBL profiles."""
import hashlib, json, os, re
import pytest
import bambu_core as core
import bambu_host as host
import studio_win
from conftest import make_tree, UID

P2S = "Bambu Lab P2S 0.4 nozzle"
VALUES = {"nozzle_min": 195, "nozzle_max": 220, "bed_min": 50, "bed_max": 65, "density": 1.21,
          "flow_ratio": 0.96, "max_volumetric_speed": 22, "softening_temp": 54, "k_value": 0.025,
          "color": "#FFFFFF", "cost_per_kg": 15.33, "diameter": 1.75}


def req(cmd="dry_run", **kw):
    r = {"cmd": cmd, "printer": P2S, "base": "Generic PLA @BBL P2S", "vendor": "SUNLU", "type": "PLA",
         "serial": "Plus 2-0", "values": dict(VALUES), "source_url": "https://3dfilamentprofiles.com/filament/details/479"}
    r.update(kw)
    return r


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("BFI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(studio_win, "state", lambda: {"running": False, "pids": [], "titles": [], "dirty": False,
                                                       "title_known": True, "exe": None})


def snapshot(d):
    out = {}
    for root, _, files in os.walk(d):
        for f in files:
            p = os.path.join(root, f)
            out[os.path.relpath(p, d)] = open(p, "rb").read()
    return out


# ------------------------------------------------------------------ lists
def test_list_printers_and_uids(tree):
    names = [p["name"] for p in tree.list_printers()]
    assert P2S in names and "Bambu Lab X1 Carbon 0.4 nozzle" in names
    assert all(p["kind"] == "system" for p in tree.list_printers())
    u = tree.list_uids()
    assert u["active"] == UID and u["uids"][0]["custom_filaments"] == 8


def test_user_printer_maps_to_system(tree, studio):
    md = os.path.join(studio, "user", UID, "machine")
    os.makedirs(md)
    json.dump({"name": "Ma P2S", "inherits": P2S, "from": "User"}, open(os.path.join(md, "Ma P2S.json"), "w"))
    p = tree.resolve_printer("Ma P2S")
    assert p["kind"] == "user" and p["system_name"] == P2S


@pytest.mark.parametrize("ftype,hint,expected", [
    ("PLA", "", "Generic PLA @BBL P2S"),
    ("PLA", "PLA+/Pro 2.0", "Generic PLA @BBL P2S"),
    ("PLA", "Silk", "Generic PLA Silk @BBL P2S"),
    ("PLA", "High Speed", "Generic PLA High Speed @BBL P2S"),
    ("PETG", "", "Generic PETG @BBL P2S"),
    ("PETG", "PETG HF", "Generic PETG HF @BBL P2S 0.4 nozzle"),
    ("ABS", "", "Generic ABS @BBL P2S"),
    ("TPU", "", "Generic TPU @BBL P2S"),
    ("PLA-CF", "", "Generic PLA-CF @BBL P2S"),
    ("ASA-AERO", "", "Generic ASA @BBL P2S"),  # no Generic ASA-AERO: fall back to a close type? see test
])
def test_guess_base(tree, ftype, hint, expected):
    r = tree.list_bases(P2S, ftype, hint)
    names = [b["name"] for b in r["bases"]]
    assert r["suggested"] in names
    if ftype != "ASA-AERO":
        assert r["suggested"] == expected
    assert sum(b["suggested"] for b in r["bases"]) == 1


def test_bases_all_compatible(tree):
    r = tree.list_bases(P2S, "PLA")
    assert len(r["bases"]) > 50
    idx = tree.index("BBL")
    for b in r["bases"]:
        assert P2S in idx.flatten(b["name"])["compatible_printers"]


# ------------------------------------------------------------------ AMS rules
def check_ams_rules(cfg, name, printer, alias, all_ids_other):
    assert cfg["inherits"] == ""
    assert re.match(r"^P[0-9a-f]{7}$", cfg["filament_id"])
    assert cfg["filament_id"] not in all_ids_other
    assert printer in cfg["compatible_printers"] and cfg["compatible_printers"] == [printer]
    assert cfg["name"] == name == "%s @%s" % (alias, printer)
    assert cfg["from"] == "User"
    assert cfg["filament_settings_id"] == [name]
    v = cfg["filament_vendor"][0]
    assert v and v not in ("Bambu", "Generic")
    assert cfg["filament_type"][0] in core.FILAMENT_TYPES
    assert re.match(r"^\d+\.\d+\.\d+\.\d+$", cfg["version"])


def test_dry_run_satisfies_ams_rules(tree):
    r = host.handle(req(), tree)
    assert r["ok"], r
    cfg = json.loads(r["json"])
    idx = tree.index("BBL")
    other = set(core.all_filament_ids(idx, tree.user_filament_dir(UID)))
    check_ams_rules(cfg, r["name"], P2S, "SUNLU PLA Plus 2-0", other)
    assert r["name"] == "SUNLU PLA Plus 2-0 @Bambu Lab P2S 0.4 nozzle"
    assert cfg["filament_id"] == "P" + hashlib.md5(("SUNLU PLA Plus 2-0@" + UID).encode()).hexdigest()[:7]
    assert cfg["version"] == "2.9.0.89"
    # valeurs
    assert cfg["nozzle_temperature_range_low"] == ["195"] and cfg["nozzle_temperature_range_high"] == ["220"]
    assert cfg["nozzle_temperature"] == ["220"] * 3          # base default (220) clamped into the range
    assert cfg["hot_plate_temp"] == ["60"] and cfg["textured_plate_temp_initial_layer"] == ["60"]
    assert cfg["filament_density"] == ["1.21"] and cfg["filament_flow_ratio"] == ["0.96"] * 3
    assert cfg["filament_max_volumetric_speed"] == ["22"] * 3
    assert cfg["temperature_vitrification"] == ["54"] and cfg["default_filament_colour"] == ["#FFFFFF"]
    assert cfg["filament_cost"] == ["15.33"]
    assert cfg["filament_notes"].startswith("Importé depuis https://3dfilamentprofiles.com/")
    # no pressure advance by default
    assert cfg["enable_pressure_advance"] == ["0"] and cfg["pressure_advance"] == ["0.02"]
    # dict is sorted
    assert list(cfg) == sorted(cfg)


def test_variant_lengths_consistent(tree):
    r = host.handle(req(), tree)
    cfg = json.loads(r["json"])
    base = tree.index("BBL").flatten("Generic PLA @BBL P2S")
    nvar = len(base["filament_extruder_variant"])
    assert nvar == 3 and r["variants"] == 3
    for k, v in base.items():
        if isinstance(v, list) and k in cfg and k not in ("compatible_printers", "filament_settings_id"):
            assert len(cfg[k]) == len(v), k
    for k, v in cfg.items():  # no per-variant key is truncated
        if isinstance(v, list) and len(v) not in (0, 1, nvar) and k in base:
            assert len(v) == len(base[k]), k


def test_with_k(tree):
    r = host.handle(req(options={"with_k": True}), tree)
    cfg = json.loads(r["json"])
    assert cfg["pressure_advance"] == ["0.025"] and cfg["enable_pressure_advance"] == ["1"]
    v = dict(VALUES, k_value=1.5)
    r = host.handle(req(values=v, options={"with_k": True}), tree)
    assert json.loads(r["json"])["enable_pressure_advance"] == ["0"]
    assert any("K" in w for w in r["warnings"])


def test_explicit_nozzle_and_bed(tree):
    v = dict(VALUES, nozzle_temp=210, bed_temp=55)
    cfg = json.loads(host.handle(req(values=v), tree)["json"])
    assert cfg["nozzle_temperature"] == ["210"] * 3 and cfg["nozzle_temperature_initial_layer"] == ["210"] * 3
    assert cfg["hot_plate_temp"] == ["55"]


def test_diameter_warning(tree):
    r = host.handle(req(values=dict(VALUES, diameter=2.85)), tree)
    assert r["ok"] and any("2.85" in w for w in r["warnings"])
    assert json.loads(r["json"])["filament_diameter"] == ["1.75"]


# ------------------------------------------------------------------ write
def test_create_writes_exact_files(tree, studio, tmp_path):
    before = snapshot(studio)
    r = host.handle(req("create"), tree)
    assert r["ok"], r
    after = snapshot(studio)
    new = set(after) - set(before)
    base_rel = os.path.join("user", UID, "filament", "base", r["name"])
    assert new == {base_rel + ".json", base_rel + ".info"}
    for k in before:
        assert before[k] == after[k], "existing file was modified: " + k
    raw = after[base_rel + ".json"]
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    txt = raw.decode("utf-8").replace("\r\n", "\n")
    cfg = json.loads(txt)
    assert txt == json.dumps(dict(sorted(cfg.items())), indent=4, ensure_ascii=False) + "\n"
    info = after[base_rel + ".info"].decode()
    assert re.match(r"^sync_info = \r\nuser_id = \r\nsetting_id = \r\nbase_id = \r\nupdated_time = \d{10}\r\n$", info)
    # backup
    bk = r["backup"]
    assert bk.startswith(str(tmp_path / "data" / "backups"))
    assert snapshot(bk) == {os.path.relpath(k, os.path.join("user", UID, "filament")): v
                            for k, v in before.items() if k.startswith(os.path.join("user", UID, "filament"))}


def test_create_refuses_duplicate(tree):
    assert host.handle(req("create"), tree)["ok"]
    r = host.handle(req("create"), tree)
    assert not r["ok"] and r["code"] == "EXISTS"
    d = host.handle(req(), tree)
    assert d["ok"] and d["conflicts"]


def test_existing_snapshot_name_conflict(tree):
    r = host.handle(req("create", vendor="eSUN", serial="Silk"), tree)
    assert r["code"] == "EXISTS"


def test_filament_id_reused_for_other_printer(tree):
    idx = tree.index("BBL")
    ids = core.all_filament_ids(idx, tree.user_filament_dir(UID))
    esun = [f for f, n in ids.items() if "eSUN PLA Silk" in n][0]
    r = host.handle(req(vendor="eSUN", serial="Silk", printer="Bambu Lab P2S 0.6 nozzle"), tree)
    assert r["ok"], r
    assert r["filament_id"] == esun


def test_filament_id_collision_suffix():
    h = "ACME PLA X@1"
    first = "P" + hashlib.md5(h.encode()).hexdigest()[:7]
    second = "P" + hashlib.md5((h + "#1").encode()).hexdigest()[:7]
    assert core.make_filament_id("ACME PLA X", "1", {first: {"other"}}) == second


def test_default_uid_without_suffix(tmp_path):
    sd = make_tree(str(tmp_path / "R2"), with_user_snapshot=False, uid="default")
    t = core.StudioTree(sd)
    r = host.handle(req(uid="default"), t)
    assert r["ok"], r
    assert r["filament_id"] == "P" + hashlib.md5(b"SUNLU PLA Plus 2-0").hexdigest()[:7]


def test_flat_system_layout(tmp_path):
    sd = make_tree(str(tmp_path / "R3"), flat=True)
    r = host.handle(req(), core.StudioTree(sd))
    assert r["ok"], r


def test_status_after_sync(tree, studio):
    r = host.handle(req("create"), tree)
    s = host.handle({"cmd": "status", "uid": UID, "name": r["name"]}, tree)
    assert s["ok"] and s["json_exists"] and s["json_valid"] and not s["synced"]
    ip = r["json_path"][:-5] + ".info"
    txt = open(ip, encoding="utf-8").read().replace("setting_id = ", "setting_id = PFUS201a45dd51e67d")
    open(ip, "w", encoding="utf-8").write(txt)
    s = host.handle({"cmd": "status", "uid": UID, "name": r["name"]}, tree)
    assert s["synced"] and s["setting_id"] == "PFUS201a45dd51e67d"


# ------------------------------------------------------------------ Studio running
def test_studio_running_refused(tree, studio, monkeypatch):
    monkeypatch.setattr(studio_win, "state", lambda: {"running": True, "pids": [1], "titles": ["Bambu Studio"],
                                                       "dirty": False, "title_known": True, "exe": None})
    before = snapshot(studio)
    r = host.handle(req("create"), tree)
    assert r["code"] == "STUDIO_RUNNING" and r["dirty"] is False
    assert snapshot(studio) == before


def test_studio_dirty_never_closed(tree, studio, monkeypatch):
    st = {"running": True, "pids": [1], "titles": ["projet.3mf* - Bambu Studio"], "dirty": True,
          "title_known": True, "exe": None}
    monkeypatch.setattr(studio_win, "state", lambda: st)
    called = []
    monkeypatch.setattr(studio_win, "_ps", lambda *a, **k: called.append(a) or "")
    before = snapshot(studio)
    r = host.handle(req("create", options={"close_studio": True}), tree)
    assert r["code"] == "STUDIO_NOT_CLOSED"
    assert called == []                       # no close command was sent
    assert snapshot(studio) == before


def test_studio_unknown_title_never_closed(monkeypatch):
    monkeypatch.setattr(studio_win, "state", lambda: {"running": True, "pids": [1], "titles": [""], "dirty": False,
                                                       "title_known": False, "exe": None})
    monkeypatch.setattr(studio_win, "_ps", lambda *a, **k: pytest.fail("ne doit pas fermer"))
    ok, msg, _ = studio_win.close_if_clean()
    assert not ok


def test_close_then_write_then_relaunch(tree, studio, monkeypatch):
    states = iter([{"running": True, "pids": [1], "titles": ["Bambu Studio"], "dirty": False, "title_known": True, "exe": "C:/x/bambu-studio.exe"}])
    monkeypatch.setattr(studio_win, "state", lambda: next(states, {"running": False, "pids": [], "titles": [], "dirty": False, "title_known": True, "exe": None}))
    monkeypatch.setattr(studio_win, "close_if_clean", lambda: (True, "fermé", "C:/x/bambu-studio.exe"))
    launched = []
    monkeypatch.setattr(studio_win, "launch", lambda exe: launched.append(exe) or (True, "relancé"))
    r = host.handle(req("create", options={"close_studio": True, "relaunch": True}), tree)
    assert r["ok"] and r["relaunched"] and r["studio_was_running"]
    assert launched == ["C:/x/bambu-studio.exe"]
    assert os.path.exists(r["json_path"])


# ------------------------------------------------------------------ strict validation
@pytest.mark.parametrize("patch,code", [
    ({"vendor": "Bambu"}, "INVALID"), ({"vendor": "generic"}, "INVALID"), ({"vendor": "123"}, "INVALID"),
    ({"serial": "..\\..\\evil"}, "INVALID"), ({"serial": "a/b"}, "INVALID"), ({"serial": "x@y"}, "INVALID"),
    ({"serial": "2.0"}, "INVALID"), ({"serial": "   "}, "INVALID"), ({"serial": "a\nb"}, "INVALID"),
    ({"type": "WOOD"}, "INVALID"), ({"uid": "../.."}, "INVALID"), ({"uid": "999"}, "UID_UNKNOWN"),
    ({"printer": "Imaginaire"}, "PRINTER_UNKNOWN"), ({"base": "Nope"}, "BASE_UNKNOWN"),
    ({"base": "Generic PLA @BBL A1"}, "BASE_INCOMPATIBLE"),
    ({"values": {"nozzle_min": 100, "nozzle_max": 220}}, "INVALID"),
    ({"values": {"nozzle_min": 230, "nozzle_max": 220}}, "INVALID"),
    ({"values": {"nozzle_min": 200}}, "INVALID"),
    ({"values": {"density": "abc"}}, "INVALID"),
    ({"values": {"evil_key": 1}}, "INVALID"),
    ({"values": {"color": "red"}}, "INVALID"),
    ({"values": {"flow_ratio": True}}, "INVALID"),
    ({"source_url": "javascript:alert(1)"}, "INVALID"),
    ({"vendor": "x" * 80}, "INVALID"),
])
def test_validation(tree, studio, patch, code):
    before = snapshot(studio)
    r = host.handle(req("create", **patch), tree)
    assert not r["ok"] and r["code"] == code, r
    assert snapshot(studio) == before


def test_unknown_command(tree):
    assert host.handle({"cmd": "rm"}, tree)["code"] == "INVALID"
    assert host.handle(["x"], tree)["code"] == "INVALID"


def test_status_rejects_traversal(tree):
    r = host.handle({"cmd": "status", "uid": UID, "name": "..\\..\\x"}, tree)
    assert not r["ok"]


def test_comma_decimal_strings(tree):
    r = host.handle(req(values=dict(VALUES, density="1,21", flow_ratio="0,96")), tree)
    cfg = json.loads(r["json"])
    assert cfg["filament_density"] == ["1.21"] and cfg["filament_flow_ratio"] == ["0.96"] * 3
