"""Consistency of the extension, host, and installer."""
import base64, hashlib, json, os, re
from conftest import ROOT

EXT = os.path.join(ROOT, "extension")


def ext_id(key_b64):
    h = hashlib.sha256(base64.b64decode(key_b64)).hexdigest()[:32]
    return "".join(chr(ord("a") + int(c, 16)) for c in h)


def test_ids_consistent():
    m = json.load(open(os.path.join(EXT, "manifest.json"), encoding="utf-8"))
    eid = ext_id(m["key"])
    ps1 = open(os.path.join(ROOT, "windows", "install.ps1"), encoding="utf-8-sig").read()
    assert re.search(r"\$ExtensionId = '%s'" % eid, ps1)
    host_name = re.search(r"\$HostName\s+= '([^']+)'", ps1).group(1)
    assert host_name == "com.bapt.bambu_filament_injector"
    assert "const HOST = '%s'" % host_name in open(os.path.join(EXT, "background.js")).read()
    un = open(os.path.join(ROOT, "windows", "uninstall.ps1"), encoding="utf-8-sig").read()
    assert host_name in un


def test_python_zip_hash():
    """The python.org zip is downloaded on demand (not in the repo); SHA and names must match."""
    import sys
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from fetch_python_embed import ensure_python_embed, meta
    info = meta(ROOT)
    ps1 = open(os.path.join(ROOT, "windows", "install.ps1"), encoding="utf-8-sig").read()
    name = re.search(r"\$PyZipName\s+= '([^']+)'", ps1).group(1)
    sha = re.search(r"\$PyZipSha\s+= '([0-9a-f]{64})'", ps1).group(1)
    assert name == info["name"] and sha == info["sha256"]
    path = ensure_python_embed(ROOT)
    data = open(path, "rb").read()
    assert hashlib.sha256(data).hexdigest() == sha


def test_manifest_key_is_public_rsa():
    """The manifest key is the PUBLIC (SPKI) key that pins the ID; not a private key."""
    m = json.load(open(os.path.join(EXT, "manifest.json"), encoding="utf-8"))
    raw = base64.b64decode(m["key"])
    assert raw[0] == 0x30  # DER SEQUENCE
    assert 250 <= len(raw) <= 400, "a 2048-bit RSA private key is typically > 1 KB"
    # The derived Chrome ID must stay the one registered by the installer
    assert ext_id(m["key"]) == "lffegheepcpkmcjjidmgldlhdajpalcm"


def test_host_uses_stdlib_only():
    import ast, sys
    allowed = set(sys.stdlib_module_names) | {"bambu_core", "studio_win"}
    for f in ("bambu_host.py", "bambu_core.py", "studio_win.py"):
        tree = ast.parse(open(os.path.join(ROOT, "host", f), encoding="utf-8").read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    assert a.name.split(".")[0] in allowed, (f, a.name)
            elif isinstance(n, ast.ImportFrom):
                assert n.module.split(".")[0] in allowed, (f, n.module)


def test_install_ps1_testmode(tmp_path):
    """install.ps1 run with PowerShell 7 (Linux) in test mode: copy, embedded Python, host manifest."""
    import shutil, subprocess, pytest, sys
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from fetch_python_embed import ensure_python_embed
    ensure_python_embed(ROOT)
    pwsh = shutil.which("pwsh") or ("/opt/pwsh/pwsh" if os.path.exists("/opt/pwsh/pwsh") else None)
    if not pwsh:
        pytest.skip("pwsh not installed")
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path))
    p = subprocess.run([pwsh, "-NoProfile", "-File", os.path.join(ROOT, "windows", "install.ps1"),
                        "-NoPause", "-NoBrowser", "-TestMode"], env=env, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stdout + p.stderr
    d = tmp_path / "BambuFilamentInjector"
    m = json.loads((d / "com.bapt.bambu_filament_injector.json").read_text(encoding="utf-8"))
    assert m["type"] == "stdio" and m["allowed_origins"] == ["chrome-extension://lffegheepcpkmcjjidmgldlhdajpalcm/"]
    assert m["path"].endswith("run_host.cmd")
    assert not (d / "com.bapt.bambu_filament_injector.json").read_bytes().startswith(b"\xef\xbb\xbf")
    assert (d / "python" / "python.exe").exists() and (d / "host" / "bambu_host.py").exists()
    assert (d / "extension" / "manifest.json").exists()
    assert (d / "run_host.cmd").read_bytes().count(b"\r\n") == 2
    for f in ("install.ps1", "uninstall.ps1"):
        raw = open(os.path.join(ROOT, "windows", f), "rb").read()
        assert raw.startswith(b"\xef\xbb\xbf"), f + " must be UTF-8 with BOM for PowerShell 5.1"
