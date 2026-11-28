/* Last injected script: picks the extractor and returns the result to the popup
 * (value of the last expression = chrome.scripting.executeScript result). */
(function (g) {
  const url = g.location ? g.location.href : '';
  const list = (g.BFI && g.BFI.extractors) || [];
  const ex = list.find((e) => e.id !== 'generic' && e.matches(url)) || list.find((e) => e.id === 'generic');
  if (!ex) return { ok: false, error: 'Aucun extracteur' };
  try {
    const res = ex.extract(g.document, url);
    return { ok: true, extractor: ex.id, extractorLabel: ex.label, url, title: g.document.title, ...res };
  } catch (e) {
    return { ok: false, extractor: ex.id, url, error: String(e && e.message || e) };
  }
})(globalThis);
