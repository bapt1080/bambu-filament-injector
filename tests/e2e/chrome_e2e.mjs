// End-to-end test in a real Chrome (Linux, headless):
// extension loaded (Extensions.loadUnpacked via --remote-debugging-pipe), native host registered for the profile,
// fake %APPDATA%/BambuStudio. Usage: node chrome_e2e.mjs <profileDir> <studioDir>
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const EXT = path.join(ROOT, 'extension');
const [profile, studioDir] = process.argv.slice(2);
const EXPECTED_ID = 'lffegheepcpkmcjjidmgldlhdajpalcm';
const FILES = ['extractors/common.js', 'extractors/threedfp.js', 'extractors/generic.js', 'content/run_extract.js'];

const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', `--user-data-dir=${profile}`,
  '--remote-debugging-pipe', '--enable-unsafe-extension-debugging', '--no-first-run', 'about:blank'],
  { stdio: ['ignore', 'ignore', 'ignore', 'pipe', 'pipe'] });
const out = chrome.stdio[3], inp = chrome.stdio[4];
let id = 0, buf = '';
const pend = new Map();
inp.on('data', (d) => {
  buf += d.toString();
  let i;
  while ((i = buf.indexOf('\0')) >= 0) {
    const m = JSON.parse(buf.slice(0, i)); buf = buf.slice(i + 1);
    if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  }
});
const send = (method, params = {}, sessionId) => new Promise((res, rej) => {
  const i = ++id;
  pend.set(i, (m) => (m.error ? rej(new Error(method + ': ' + JSON.stringify(m.error))) : res(m.result)));
  out.write(JSON.stringify({ id: i, method, params, ...(sessionId ? { sessionId } : {}) }) + '\0');
});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let failures = 0;
const check = (cond, label, extra) => { console.log((cond ? 'OK   ' : 'FAIL ') + label + (extra !== undefined ? ' -> ' + JSON.stringify(extra) : '')); if (!cond) failures++; };

async function openPage(url) {
  const { targetId } = await send('Target.createTarget', { url });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  await send('Runtime.enable', {}, sessionId);
  const ev = async (expr, awaitPromise = true) => {
    const r = await send('Runtime.evaluate', { expression: expr, awaitPromise, returnByValue: true }, sessionId);
    if (r.exceptionDetails) throw new Error('JS: ' + JSON.stringify(r.exceptionDetails).slice(0, 400));
    return r.result.value;
  };
  return { ev, targetId, sessionId };
}
async function waitFor(ev, expr, ms = 20000) {
  const t0 = Date.now();
  while (Date.now() - t0 < ms) { try { const v = await ev(expr); if (v) return v; } catch (e) { /* retry */ } await sleep(250); }
  return null;
}

try {
  await sleep(1500);
  const { id: extId } = await send('Extensions.loadUnpacked', { path: EXT });
  check(extId === EXPECTED_ID, 'extension loaded with the stable ID', extId);

  // 1) Extraction in the real Chrome engine on the saved page (served locally)
  const fixture = fs.readFileSync(path.join(ROOT, 'tests', 'fixtures', '3dfp_details_synthetic.html'));
  const srv = http.createServer((q, r) => { r.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); r.end(fixture); }).listen(0);
  const port = srv.address().port;
  const page = await openPage(`http://127.0.0.1:${port}/filament/details/479`);
  await sleep(1500);
  // The local URL is not 3dfilamentprofiles.com: force the URL seen by the dedicated extractor.
  let res;
  for (const f of FILES) {
    let src = fs.readFileSync(path.join(EXT, f), 'utf8');
    if (f === 'content/run_extract.js') src = src.replace("g.location ? g.location.href : ''", "'https://3dfilamentprofiles.com/filament/details/479'");
    res = await page.ev(src);
  }
  check(res && res.ok && res.methods.includes('rsc') && res.record.nozzle_max === 220 && res.record.density === 1.21,
    'RSC extraction in Chrome', res && { methods: res.methods, n: res.record && res.record.nozzle_max });
  srv.close();

  // 2) Options page: connect to the native host
  const opt = await openPage(`chrome-extension://${extId}/options.html`);
  const hs = await waitFor(opt.ev, "document.getElementById('hostState').textContent.startsWith('OK') && document.getElementById('hostState').textContent");
  check(!!hs, 'options: native host reachable', hs);
  const nprint = await waitFor(opt.ev, "document.getElementById('printer').options.length > 10 && document.getElementById('printer').options.length");
  check(nprint > 10, 'options: printers listed', nprint);

  // 3) Popup (opened in a tab): form, preview, injection
  const pop = await openPage(`chrome-extension://${extId}/popup.html`);
  const printer = await waitFor(pop.ev, "document.getElementById('printer').value");
  check(printer === 'Bambu Lab P2S 0.4 nozzle', 'popup: P2S 0.4 selected by default', printer);
  const rec = JSON.stringify(res.record);
  await pop.ev(`(() => { const f = BFIMap.toForm(${rec}, {}); for (const k in f) { const e = document.forms[0].elements[k]; if (e) e.value = f[k]; }
     document.getElementById('type').dispatchEvent(new Event('change')); document.forms[0].dispatchEvent(new Event('input')); return true; })()`);
  const base = await waitFor(pop.ev, "document.getElementById('base').value === 'Generic PLA @BBL P2S' && document.getElementById('base').value");
  check(base === 'Generic PLA @BBL P2S', 'popup: suggested base preset', base);
  const name = await pop.ev("document.getElementById('presetName').textContent");
  check(name === 'SUNLU PLA + 2-0 @Bambu Lab P2S 0.4 nozzle', 'popup: preset name', name);
  await pop.ev("document.getElementById('btnPreview').click(), true");
  const prev = await waitFor(pop.ev, "(document.getElementById('result').textContent.includes('Aperçu') && document.getElementById('result').textContent)");
  check(!!prev && prev.includes('filament_max_volumetric_speed'), 'popup: preview with diffs', prev && prev.slice(0, 120));
  await pop.ev("document.getElementById('btnInject').click(), true");
  const done = await waitFor(pop.ev, "(document.getElementById('result').textContent.includes('Filament créé') && document.getElementById('result').textContent)");
  check(!!done, 'popup: injection succeeded', done && done.slice(0, 160));
  const uids = fs.readdirSync(path.join(studioDir, 'user'));
  const fp = path.join(studioDir, 'user', uids[0], 'filament', 'base', 'SUNLU PLA + 2-0 @Bambu Lab P2S 0.4 nozzle.json');
  check(fs.existsSync(fp), 'preset file written to disk', fp);
  if (fs.existsSync(fp)) {
    const cfg = JSON.parse(fs.readFileSync(fp, 'utf8'));
    check(cfg.inherits === '' && /^P[0-9a-f]{7}$/.test(cfg.filament_id) && cfg.compatible_printers[0] === 'Bambu Lab P2S 0.4 nozzle'
      && cfg.filament_max_volumetric_speed.join() === '22,22,22' && cfg.default_filament_colour[0] === '#FFFFFF', 'content matches AMS rules');
  }
  // second injection: rejected as a duplicate
  await pop.ev("document.getElementById('btnInject').click(), true");
  const dup = await waitFor(pop.ev, "(document.getElementById('result').textContent.includes('existe déjà') && document.getElementById('result').textContent)");
  check(!!dup, 'popup: duplicate rejected', dup && dup.slice(0, 120));
  if (process.env.BFI_SCREENSHOT) {
    await pop.ev("document.getElementById('btnPreview').click(), true");
    await sleep(1500);
    await send('Emulation.setDeviceMetricsOverride', { width: 480, height: 1100, deviceScaleFactor: 1, mobile: false }, pop.sessionId);
    const shot = await send('Page.captureScreenshot', { format: 'png' }, pop.sessionId);
    fs.writeFileSync(process.env.BFI_SCREENSHOT, Buffer.from(shot.data, 'base64'));
  }

  // 4) Host not installed: the popup shows the install steps
  const nm = path.join(profile, 'NativeMessagingHosts', 'com.bapt.bambu_filament_injector.json');
  fs.renameSync(nm, nm + '.off');
  try {
    const pop2 = await openPage(`chrome-extension://${extId}/popup.html`);
    const miss = await waitFor(pop2.ev, "!document.getElementById('hostMissing').hidden && document.getElementById('hostMissing').textContent");
    check(!!miss && miss.includes('Installer.cmd'), 'popup: host missing -> install steps shown');
    const dis = await pop2.ev("document.getElementById('btnInject').disabled");
    check(dis === true, 'popup: Inject button disabled without host');
  } finally { fs.renameSync(nm + '.off', nm); }
} catch (e) {
  console.log('FAIL exception ' + e.message); failures++;
} finally {
  chrome.kill();
  console.log(failures ? `${failures} failure(s)` : 'Chrome E2E: all OK');
  process.exit(failures ? 1 : 0);
}
