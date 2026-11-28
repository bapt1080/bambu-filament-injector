#!/usr/bin/env python3
"""
Fetch the Bambu Studio system profiles (BBL) used only as a test fixture.
They are licensed AGPL-3.0 and are NOT distributed in this repository or in
the user zip: they are taken from a pinned commit of the official
https://github.com/bambulab/BambuStudio repository.
"""
import os, shutil, subprocess, sys, tarfile, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Commit the tests were written against (BBL.json version 02.09.00.89).
BBL_COMMIT = "23a33758933e712c6041e1f8f135f7d6b50004aa"
REPO = "https://github.com/bambulab/BambuStudio.git"
# Optional pre-built tarball (local dev): same content as this commit.
KNOWN_TAR_SHA256 = "29a980adad83624e01bb026c3f51295b5882cf8fe0cbe47bd5596be56df7fff5"


def cache_dir(root=ROOT):
    return os.path.join(root, "tests", "fixtures", ".cache")


def profiles_dir(root=ROOT):
    return os.path.join(cache_dir(root), "system")


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _extract_tar(tar_path, dest):
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    with tarfile.open(tar_path) as t:
        try:
            t.extractall(dest, filter="data")
        except TypeError:
            t.extractall(dest)


def _try_known_tarball(root):
    candidates = []
    env = os.environ.get("BFI_BBL_TAR")
    if env:
        candidates.append(env)
    candidates.append(os.path.join(root, "tests", "fixtures", "bbl_profiles.tar.xz"))
    # optional local tarball (not in the repo)
    for p in candidates:
        if p and os.path.isfile(p) and _sha256(p) == KNOWN_TAR_SHA256:
            return p
    return None


def _clone(dest_parent):
    work = os.path.join(dest_parent, "BambuStudio.git")
    if os.path.isdir(work):
        shutil.rmtree(work)
    # Sparse clone of the pinned commit, only resources/profiles/BBL*.
    subprocess.check_call(
        ["git", "clone", "--filter=blob:none", "--sparse", "--no-checkout", REPO, work],
        stdout=sys.stderr)
    subprocess.check_call(["git", "-C", work, "fetch", "--depth", "1", "origin", BBL_COMMIT],
                          stdout=sys.stderr)
    # Non-cone mode: the pattern list includes a single file (BBL.json),
    # which cone mode rejects ("is not a directory").
    subprocess.check_call(
        ["git", "-C", work, "sparse-checkout", "set", "--no-cone",
         "/resources/profiles/BBL.json", "/resources/profiles/BBL/machine/",
         "/resources/profiles/BBL/filament/"],
        stdout=sys.stderr)
    subprocess.check_call(["git", "-C", work, "checkout", BBL_COMMIT], stdout=sys.stderr)
    src = os.path.join(work, "resources", "profiles")
    dest = os.path.join(dest_parent, "system")
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    shutil.copy2(os.path.join(src, "BBL.json"), os.path.join(dest, "BBL.json"))
    shutil.copytree(os.path.join(src, "BBL"), os.path.join(dest, "BBL"),
                    ignore=shutil.ignore_patterns("*.png", "*.stl", "*.svg"))
    shutil.rmtree(work)


def ensure_bbl_profiles(root=ROOT):
    dest = profiles_dir(root)
    marker = os.path.join(cache_dir(root), "COMMIT")
    if (os.path.isfile(os.path.join(dest, "BBL.json"))
            and os.path.isdir(os.path.join(dest, "BBL", "filament"))
            and os.path.isfile(marker) and open(marker, encoding="utf-8").read().strip() == BBL_COMMIT):
        return dest
    os.makedirs(cache_dir(root), exist_ok=True)
    tar = _try_known_tarball(root)
    if tar:
        print("BBL profiles: verified local tarball (%s)." % tar, file=sys.stderr)
        _extract_tar(tar, dest)
    else:
        print("BBL profiles: cloning BambuStudio @ %s." % BBL_COMMIT, file=sys.stderr)
        _clone(cache_dir(root))
    if not os.path.isfile(os.path.join(dest, "BBL.json")):
        raise SystemExit("Failed: BBL.json not found after fetching profiles.")
    with open(marker, "w", encoding="utf-8") as f:
        f.write(BBL_COMMIT + "\n")
    return dest


if __name__ == "__main__":
    print(ensure_bbl_profiles())
