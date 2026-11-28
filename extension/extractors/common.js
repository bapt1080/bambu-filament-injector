/* Bambu Filament Injector — shared extraction helpers (injected into the page on click).
 * Read-only access to the DOM of the page the user opened: no network requests. */
(function (g) {
  const BFI = (g.BFI = g.BFI || {});
  BFI.extractors = BFI.extractors || [];

  /** Visible text lines (text nodes in document order, excluding script/style). */
  BFI.textLines = function (doc) {
    const out = [];
    const skip = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'SVG']);
    const walk = (node) => {
      for (let c = node.firstChild; c; c = c.nextSibling) {
        if (c.nodeType === 3) {
          const t = c.nodeValue.replace(/\s+/g, ' ').trim();
          if (t) out.push(t);
        } else if (c.nodeType === 1 && !skip.has(c.nodeName.toUpperCase())) {
          walk(c);
        }
      }
    };
    if (doc.body) walk(doc.body);
    return out;
  };

  BFI.toNum = function (s) {
    if (s === null || s === undefined || s === '') return null;
    if (typeof s === 'number') return isFinite(s) ? s : null;
    const m = String(s).replace(',', '.').match(/-?\d+(?:\.\d+)?/);
    return m ? parseFloat(m[0]) : null;
  };

  /** Find a label (regex, on line-joined text) then a value in the characters
   * that follow; stop at the next line that looks like a label (“xxx:”). */
  BFI.findLabel = function (text, labelRe, valueRe, maxChars) {
    maxChars = maxChars || 90;
    const flags = labelRe.flags.replace(/[gm]/g, '') + 'gm';
    const re = new RegExp(labelRe.source, flags);
    let m;
    while ((m = re.exec(text))) {
      if (m[0] === '') { re.lastIndex++; continue; }
      let seg = text.slice(m.index + m[0].length, m.index + m[0].length + maxChars);
      const nl = seg.search(/\n[^\n]{1,60}:[ \t]*(\n|$)/);
      if (nl >= 0) seg = seg.slice(0, nl);
      const vm = seg.match(valueRe);
      if (vm) return vm;
    }
    return null;
  };

  const RANGE = /(\d{2,3}(?:[.,]\d)?)\s*(?:°C)?\s*(?:-|–|—|~|à|to)\s*(\d{2,3}(?:[.,]\d)?)\s*°\s*C/i;
  const SINGLE_C = /(\d{2,3}(?:[.,]\d)?)\s*°\s*C/i;

  /** Label-based extraction (English + French). */
  BFI.labelExtract = function (doc) {
    const L = BFI.textLines(doc).join('\n');
    const r = {};
    const range = (labelRe) => {
      const m = BFI.findLabel(L, labelRe, RANGE);
      if (m) return [BFI.toNum(m[1]), BFI.toNum(m[2])];
      const s = BFI.findLabel(L, labelRe, SINGLE_C);
      if (s) return [BFI.toNum(s[1]), BFI.toNum(s[1])];
      return null;
    };
    const noz = range(/^(nozzle(?: temp(?:erature)?)?|printing temp(?:erature)?|extruder temp(?:erature)?|buse|température (?:de |d'|d’)?(?:la )?buse|température d['’]impression|température d['’]extrusion)(?![\w])\s*:?/i);
    if (noz) { r.nozzle_min = noz[0]; r.nozzle_max = noz[1]; }
    const bed = range(/^(bed(?: temp(?:erature)?)?|heated bed|build plate temp(?:erature)?|plateau|lit|température (?:du |de )?(?:plateau|lit))(?![\w])\s*:?/i);
    if (bed) { r.bed_min = bed[0]; r.bed_max = bed[1]; }
    let m;
    if ((m = BFI.findLabel(L, /^(density|densité)(?![\w])\s*:?/i, /(\d+(?:[.,]\d+)?)\s*g\s*\/\s*cm/i))) r.density = BFI.toNum(m[1]);
    if ((m = BFI.findLabel(L, /^(diameter|diamètre)(?![\w])\s*:?/i, /(\d(?:[.,]\d+)?)\s*mm/i))) r.diameter = BFI.toNum(m[1]);
    if ((m = BFI.findLabel(L, /^(softening temp(?:erature)?|température de ramollissement|vicat)(?![\w])\s*:?/i, SINGLE_C))) r.softening_temp = BFI.toNum(m[1]);
    if ((m = BFI.findLabel(L, /^(chamber temp(?:erature)?|température (?:du )?caisson)(?![\w])\s*:?/i, SINGLE_C))) r.chamber_temp = BFI.toNum(m[1]);
    if ((m = BFI.findLabel(L, /pressure advance\s*\(k[- ]?value\)\s*:?|^k[- ]value\s*:?/i, /^\s*(0?[.,]\d+|\d+(?:[.,]\d+)?)(?=\s|$)/, 20))) r.k_value = BFI.toNum(m[1]);
    if ((m = BFI.findLabel(L, /max(?:imum)?\s+volumetric(?:\s+vol\.)?(?:\s+speed)?|débit volumétrique(?: max(?:imal)?)?/i, /(\d+(?:[.,]\d+)?)\s*mm(?:³|3|\^3)\s*\/\s*s/i))) r.max_volumetric_speed = BFI.toNum(m[1]);
    if ((m = BFI.findLabel(L, /^(flow ratio|ratio de débit|rapport de débit)(?![\w])\s*:?/i, /^\s*(\d(?:[.,]\d+)?)(?=\s|$)/, 20))) r.flow_ratio = BFI.toNum(m[1]);
    if ((m = BFI.findLabel(L, /^(rgb|hex|couleur hex)(?![\w])\s*:?/i, /#([0-9A-F]{6})\b/i, 30))) r.rgb = '#' + m[1].toUpperCase();
    if ((m = BFI.findLabel(L, /^(drying temp|température de séchage)(?![\w])\s*:?/i, SINGLE_C))) r.dry_temp = BFI.toNum(m[1]);
    if ((m = BFI.findLabel(L, /^(dry(?:ing)? time|durée de séchage)(?![\w])\s*:?/i, /^\s*(\d+(?:[.,]\d+)?)\s*h/i))) r.dry_time = BFI.toNum(m[1]);
    return r;
  };

  /** schema.org Product data (JSON-LD). */
  BFI.jsonLdProduct = function (doc) {
    const out = {};
    const scripts = doc.querySelectorAll('script[type="application/ld+json"]');
    for (const s of scripts) {
      let data;
      try { data = JSON.parse(s.textContent); } catch (e) { continue; }
      const items = Array.isArray(data) ? data : (data['@graph'] || [data]);
      for (const it of items) {
        if (!it || (it['@type'] !== 'Product' && !(Array.isArray(it['@type']) && it['@type'].includes('Product')))) continue;
        out.title = it.name || out.title;
        const b = it.brand; out.brand = (b && (b.name || (typeof b === 'string' ? b : null))) || out.brand;
        if (it.material) out.material = it.material;
        if (it.color) out.color_name = it.color;
        const of = it.offers;
        if (of) {
          const price = BFI.toNum(of.lowPrice !== undefined ? of.lowPrice : of.price);
          if (price) out.price = { amount: price, currency: of.priceCurrency || '', source: 'json-ld' };
        }
      }
    }
    return out;
  };

  /** Merge: the first source that has a value wins. */
  BFI.merge = function (...objs) {
    const r = {};
    for (const o of objs) for (const k in o) if (r[k] === undefined || r[k] === null || r[k] === '') r[k] = o[k];
    return r;
  };
})(globalThis);
