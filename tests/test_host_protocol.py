"""End-to-end native messaging: subprocess, 4-byte little-endian length prefix + JSON."""
import json, os, struct, subprocess, sys
import pytest
from conftest import HOST, UID

P2S = "Bambu Lab P2S 0.4 nozzle"


def frame(obj):
    b = json.dumps(obj).encode("utf-8")
    return struct.pack("<I", len(b)) + b


def unframe_all(data):
    out = []
    while data:
        n = struct.unpack("<I", data[:4])[0]
        out.append(json.loads(data[4:4 + n].decode("utf-8")))
        data = data[4 + n:]
    return out


def run_host(studio, tmp_path, payload, isolated=True):
    env = dict(os.environ, BFI_STUDIO_DIR=studio, BFI_DATA_DIR=str(tmp_path / "data"))
    args = [sys.executable] + (["-I", "-s", "-B"] if isolated else []) + [os.path.join(HOST, "bambu_host.py"),
                                                                         "chrome-extension://lffegheepcpkmcjjidmgldlhdajpalcm/"]
    if isolated:  # -I ignores the environment: use a tiny launcher that sets the variables
        code = ("import os,sys,runpy;os.environ['BFI_STUDIO_DIR']=%r;os.environ['BFI_DATA_DIR']=%r;"
                "sys.argv=[%r];runpy.run_path(%r,run_name='__main__')") % (studio, str(tmp_path / "data"),
                os.path.join(HOST, "bambu_host.py"), os.path.join(HOST, "bambu_host.py"))
        args = [sys.executable, "-I", "-s", "-B", "-c", code]
    p = subprocess.run(args, input=payload, capture_output=True, env=env, timeout=60)
    assert p.returncode == 0, p.stderr
    return unframe_all(p.stdout)


def test_session_end_to_end(studio, tmp_path):
    reqs = [{"cmd": "ping"}, {"cmd": "list_uids"}, {"cmd": "list_printers"},
            {"cmd": "list_bases", "printer": P2S, "type": "PETG", "hint": ""},
            {"cmd": "dry_run", "printer": P2S, "base": "Generic PETG @BBL P2S", "vendor": "GEEETECH",
             "type": "PETG", "serial": "Pro", "values": {"nozzle_min": 220, "nozzle_max": 250, "color": "#112233"}},
            {"cmd": "create", "printer": P2S, "base": "Generic PETG @BBL P2S", "vendor": "GEEETECH",
             "type": "PETG", "serial": "Pro", "values": {"nozzle_min": 220, "nozzle_max": 250, "color": "#112233"}},
            {"cmd": "status", "uid": UID, "name": "GEEETECH PETG Pro @" + P2S}]
    res = run_host(studio, tmp_path, b"".join(frame(r) for r in reqs))
    assert len(res) == len(reqs)
    assert all(r["ok"] for r in res), res
    ping, uids, printers, bases, dry, create, status = res
    assert ping["studio_dir"] == studio and ping["system_found"]
    assert uids["active"] == UID
    assert any(p["name"] == P2S for p in printers["printers"])
    assert bases["suggested"] == "Generic PETG @BBL P2S"
    nt = json.loads(dry["json"])["nozzle_temperature"]
    assert len(set(nt)) == 1 and 220 <= int(nt[0]) <= 250
    assert create["name"] == "GEEETECH PETG Pro @" + P2S and os.path.exists(create["json_path"])
    assert status["json_exists"] and not status["synced"]


def test_not_isolated_also_works(studio, tmp_path):
    res = run_host(studio, tmp_path, frame({"cmd": "ping"}), isolated=False)
    assert res[0]["ok"]


def test_framing_is_little_endian(studio, tmp_path):
    payload = frame({"cmd": "ping"})
    assert payload[:4] == struct.pack("<I", len(payload) - 4)
    res = run_host(studio, tmp_path, payload)
    assert res[0]["ok"]


@pytest.mark.parametrize("payload,code", [
    (b"\x01\x00", "PROTOCOL"),                                    # truncated header
    (struct.pack("<I", 50) + b"{}", "PROTOCOL"),                  # truncated body
    (struct.pack("<I", 5 * 1024 * 1024) + b"x", "PROTOCOL"),      # too large
    (struct.pack("<I", 3) + b"abc", "PROTOCOL"),                  # invalid JSON
])
def test_bad_frames(studio, tmp_path, payload, code):
    res = run_host(studio, tmp_path, payload)
    assert res[-1]["ok"] is False and res[-1]["code"] == code


def test_unicode_roundtrip(studio, tmp_path):
    r = {"cmd": "dry_run", "printer": P2S, "base": "Generic PLA @BBL P2S", "vendor": "Élégoo", "type": "PLA",
         "serial": "Soie dorée", "values": {}}
    res = run_host(studio, tmp_path, frame(r))
    assert res[0]["ok"] and res[0]["name"].startswith("Élégoo PLA Soie dorée @")
