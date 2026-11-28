# Embedded Python (not versioned)

The official `python-3.14.10-embed-amd64.zip` (PSF license, python.org) is
**not** stored in this repository. It is downloaded when the package is built
(`python tools/fetch_python_embed.py` or `python tools/build_package.py`), with
a SHA-256 check (see `python_embed.json`, also recorded in
`windows/install.ps1`).

End users do not need to install Python: the release zip already contains it.
