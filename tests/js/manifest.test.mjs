import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { EXT } from './helpers.mjs';

const m = JSON.parse(fs.readFileSync(path.join(EXT, 'manifest.json'), 'utf8'));

test('valid MV3 manifest', () => {
  assert.equal(m.manifest_version, 3);
  for (const k of ['name', 'version', 'description', 'action', 'background', 'permissions', 'key', 'icons', 'options_page']) assert.ok(m[k], k);
  assert.match(m.version, /^\d+(\.\d+){0,3}$/);
  assert.ok(m.description.length <= 132);
  assert.equal(m.background.service_worker, 'background.js');
  assert.deepEqual([...m.permissions].sort(), ['activeTab', 'nativeMessaging', 'notifications', 'scripting', 'storage']);
  assert.ok(!m.host_permissions && !m.content_scripts, 'no permanent host access');
});

test('key -> stable extension id', () => {
  const h = crypto.createHash('sha256').update(Buffer.from(m.key, 'base64')).digest('hex').slice(0, 32);
  const id = [...h].map((c) => String.fromCharCode(97 + parseInt(c, 16))).join('');
  assert.equal(id, 'lffegheepcpkmcjjidmgldlhdajpalcm');
  // the key is a valid RSA public key
  crypto.createPublicKey({ key: Buffer.from(m.key, 'base64'), format: 'der', type: 'spki' });
});

test('all referenced files exist, no remote scripts', () => {
  const refs = [m.background.service_worker, m.action.default_popup, m.options_page,
    ...Object.values(m.icons), ...Object.values(m.action.default_icon)];
  for (const f of ['popup.html', 'options.html']) {
    const html = fs.readFileSync(path.join(EXT, f), 'utf8');
    for (const s of html.matchAll(/<(?:script|link)[^>]+(?:src|href)="([^"]+)"/g)) {
      assert.ok(!/^https?:/.test(s[1]), 'remote resource: ' + s[1]);
      refs.push(s[1]);
    }
    assert.ok(!/<script>(?!<)/.test(html) && !/ on[a-z]+="/.test(html), 'no inline script (MV3 CSP) in ' + f);
  }
  const popup = fs.readFileSync(path.join(EXT, 'popup.js'), 'utf8');
  for (const s of popup.match(/'(extractors|content)\/[^']+'/g)) refs.push(s.slice(1, -1));
  for (const r of refs) assert.ok(fs.existsSync(path.join(EXT, r)), 'missing: ' + r);
});

test('JS is syntactically valid', async () => {
  const vm = await import('node:vm');
  for (const f of ['background.js', 'popup.js', 'options.js', 'lib/mapping.js', 'extractors/common.js', 'extractors/threedfp.js', 'extractors/generic.js', 'content/run_extract.js']) {
    new vm.Script(fs.readFileSync(path.join(EXT, f), 'utf8'), { filename: f });
  }
});
