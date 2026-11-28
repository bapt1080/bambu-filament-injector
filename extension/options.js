'use strict';
const DEFAULTS = { printer: '', uid: '', studioBehavior: 'ask', relaunch: true, withK: false, colorInName: false, studioExe: '' };
const $ = (id) => document.getElementById(id);
const host = (payload) => chrome.runtime.sendMessage({ type: 'native', payload });

async function test() {
  const r = await host({ cmd: 'ping' });
  $('hostState').textContent = r.ok
    ? `OK - version ${r.version}, Python ${r.python}, dossier Studio : ${r.studio_dir}${r.system_found ? '' : ' (profils système introuvables : lance Studio une fois)'}`
    : (r.code === 'HOST_MISSING' ? 'Non installé : double-clique sur Installer.cmd dans le dossier téléchargé.' : 'Erreur : ' + r.error);
  return r.ok;
}

async function init() {
  const o = await chrome.storage.sync.get(DEFAULTS);
  if (await test()) {
    const u = await host({ cmd: 'list_uids' });
    if (u.ok) for (const x of u.uids) $('uid').append(new Option(`${x.uid}${x.active ? ' (actif)' : ''} - ${x.custom_filaments} filaments perso`, x.uid));
    const p = await host({ cmd: 'list_printers', uid: o.uid || undefined });
    if (p.ok) for (const x of p.printers) if (x.kind === 'system') $('printer').append(new Option(x.name, x.name));
  }
  $('printer').value = o.printer; $('uid').value = o.uid;
  for (const r of document.querySelectorAll('input[name=studioBehavior]')) r.checked = r.value === o.studioBehavior;
  $('relaunch').checked = o.relaunch; $('withK').checked = o.withK; $('colorInName').checked = o.colorInName;
  $('studioExe').value = o.studioExe;
  $('btnTest').onclick = test;
  $('btnSave').onclick = async () => {
    const exe = $('studioExe').value.trim();
    if (exe && !/bambu-studio\.exe$/i.test(exe)) { $('saved').textContent = 'Le chemin doit finir par bambu-studio.exe'; return; }
    await chrome.storage.sync.set({
      printer: $('printer').value, uid: $('uid').value,
      studioBehavior: document.querySelector('input[name=studioBehavior]:checked').value,
      relaunch: $('relaunch').checked, withK: $('withK').checked, colorInName: $('colorInName').checked, studioExe: exe,
    });
    $('saved').textContent = 'Enregistré ✔';
  };
}
init();
