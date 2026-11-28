import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { runExtraction, FIXTURE } from './helpers.mjs';

const URL479 = 'https://3dfilamentprofiles.com/filament/details/479';
const html = fs.readFileSync(FIXTURE, 'utf8');

test('3dfp: RSC data from the synthetic page (SUNLU PLA+ 2.0 White)', () => {
  const r = runExtraction(html, URL479);
  assert.equal(r.ok, true);
  assert.equal(r.extractor, '3dfilamentprofiles');
  assert.ok(r.methods.includes('rsc'), r.methods.join());
  const x = r.record;
  assert.equal(x.brand, 'SUNLU');
  assert.equal(x.material, 'PLA+/Pro');
  assert.equal(x.line, '2.0');
  assert.equal(x.color_name, 'White');
  assert.equal(x.rgb, '#FFFFFF');
  assert.equal(x.nozzle_min, 195); assert.equal(x.nozzle_max, 220);
  assert.equal(x.bed_min, 50); assert.equal(x.bed_max, 65);
  assert.equal(x.density, 1.21); assert.equal(x.diameter, 1.75);
  assert.equal(x.flow_ratio, 0.96); assert.equal(x.max_volumetric_speed, 22);
  assert.equal(x.softening_temp, 54); assert.equal(x.k_value, 0.025);
  assert.equal(x.dry_temp, 50); assert.equal(x.dry_time, 12);
  assert.equal(x.site_id, 479);
  assert.ok(x.price && x.price.amount > 0, 'prix');
  assert.equal(x.price.currency, 'EUR');
});

test('3dfp: label fallback when RSC data is removed', () => {
  const stripped = html.replace(/<script>self\.__next_f[\s\S]*?<\/script>/g, '');
  assert.ok(!stripped.includes('self.__next_f.push'));
  const r = runExtraction(stripped, URL479);
  assert.ok(!r.methods.includes('rsc'));
  assert.ok(r.methods.includes('labels'));
  const x = r.record;
  assert.equal(x.nozzle_min, 195); assert.equal(x.nozzle_max, 220);
  assert.equal(x.bed_min, 50); assert.equal(x.bed_max, 65);
  assert.equal(x.density, 1.21); assert.equal(x.diameter, 1.75);
  assert.equal(x.softening_temp, 54); assert.equal(x.k_value, 0.025);
  assert.equal(x.max_volumetric_speed, 22); assert.equal(x.flow_ratio, 0.96);
  assert.equal(x.rgb, '#FFFFFF');
  // JSON-LD: brand / material / color
  assert.equal(x.brand, 'SUNLU'); assert.equal(x.material, 'PLA+/Pro'); assert.equal(x.color_name, 'White');
});

test('generic: JSON-LD + French labels', () => {
  const page = `<html><head><title>Fil test</title><script type="application/ld+json">
  {"@context":"https://schema.org","@type":"Product","name":"ACME PETG Rapide Noir","brand":{"@type":"Brand","name":"ACME"},
   "material":"PETG","color":"Noir","offers":{"@type":"Offer","price":"19.90","priceCurrency":"EUR"}}</script></head>
  <body><table><tr><td>Température d'impression</td><td>230 - 250 °C</td></tr>
  <tr><td>Température du plateau</td><td>70-80°C</td></tr><tr><td>Densité :</td><td>1,27 g/cm³</td></tr>
  <tr><td>Diamètre</td><td>1.75 mm</td></tr></table></body></html>`;
  const r = runExtraction(page, 'https://boutique.example/produit/42');
  assert.equal(r.extractor, 'generic');
  const x = r.record;
  assert.equal(x.brand, 'ACME'); assert.equal(x.material, 'PETG'); assert.equal(x.color_name, 'Noir');
  assert.equal(x.nozzle_min, 230); assert.equal(x.nozzle_max, 250);
  assert.equal(x.bed_min, 70); assert.equal(x.bed_max, 80);
  assert.equal(x.density, 1.27); assert.equal(x.diameter, 1.75);
  assert.equal(x.price.amount, 19.9);
});

test('3dfp: only detail pages activate the dedicated extractor', () => {
  const r = runExtraction('<html><body>Liste</body></html>', 'https://3dfilamentprofiles.com/filaments');
  assert.equal(r.extractor, 'generic');
});

test('extractors make no network requests', () => {
  for (const f of ['common.js', 'threedfp.js', 'generic.js']) {
    const src = fs.readFileSync(new URL(`../../extension/extractors/${f}`, import.meta.url), 'utf8');
    assert.ok(!/fetch\(|XMLHttpRequest|WebSocket|sendBeacon|import\(/.test(src), f);
  }
});
