/* Service worker: only contact point with the native host (the popup can close
 * without interrupting a write), follow-up after Studio relaunch + notification. */
const HOST = 'com.bapt.bambu_filament_injector';

function native(msg) {
  return new Promise((resolve) => {
    try {
      chrome.runtime.sendNativeMessage(HOST, msg, (resp) => {
        const err = chrome.runtime.lastError;
        if (err) {
          const m = err.message || String(err);
          const missing = /not found|introuvable|forbidden|exited|Specified native messaging host/i.test(m);
          resolve({ ok: false, code: missing ? 'HOST_MISSING' : 'HOST_ERROR', error: m });
        } else resolve(resp || { ok: false, code: 'HOST_ERROR', error: 'Réponse vide' });
      });
    } catch (e) {
      resolve({ ok: false, code: 'HOST_ERROR', error: String(e) });
    }
  });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function notify(title, message) {
  try {
    chrome.notifications.create({ type: 'basic', iconUrl: 'icons/icon128.png', title, message });
  } catch (e) { /* notifications indisponibles */ }
}

async function followUp(uid, name) {
  // Studio relaunched: every 10s for 2 minutes, check that the preset is loaded/synced.
  let last = null;
  for (let i = 0; i < 12; i++) {
    await sleep(10000);
    last = await native({ cmd: 'status', uid, name });
    await chrome.storage.session.set({ lastStatus: { name, at: Date.now(), status: last } });
    if (!last.ok) break;
    if (!last.json_exists) {
      notify('Filament supprimé ?', `Bambu Studio a retiré « ${name} ». Regarde la sauvegarde dans le dossier BambuFilamentInjector.`);
      return;
    }
    if (last.synced) {
      notify('Filament prêt dans Bambu Studio', `« ${name} » est chargé et synchronisé (${last.setting_id}). Appareil > AMS > bobine > liste des filaments.`);
      return;
    }
  }
  if (last && last.ok && last.json_exists) {
    notify('Filament écrit', `« ${name} » est en place. Pas encore synchronisé (normal si Studio n'est pas connecté) : il apparaîtra dans la liste AMS.`);
  }
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || msg.type !== 'native' || sender.id !== chrome.runtime.id) return false;
  (async () => {
    const resp = await native(msg.payload);
    if (msg.payload && msg.payload.cmd === 'create') {
      await chrome.storage.session.set({ lastCreate: { at: Date.now(), resp } });
      if (resp.ok) {
        if (resp.relaunched) followUp(resp.uid, resp.name);
        else notify('Filament créé', `« ${resp.name} » écrit. Ouvre Bambu Studio : il apparaîtra dans la liste AMS.`);
      }
    }
    sendResponse(resp);
  })();
  return true; // async response
});
