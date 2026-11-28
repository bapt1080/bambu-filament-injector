# Test fixtures

- `3dfp_details_synthetic.html`: a **synthetic** page (not a copy of a
  third-party site). It only reproduces the data shapes the extractor reads
  (RSC payload, labels, JSON-LD).
- `original/`: original scripts from the “bambu-custom-filament” skill, used
  for byte-for-byte parity tests.
- Bambu Studio system profiles (AGPL-3.0) and the embedded Python (PSF) are
  **downloaded** into `tests/fixtures/.cache/` and `vendor/` at test / build
  time; they are not part of this repository.
