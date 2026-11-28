# Optional variant: a single-file host executable

By default, `Installer.cmd` installs an **official embedded Python** (python.org
zip, PSF-signed, SHA-256 checked) under
`%LOCALAPPDATA%\BambuFilamentInjector\python`. Nothing is installed into
Windows itself, and no system Python is required.

If a single `.exe` is preferred later (it must be built **on a Windows PC**;
PyInstaller cannot cross-compile to Windows from Linux):

```powershell
py -m pip install pyinstaller
py -m PyInstaller --onefile --name bambu_host host\bambu_host.py
```

Then, in `install.ps1`, point the native-host manifest `path` at
`bambu_host.exe` instead of `run_host.cmd`. Drawback: an unsigned PyInstaller
exe is often flagged by SmartScreen / Defender, which is why the embedded
Python is used instead.
