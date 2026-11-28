# -*- coding: utf-8 -*-
"""Detect / cleanly close / relaunch Bambu Studio on Windows.
Never kills the process: close only via CloseMainWindow (like clicking X),
refused if the window title contains “*” (unsaved project) or cannot be read."""
import json, os, subprocess, time

EXE_NAME = "bambu-studio.exe"
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000


def _ps(script, timeout=20):
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-Command", script], capture_output=True, text=True, timeout=timeout,
                       creationflags=CREATE_NO_WINDOW)
    return r.stdout.strip()


def state():
    """{running, pids, titles, dirty, title_known, exe}"""
    if os.name != "nt":
        return {"running": False, "pids": [], "titles": [], "dirty": False, "title_known": True, "exe": None}
    out = _ps("@(Get-Process -Name 'bambu-studio' -ErrorAction SilentlyContinue | "
              "Select-Object Id,MainWindowTitle,Path) | ConvertTo-Json -Compress")
    procs = []
    if out:
        try:
            v = json.loads(out)
            procs = v if isinstance(v, list) else [v]
        except ValueError:
            procs = []
    titles = [p.get("MainWindowTitle") or "" for p in procs]
    exe = next((p.get("Path") for p in procs if p.get("Path")), None)
    return {"running": bool(procs), "pids": [p.get("Id") for p in procs], "titles": titles,
            "dirty": any("*" in t for t in titles),
            "title_known": bool(procs) and all(titles), "exe": exe}


def close_if_clean(timeout=40):
    """Close Studio cleanly if no project is unsaved. Returns (ok, message, exe)."""
    st = state()
    if not st["running"]:
        return True, "Bambu Studio n'était pas ouvert.", st["exe"]
    if st["dirty"]:
        return False, "Un projet a des modifications non enregistrées (« * » dans le titre). Enregistre-le puis réessaie.", st["exe"]
    if not st["title_known"]:
        return False, "Impossible de lire le titre de la fenêtre Bambu Studio (réduit dans la barre ?) : ferme-le toi-même.", st["exe"]
    ids = ",".join(str(int(p)) for p in st["pids"])
    _ps("foreach($i in @(%s)){ $p=Get-Process -Id $i -ErrorAction SilentlyContinue; if($p){ [void]$p.CloseMainWindow() } }" % ids)
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(1)
        if not state()["running"]:
            time.sleep(2)  # let Studio finish writing its files
            return True, "Bambu Studio fermé.", st["exe"]
    return False, "Bambu Studio ne s'est pas fermé (une boîte de dialogue attend peut-être une réponse). Rien n'a été écrit.", st["exe"]


def find_exe(hint=None):
    cands = [hint] if hint else []
    for env in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "LOCALAPPDATA"):
        b = os.environ.get(env)
        if b:
            cands += [os.path.join(b, "Bambu Studio", EXE_NAME), os.path.join(b, "Programs", "Bambu Studio", EXE_NAME)]
    for c in cands:
        if c and os.path.basename(c).lower() == EXE_NAME and os.path.isfile(c):
            return c
    return None


def launch(exe):
    """Launch Studio detached from Chrome's job object (otherwise it would die with the host)."""
    if os.name != "nt":
        return False, "Relance possible uniquement sous Windows."
    if not exe:
        return False, "bambu-studio.exe introuvable : relance Bambu Studio toi-même."
    try:
        subprocess.Popen([exe], cwd=os.path.dirname(exe), close_fds=True,
                         creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB)
        return True, "Bambu Studio relancé."
    except OSError:
        try:  # fallback: Explorer (outside Chrome's job) launches the exe
            subprocess.Popen(["explorer.exe", exe], close_fds=True)
            return True, "Bambu Studio relancé."
        except OSError as e:
            return False, "Relance impossible : %s" % e
