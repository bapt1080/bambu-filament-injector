import os, sys, shutil, json
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = os.path.join(ROOT, "host")
FIX = os.path.join(ROOT, "tests", "fixtures")
sys.path.insert(0, HOST)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from fetch_bbl_profiles import ensure_bbl_profiles  # noqa: E402

# Fictional id (not a real Bambu account).
UID = "1000000001"

# Demo custom filaments generated in the fake user folder.
SYNTHETIC_USER = [
    ("eSUN", "PLA", "Silk"),
    ("eSUN", "PLA", "basic"),
    ("eSUN", "PETG", "Basic"),
    ("ACME", "PLA", "Basic"),
    ("TESTCO", "PETG", "Basic"),
    ("TESTCO", "PLA", "Silk"),
    ("DEMO", "ABS", "Basic"),
    ("DEMO", "PLA", "HS"),
]


def _write_synthetic_user(sd, uid):
    """Create synthetic custom presets (not a copy of a real user folder)."""
    import bambu_core as core
    tree = core.StudioTree(sd)
    bases = {
        "PLA": "Generic PLA @BBL P2S",
        "PETG": "Generic PETG @BBL P2S",
        "ABS": "Generic ABS @BBL P2S",
    }
    printer = "Bambu Lab P2S 0.4 nozzle"
    for vendor, ftype, serial in SYNTHETIC_USER:
        plan = core.prepare(tree, uid, vendor, ftype, serial, bases[ftype], printer, {})
        core.write(plan)


def make_tree(dst, with_user_snapshot=True, uid=UID, flat=False):
    """Fake %APPDATA%/BambuStudio. BBL system profiles are fetched (AGPL-3.0, not in the repo)."""
    sd = os.path.join(dst, "BambuStudio")
    sysd = os.path.join(sd, "system")
    src = ensure_bbl_profiles(ROOT)
    shutil.copytree(src, sysd)
    if flat:  # variant: flat filament folder
        fd = os.path.join(sysd, "BBL", "filament")
        for root, _, files in list(os.walk(fd)):
            if root != fd:
                for f in files:
                    shutil.move(os.path.join(root, f), os.path.join(fd, f))
    ud = os.path.join(sd, "user", uid)
    if with_user_snapshot:
        os.makedirs(os.path.join(ud, "filament", "base"), exist_ok=True)
        with open(os.path.join(sd, "BambuStudio.conf"), "w") as f:
            json.dump({"app": {"preset_folder": uid}}, f)
        _write_synthetic_user(sd, uid)
    else:
        os.makedirs(os.path.join(ud, "filament"))
        with open(os.path.join(sd, "BambuStudio.conf"), "w") as f:
            json.dump({"app": {"preset_folder": uid}}, f)
    return sd


@pytest.fixture
def studio(tmp_path):
    return make_tree(str(tmp_path / "Roaming"))


@pytest.fixture
def tree(studio):
    import bambu_core
    return bambu_core.StudioTree(studio)
