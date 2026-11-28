import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
export const EXT = path.join(ROOT, 'extension');
export const FIXTURE = path.join(ROOT, 'tests', 'fixtures', '3dfp_details_synthetic.html');
export const FILES = ['extractors/common.js', 'extractors/threedfp.js', 'extractors/generic.js', 'content/run_extract.js'];

/** Reproduce chrome.scripting.executeScript({files}): scripts run in order, result = last expression. */
export function runExtraction(html, url) {
  const dom = new JSDOM(html, { url });
  const ctx = vm.createContext({ document: dom.window.document, location: dom.window.location, JSON, console });
  ctx.globalThis = ctx;
  let result;
  for (const f of FILES) result = vm.runInContext(fs.readFileSync(path.join(EXT, f), 'utf8'), ctx, { filename: f });
  return result;
}
