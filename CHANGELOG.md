# Changelog

## 1.0.1 — 2026-11-28

- Fix the release and CI workflows: fetching the Bambu Studio test profiles
  failed on a clean checkout (sparse-checkout cone mode rejected a file path).
  No change to the extension or the helper.

## 1.0.0 — 2026-11-28

First public release.

- Chrome Manifest V3 extension: reads the filament page open at click time
  (3dfilamentprofiles.com and a generic extractor), preview, injection.
- Local helper (native messaging) that creates a custom Bambu Studio filament
  preset, visible in the AMS list, following the Create Filament dialog rules.
- One-double-click Windows installer (`Installer.cmd`), no administrator rights
  and no separate Python install (official embedded copy).
- Configurable printer (P2S 0.4 by default); every printer Bambu Studio knows
  is offered.
- The filament folder is backed up before writing; Studio is never closed if a
  project is unsaved; nothing is sent to the printer.

**Limitation:** this release was tested automatically on Linux (fake Bambu
Studio folder, real Chrome). It has not yet been validated on a real Windows
PC or in a printer AMS.

The extension and installer UI is currently in French.
