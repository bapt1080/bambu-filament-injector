"""Parity with the original skill scripts (bambu_create_filament.py / fetch_3dfp.py)."""
import json, os, subprocess, sys
import bambu_core as core
from conftest import FIX, UID

ORIG = os.path.join(FIX, "original")


def run_orig(args, cwd):
    return subprocess.run([sys.executable] + args, cwd=cwd, capture_output=True, text=True, check=True)


def test_overrides_parity(tmp_path):
    out = tmp_path / "ov.json"
    run_orig([os.path.join(ORIG, "fetch_3dfp.py"), "--manual", "--temp", "195-220", "--bed", "50-65",
              "--density", "1.21", "--flow", "0.96", "--mvs", "22", "--soft", "54", "--rgb", "FFFFFF",
              "--k", "0.025", "--cost", "15.33", "--dry", "50/12", "-o", str(out)], str(tmp_path))
    orig = {k: v for k, v in json.load(open(out)).items() if not k.startswith("_")}
    rec = {"temp_min": 195.0, "temp_max": 220.0, "bed_temp_min": 50.0, "bed_temp_max": 65.0, "density": 1.21,
           "flow_ratio": 0.96, "max_volumetric_speed": 22.0, "softening_temp": 54.0, "rgb": "FFFFFF",
           "k_value": 0.025, "dry_temp_max": "50", "dry_time": "12"}
    ours, notes = core.build_overrides(rec, cost=15.33, base_nozzle=220)
    assert ours == orig
    # with K
    run_orig([os.path.join(ORIG, "fetch_3dfp.py"), "--manual", "--temp", "195-220", "--k", "0.025", "--with-k",
              "-o", str(out)], str(tmp_path))
    orig = {k: v for k, v in json.load(open(out)).items() if not k.startswith("_")}
    ours, _ = core.build_overrides({"temp_min": 195.0, "temp_max": 220.0, "k_value": 0.025}, with_k=True)
    assert ours == orig


def test_preset_file_parity(studio, tree, tmp_path):
    ov = {"nozzle_temperature_range_low": ["195"], "nozzle_temperature_range_high": ["220"],
          "nozzle_temperature": "220", "nozzle_temperature_initial_layer": "220",
          "hot_plate_temp": ["60"], "filament_density": ["1.21"], "filament_flow_ratio": "0.96",
          "filament_max_volumetric_speed": "22", "default_filament_colour": ["#FFFFFF"]}
    ovf = tmp_path / "ov.json"
    json.dump(ov, open(ovf, "w"))
    bk = tmp_path / "bk"
    for base, printer, serial in [("Generic PLA @BBL P2S", "Bambu Lab P2S 0.4 nozzle", "Plus Two"),
                                  ("Generic PETG HF @BBL P2S 0.4 nozzle", "Bambu Lab P2S 0.4 nozzle", "HF"),
                                  ("Generic PLA @BBL A1", "Bambu Lab A1 0.4 nozzle", "Basic")]:
        r = run_orig([os.path.join(ORIG, "bambu_create_filament.py"), "--vendor", "ACME", "--type",
                      base.split()[1], "--serial", serial, "--base", base, "--printer", printer,
                      "--overrides-json", str(ovf), "--studio-dir", studio, "--backup-dir", str(bk), "--dry-run"],
                     str(tmp_path))
        plan = core.prepare(tree, UID, "ACME", base.split()[1], serial, base, printer, ov)
        orig_bytes = open(os.path.join(bk, "dryrun", plan.name + ".json"), "rb").read()
        out = tmp_path / "ours.json"
        core.write_crlf(str(out), plan.text)
        assert open(out, "rb").read() == orig_bytes, base
