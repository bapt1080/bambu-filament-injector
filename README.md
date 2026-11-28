# Bambu Filament Injector

> This document is also available in [French](README.fr.md).
> The extension and installer UI is currently in French.

A Chrome extension plus a small local helper: on a filament product page (for example
`https://3dfilamentprofiles.com/filament/details/<id>`), a click on the extension creates
the filament as a **custom Bambu Studio preset**, visible under
**Device > AMS > click a slot > filament list**.

No AI, nothing is sent to the printer, and existing presets are never deleted.

The default printer is the **Bambu Lab P2S** (0.4 mm nozzle). Every printer your
Bambu Studio installation knows is listed in the options.

![Extension preview](docs/popup-apercu.png)

**v1.0.1 has not been validated on a real Windows PC or on a printer AMS.**
Automated tests ran on Linux (a fake Bambu Studio folder plus a real Chrome).

## Install (Windows, once, no administrator rights)

You do **not** need to install Python: the release zip already contains an official
copy from python.org, checked with a SHA-256 digest.

1. Download `BambuFilamentInjector-1.0.1.zip` from this repository’s
   [Releases](https://github.com/bapt1080/bambu-filament-injector/releases) page.
2. Unzip it (anywhere, for example Downloads).
3. Double-click **`Installer.cmd`**.
   - It installs everything under `%LOCALAPPDATA%\BambuFilamentInjector`: the
     helper, the embedded Python, and a copy of the extension.
   - It registers the helper with Chrome (a per-user registry key; also Edge and
     Brave if they are present).
   - It runs a self-test, copies the extension path to the clipboard, and opens
     `chrome://extensions`.
   - If Windows shows a security warning, choose Run.
4. In `chrome://extensions`: turn on **Developer mode** (top right), click
   **Load unpacked**, and paste the path with Ctrl+V:
   ```
   %LOCALAPPDATA%\BambuFilamentInjector\extension
   ```
5. Pin the extension (puzzle icon > pin). Done.

The only way to remove that last manual step is to publish the extension on the
Chrome Web Store (paid developer account, plus a Google review).

**Update:** run `Installer.cmd` from the new release, then click Reload on the
extension card.

**Uninstall:** double-click `Desinstaller.cmd` (filament-folder backups are kept,
unless you run `uninstall.ps1 -All`), then Remove the extension in
`chrome://extensions`. No Bambu Studio preset is deleted.

### Why is a helper required in addition to the extension?

Chrome forbids an extension (and any web page) from writing into `%APPDATA%`:
that folder is on the File System Access API blocklist
(`DIR_ROAMING_APP_DATA`, blocked with all of its children; symbolic links are
resolved before the check). Bambu Studio stores presets in
`%APPDATA%\BambuStudio`, so a small local program is required. The extension
talks to it through Chrome native messaging, and only this extension is allowed
(fixed ID `lffegheepcpkmcjjidmgldlhdajpalcm`).

## Usage

1. Open the filament page in Chrome.
2. Click the extension icon: values from the page are pre-filled (brand, type,
   series, colour, nozzle/bed temperatures, density, diameter, flow ratio, max
   volumetric speed, softening temperature, K, price per kg). Everything is
   editable.
3. Check the printer (P2S 0.4 by default) and the suggested base preset (★, e.g.
   `Generic PLA @BBL P2S`, `Generic PETG HF @BBL P2S 0.4 nozzle` if the page
   mentions HF/fast, `Generic PLA Silk`, …).
4. **Preview** (Aperçu): name, file, `filament_id`, a table of settings changed
   relative to the base, and the full JSON.
5. **Inject into Bambu Studio** (Injecter dans Bambu Studio).
   - Studio must be **closed** while writing (otherwise it overwrites or deletes
     the file). If it is open, the popup offers **Close Studio and inject**: a
     clean close (as if you clicked ✕), **refused if a project has unsaved
     changes** (`*` in the title) or if the window title cannot be read. It never
     force-quits.
   - The `filament` folder is backed up before writing, under
     `%LOCALAPPDATA%\BambuFilamentInjector\backups\`.
   - Studio is relaunched (optional); a notification then confirms that the
     preset is loaded and synced (`setting_id = PFUS…` in the `.info` file).

For a first try, leave Bambu Studio closed, or save your project first.

## Options

The ⚙ icon in the popup (or the extension options page) lets you set:

- the default printer and the Bambu user folder (if you have several accounts);
- what to do if Studio is open (ask, or close it automatically when there is no
  unsaved project);
- whether to relaunch Studio after injection, and the path to `bambu-studio.exe`;
- whether to write pressure advance (K) by default (not recommended: calibrate
  per nozzle);
- whether to include the colour in the filament name.

## Other printers

Any printer preset present in `%APPDATA%\BambuStudio\system\*\machine` is listed.
A *user* printer preset is mapped back to its parent system preset (that system
name is what must appear in `compatible_printers` for the filament to show up in
the AMS).

## What is written (Bambu Studio rules)

Under `%APPDATA%\BambuStudio\user\<uid>\filament\base\`:

- `<Vendor> <Type> <Serial> @<printer>.json`: the **full** config of the cloned
  system preset (`inherits` + `include` chain flattened) plus `filament_vendor`,
  `filament_type`, `compatible_printers = [printer]`, `filament_settings_id`,
  `filament_id`, `from = "User"`, `inherits = ""`, `name`, `version`. Sorted
  keys, indent 4, UTF-8 without BOM, CRLF line endings.
- `.info`: `sync_info = `, `user_id = `, `setting_id = `, `base_id = `,
  `updated_time = <epoch>`.
- `filament_id = "P" + md5("<Vendor> <Type> <Serial>@<uid>")[:7]` (on collision:
  `#n`), reused if this filament already exists for another nozzle or printer.

AMS visibility rules (`AMSMaterialsSetting::get_filaments_info`): the preset
must be a root preset, have a unique non-empty `filament_id`, list the system
printer preset **explicitly** in `compatible_printers`, and be named
`<alias> @<printer>`.

Safeguards: the vendors “Bambu” and “Generic” are rejected; characters rejected
by Studio’s Create Filament dialog (`. , ; @ # _ ( ) * ! $ % & < > ? \ ^ | ~`
and `/ : "`) are rejected; types are limited to Studio’s list; numeric values
are bounded; the host accepts no free-form keys; writes stay inside
`filament\base\` (path checked); a preset with the same name is refused;
pressure advance is not written by default; per-extruder-variant lists (3 on
P2S) keep a consistent length; nothing is ever sent to the printer.

## Reading the page (3dfilamentprofiles.com)

The site’s terms of use forbid scraping and automation (and the site sits behind
a Vercel bot check). The extension **only reads the page you already opened, at
the moment you click** (`activeTab` permission), with no network request and
without opening other pages. Methods, in order:

1. data already embedded in the page (React Server Components `self.__next_f`,
   a `filament` object with `properties` + `default_properties`) — independent of
   the display language;
2. fallback from visible labels (“Nozzle”, “Bed”, “Density:”, and the French
   equivalents);
3. schema.org `Product` JSON-LD (brand, material, colour, price).

Other sites use the generic extractor (JSON-LD + French/English labels). To add
one, create `extension/extractors/<site>.js` on the model of `threedfp.js` and
append it to `EXTRACT_FILES` in `popup.js`.

## Development

Requirements: Python 3.10+, Node 20+, Git. PowerShell 7 (`pwsh`) is optional
(installer test). Chrome is optional (end-to-end test).

```sh
git clone https://github.com/bapt1080/bambu-filament-injector.git
cd bambu-filament-injector
python3 -m pip install pytest
python3 tools/fetch_bbl_profiles.py    # Bambu Studio profiles (AGPL-3.0, local cache)
python3 tools/fetch_python_embed.py    # official python.org zip, SHA-256 checked
python3 -m pytest tests
cd tests/js && npm ci && node --test
# optional, requires google-chrome:
# tests/e2e/run_e2e.sh
python3 tools/build_package.py         # -> release/BambuFilamentInjector-<version>.zip
```

Building the zip does **not** need `keys-private/`: the stable extension ID is
fixed by the **public key** already in `extension/manifest.json`.

Layout:

- `extension/` — Manifest V3 (popup, options, per-site extractors, mapping)
- `host/` — local helper, standard library only
  (`bambu_core.py`, `bambu_host.py`, `studio_win.py`)
- `windows/` — `install.ps1`, `uninstall.ps1`
- `vendor/` — embedded-Python metadata (the zip is downloaded at build time)
- `tests/` — pytest, JS tests, Chrome end-to-end test
- `.github/workflows/` — CI (push/PR) and release (tag `v*`)

Tags `v*` (e.g. `v1.0.0`) run the tests, build the zip, and create a
[GitHub Release](https://github.com/bapt1080/bambu-filament-injector/releases)
with the zip attached.

## Limitations

- v1.0.1 has not been tested on Windows, with a real Bambu Studio, or in a
  printer AMS.
- Detecting, cleanly closing, and relaunching Studio is Windows-only code and is
  not executed in Linux CI (it is tested with stubs).
- The 3dfilamentprofiles extractor depends on the current page structure; if the
  site changes, the label / JSON-LD fallbacks take over, and the fields remain
  editable by hand.

## License and credits

This project is licensed under the [MIT](LICENSE) license.

- System profiles from [Bambu Studio](https://github.com/bambulab/BambuStudio)
  (Bambu Lab) are **AGPL-3.0**. They are **not** included in this repository or
  in the user zip: the tool reads the copies already installed by Bambu Studio
  on the PC, and the tests download them at a pinned commit at runtime. That
  keeps this code under MIT without redistributing AGPL material.
- The embedded Python in the release zip is the official package from the
  [Python Software Foundation](https://www.python.org/) (PSF license).
- The 3dfilamentprofiles.com terms of use apply to use of that site; this
  extension only reads the page already open.

Bambu Lab, Bambu Studio, and AMS are trademarks of their respective owners.
