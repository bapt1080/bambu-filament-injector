import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const M = require('../../extension/lib/mapping.js');

test('guessType', () => {
  const cases = [['PLA+/Pro', '2.0', 'PLA'], ['PLA', 'Silk', 'PLA'], ['PETG', 'HF', 'PETG'], ['PETG-CF', '', 'PETG-CF'],
    ['PLA CF', '', 'PLA-CF'], ['TPU 95A', '', 'TPU'], ['ABS', '', 'ABS'], ['ASA', '', 'ASA'], ['PCTG', '', 'PCTG'],
    ['PC', '', 'PC'], ['PA6-CF', '', 'PA6-CF'], ['Nylon', '', 'PA'], ['PA-CF', '', 'PA-CF'], ['PLA Aero', '', 'PLA-AERO'],
    ['HIPS', '', 'HIPS'], ['PVA', '', 'PVA'], ['PP', '', 'PP'], ['', '', 'PLA']];
  for (const [m, l, t] of cases) assert.equal(M.guessType(m, l), t, `${m} ${l}`);
  for (const [m, l] of cases) assert.ok(M.TYPES.includes(M.guessType(m, l)));
});

test('guessSerial and sanitize respect characters rejected by Bambu Studio', () => {
  assert.equal(M.guessSerial('PLA+/Pro', '2.0', 'PLA'), '+ 2-0');
  assert.equal(M.guessSerial('PLA', 'Silk', 'PLA'), 'Silk');
  assert.equal(M.guessSerial('PLA', '', 'PLA'), 'Basic');
  assert.equal(M.guessSerial('Matte PLA', 'Pro (V2)', 'PLA'), 'Matte Pro V2');
  for (const s of ['a.b', 'x@y', 'p_q', 'r/s', 'a(b)', 'c#d']) assert.deepEqual(M.invalidChars(M.sanitize(s)), []);
});

test('toForm / toRequest', () => {
  const rec = { brand: 'SUNLU', material: 'PLA+/Pro', line: '2.0', color_name: 'White', rgb: '#ffffff', nozzle_min: 195,
    nozzle_max: 220, bed_min: 50, bed_max: 65, density: 1.21, diameter: 1.75, flow_ratio: 0.96, max_volumetric_speed: 22,
    softening_temp: 54, k_value: 0.025, price: { amount: 12.27, currency: 'EUR', weight_g: 1000 } };
  const f = M.toForm(rec, {});
  assert.equal(f.vendor, 'SUNLU'); assert.equal(f.type, 'PLA'); assert.equal(f.serial, '+ 2-0');
  assert.equal(f.color, '#FFFFFF'); assert.equal(f.cost_per_kg, '12.27'); assert.equal(f.density, '1.21');
  assert.deepEqual(M.validate(f), []);
  assert.equal(M.presetName(f, 'Bambu Lab P2S 0.4 nozzle'), 'SUNLU PLA + 2-0 @Bambu Lab P2S 0.4 nozzle');
  const r = M.toRequest(f, { printer: 'Bambu Lab P2S 0.4 nozzle', base: 'Generic PLA @BBL P2S', withK: false, relaunch: true, sourceUrl: 'https://x' });
  assert.equal(r.values.nozzle_min, 195); assert.equal(r.values.color, '#FFFFFF');
  assert.ok(!('nozzle_temp' in r.values));
  assert.equal(r.options.relaunch, true); assert.equal(r.options.with_k, false);
  const f2 = M.toForm(rec, { colorInName: true });
  assert.equal(f2.serial, '+ 2-0 White');
});

test('validate', () => {
  assert.ok(M.validate({ vendor: 'Bambu', serial: 'x', type: 'PLA' }).length);
  assert.ok(M.validate({ vendor: 'ACME', serial: '2.0', type: 'PLA' }).length);
  assert.ok(M.validate({ vendor: 'ACME', serial: 'x', type: 'WOOD' }).length);
  assert.deepEqual(M.validate({ vendor: 'ACME', serial: 'x', type: 'PLA' }), []);
});
