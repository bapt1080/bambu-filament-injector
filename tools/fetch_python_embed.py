#!/usr/bin/env python3
"""Download the official embedded Python (python.org) and verify its SHA-256."""
import hashlib, json, os, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def meta(root=ROOT):
    with open(os.path.join(root, "vendor", "python_embed.json"), encoding="utf-8") as f:
        return json.load(f)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_python_embed(root=ROOT):
    info = meta(root)
    dest = os.path.join(root, "vendor", info["name"])
    if os.path.isfile(dest) and sha256(dest) == info["sha256"]:
        return dest
    os.makedirs(os.path.join(root, "vendor"), exist_ok=True)
    tmp = dest + ".part"
    print("Downloading %s …" % info["url"], file=sys.stderr)
    urllib.request.urlretrieve(info["url"], tmp)
    got = sha256(tmp)
    if got != info["sha256"]:
        os.remove(tmp)
        raise SystemExit("Unexpected SHA-256 for %s: %s" % (info["name"], got))
    os.replace(tmp, dest)
    return dest


if __name__ == "__main__":
    p = ensure_python_embed()
    print(p)
