/* Popup: extract the active page (on click, read-only), edit, preview, inject. */
'use strict';
const M = globalThis.BFIMap;
const $ = (id) => document.getElementById(id);
const form = $('form');
const DEFAULTS = { printer: '', uid: '', studioBehavior: 'ask', relaunch: true, withK: false, colorInName: false, studioExe: '' };
const EXTRACT_FILES = ['extractors/common.js', 'extractors/threedfp.js', 'extractors/generic.js', 'content/run_extract.js'];
let opts = { ...DEFAULTS };
let sourceUrl = '';
let hint = '';
let hostOk = false;

function host(payload) {
  return chrome.runtime.sendMessage({ type: 'native', payload });
}

function el(tag, props, ...kids) {
  const e = document.createElement(tag);
  Object.assign(e, props || {});
  for (const k of kids) e.append(k);
  return e;
}

function getForm() {
  const o = {};
  for (const e of form.elements) if (e.name) o[e.name] = e.value;
  return o;
}

function setForm(v) {
  for (const k in v) if (form.elements[k] && v[k] !== undefined) form.elements[k].value = v[k];
  syncColor();
}

function syncColor() {
  const c = M.hexColor(form.elements.color.value);
  if (c) $('colorPicker').value = c;
}

function ctx(extra) {
  return { uid: opts.uid, printer: $('printer').value, base: $('base').value, withK: $('withK').checked,
    relaunch: opts.relaunch, studioExe: opts.studioExe, sourceUrl, ...extra };
}

function updateName() {
  const f = getForm();
  $('presetName').textContent = M.presetName(f, $('printer').value);
  const errs = M.validate(f);
  $('clientErrors').textContent = errs.join(' · ');
  $('btnInject').disabled = !hostOk || errs.length > 0 || !$('base').value;
  $('btnPreview').disabled = !hostOk || errs.length > 0 || !$('base').value;
  return errs;
}

function showResult(kind, title, lines, extraNode) {
  const r = $('result');
  r.replaceChildren();
  const box = el('div', { className: 'box ' + kind });
  box.append(el('strong', { textContent: title }));
  for (const l of lines || []) box.append(el('div', { textContent: l }));
  if (extraNode) box.append(extraNode);
  r.append(box);
}

function diffTable(diff) {
  const t = el('table', { className: 'diff' });
  const fmt = (v) => (Array.isArray(v) ? (new Set(v).size === 1 ? v[0] + (v.length > 1 ? ` (×${v.length})` : '') : v.join(', ')) : String(v ?? '—'));
  t.append(el('tr', {}, el('td', { innerHTML: '<b>Réglage</b>' }), el('td', { innerHTML: '<b>Base</b>' }), el('td', { innerHTML: '<b>Nouveau</b>' })));
  for (const d of diff) t.append(el('tr', {}, el('td', { textContent: d.key }), el('td', { textContent: fmt(d.base) }), el('td', { textContent: fmt(d.new) })));
  return t;
}

async function extract() {
  let tab;
  try {
    [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  } catch (e) { /* ignore */ }
  if (!tab || !/^https?:/i.test(tab.url || '')) {
    $('source').textContent = 'Page non lisible : remplis les champs à la main.';
    return null;
  }
  sourceUrl = tab.url;
  try {
    const [res] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: EXTRACT_FILES });
    const r = res && res.result;
    if (!r || !r.ok) throw new Error((r && r.error) || 'extraction impossible');
    const n = Object.values(r.record || {}).filter((v) => v !== null && v !== undefined && v !== '').length;
    $('source').textContent = `Source : ${r.extractorLabel} (${(r.methods || []).join(', ') || 'aucune donnée'}) - ${n} valeurs lues. Vérifie avant d'injecter.`;
    return r.record;
  } catch (e) {
    $('source').textContent = 'Lecture de la page impossible (' + e.message + ') : remplis les champs à la main.';
    return null;
  }
}

async function loadPrinters() {
  const r = await host({ cmd: 'list_printers', uid: opts.uid || undefined });
  const sel = $('printer');
  sel.replaceChildren();
  if (!r.ok) { showResult('error', 'Imprimantes illisibles', [r.error]); return; }
  for (const p of r.printers) {
    sel.append(el('option', { value: p.system_name, textContent: p.kind === 'user' ? `${p.name} (→ ${p.system_name})` : p.name }));
  }
  const want = opts.printer || (r.printers.find((p) => /P2S 0\.4 nozzle/.test(p.name)) || r.printers[0] || {}).system_name;
  if (want) sel.value = want;
}

let basesSeq = 0;
async function loadBases() {
  const seq = ++basesSeq;
  const sel = $('base');
  sel.replaceChildren(el('option', { value: '', textContent: 'Chargement…' }));
  const r = await host({ cmd: 'list_bases', printer: $('printer').value, type: form.elements.type.value, hint, uid: opts.uid || undefined });
  if (seq !== basesSeq) return;
  sel.replaceChildren();
  if (!r.ok) { showResult('error', 'Presets de base illisibles', [r.error]); updateName(); return; }
  for (const b of r.bases) sel.append(el('option', { value: b.name, textContent: (b.suggested ? '★ ' : '') + b.name }));
  if (r.suggested) sel.value = r.suggested;
  updateName();
}

async function preview() {
  if (updateName().length) return;
  const r = await host({ cmd: 'dry_run', ...M.toRequest(getForm(), ctx()) });
  if (!r.ok) return showResult('error', 'Aperçu impossible', [r.error]);
  const lines = [`Fichier : ${r.json_path}`, `filament_id : ${r.filament_id} · ${r.keys} réglages · ${r.variants} variantes d'extrudeur`];
  for (const w of r.warnings) lines.push('⚠ ' + w);
  if (r.conflicts.length) lines.push('⛔ Un filament avec ce nom existe déjà : change la série.');
  showResult(r.conflicts.length ? 'warn' : 'ok', 'Aperçu : ' + r.name, lines, r.diff.length ? diffTable(r.diff) : null);
  $('json').textContent = r.json;
  $('jsonBox').hidden = false;
}

async function inject(closeStudio) {
  if (updateName().length) return;
  $('studioBox').hidden = true;
  $('btnInject').disabled = true;
  showResult('', 'Injection en cours…', closeStudio ? ['Fermeture de Bambu Studio puis écriture…'] : []);
  const close = closeStudio || opts.studioBehavior === 'close';
  const r = await host({ cmd: 'create', ...M.toRequest(getForm(), ctx({ closeStudio: close })) });
  $('btnInject').disabled = false;
  if (r.ok) {
    const lines = [`Fichier : ${r.json_path}`, `Sauvegarde du dossier filament : ${r.backup}`];
    for (const w of r.warnings || []) lines.push('⚠ ' + w);
    if (r.relaunched) lines.push('Bambu Studio relancé. Une notification confirmera le chargement.');
    else if (r.relaunch_message) lines.push(r.relaunch_message);
    else lines.push('Ouvre Bambu Studio : Appareil > AMS > clic sur une bobine > le filament est dans la liste.');
    return showResult('ok', '✔ Filament créé : ' + r.name, lines);
  }
  if (r.code === 'STUDIO_RUNNING') {
    $('result').replaceChildren();
    const msg = ['Bambu Studio est ouvert : il doit être fermé pendant l\'écriture (sinon il écrase le fichier).'];
    if (r.dirty) msg.push('Un projet a des modifications non enregistrées (« * ») : enregistre-le d\'abord.');
    else if (!r.title_known) msg.push('Fenêtre de Studio introuvable (réduite ?) : ferme-le toi-même.');
    $('studioMsg').replaceChildren(...msg.map((m) => el('div', { textContent: m })));
    $('btnCloseInject').disabled = !!r.dirty || !r.title_known;
    $('studioBox').hidden = false;
    return;
  }
  if (r.code === 'HOST_MISSING') return hostMissing(r.error);
  showResult('error', 'Injection refusée', [r.error]);
}

function hostMissing(detail) {
  hostOk = false;
  $('hostMissing').hidden = false;
  $('hostMissingDetail').textContent = detail || '';
  updateName();
}

async function init() {
  opts = { ...DEFAULTS, ...(await chrome.storage.sync.get(DEFAULTS)) };
  $('withK').checked = !!opts.withK;
  for (const t of M.TYPES) $('type').append(el('option', { value: t, textContent: t }));
  $('openOptions').onclick = (e) => { e.preventDefault(); chrome.runtime.openOptionsPage(); };

  const rec = await extract();
  if (rec) {
    const f = M.toForm(rec, opts);
    hint = f.hint;
    setForm(f);
    $('cur').textContent = f.price_currency ? `(${f.price_currency})` : '';
  }
  const ping = await host({ cmd: 'ping' });
  if (!ping.ok) {
    if (ping.code === 'HOST_MISSING') hostMissing(ping.error);
    else showResult('error', 'Programme d\'injection en erreur', [ping.error]);
    updateName();
  } else if (!ping.system_found) {
    showResult('error', 'Bambu Studio introuvable', [`Dossier attendu : ${ping.studio_dir}. Lance Bambu Studio une fois puis réessaie.`]);
  } else {
    hostOk = true;
    await loadPrinters();
    await loadBases();
  }

  form.addEventListener('input', (e) => {
    if (e.target.name === 'color') syncColor();
    updateName();
  });
  $('colorPicker').addEventListener('input', () => { form.elements.color.value = $('colorPicker').value.toUpperCase(); updateName(); });
  $('type').addEventListener('change', () => hostOk && loadBases());
  $('printer').addEventListener('change', () => hostOk && loadBases());
  $('base').addEventListener('change', updateName);
  $('btnPreview').onclick = preview;
  $('btnInject').onclick = () => inject(false);
  $('btnCloseInject').onclick = () => inject(true);
  $('btnRetry').onclick = () => inject(false);
  updateName();

  const { lastCreate } = await chrome.storage.session.get('lastCreate');
  if (lastCreate && Date.now() - lastCreate.at < 5 * 60000 && lastCreate.resp.ok && !$('result').hasChildNodes()) {
    showResult('ok', 'Dernière injection : ' + lastCreate.resp.name, ['il y a ' + Math.round((Date.now() - lastCreate.at) / 1000) + ' s']);
  }
}

init();
