#!/usr/bin/env python3
"""Build release/BambuFilamentInjector-<version>.zip (the file users download from Releases)."""
import json, os, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_python_embed import ensure_python_embed  # noqa: E402

ensure_python_embed(ROOT)

ver = json.load(open(os.path.join(ROOT, "extension", "manifest.json"), encoding="utf-8"))["version"]
out_dir = os.path.join(ROOT, "release")
os.makedirs(out_dir, exist_ok=True)
out = os.path.join(out_dir, "BambuFilamentInjector-%s.zip" % ver)
top = "BambuFilamentInjector-%s/" % ver
INCLUDE = ["Installer.cmd", "Desinstaller.cmd", "README.md", "README.fr.md", "LICENSE", "CHANGELOG.md",
           "extension", "host", "windows", "vendor"]
SKIP = {"__pycache__", ".pytest_cache"}
# In vendor/, include the Python zip + python_embed.json + README, not .part / .sigstore files.
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for item in INCLUDE:
        p = os.path.join(ROOT, item)
        if not os.path.exists(p):
            if item in ("LICENSE", "CHANGELOG.md"):
                continue
            raise SystemExit("Missing file for the package: " + item)
        if os.path.isfile(p):
            z.write(p, top + item)
            continue
        for root, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if d not in SKIP]
            for f in files:
                if f.endswith((".sigstore", ".pyc", ".part")):
                    continue
                fp = os.path.join(root, f)
                z.write(fp, top + os.path.relpath(fp, ROOT).replace(os.sep, "/"))
print(out, os.path.getsize(out))
