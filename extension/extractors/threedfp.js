/* 3dfilamentprofiles.com extractor (pages /filament/details/<id>).
 * Method 1: React Server Components data already in the page (self.__next_f),
 *           "filament" object (properties + default_properties) — language-independent.
 * Method 2: visible text labels (fallback if the site changes).
 * Method 3: schema.org Product JSON-LD (brand, material, colour, price).
 * The site's terms forbid scraping/automation: only the open page is read,
 * on the user's click, with no network request. */
(function (g) {
  const BFI = g.BFI;

  function rscText(doc) {
    let s = '';
    for (const sc of doc.querySelectorAll('script')) {
      const t = sc.textContent || '';
      if (t.indexOf('self.__next_f.push(') === -1) continue;
      const a = t.indexOf('self.__next_f.push(');
      const b = t.lastIndexOf(')');
      try {
        const arr = JSON.parse(t.slice(a + 'self.__next_f.push('.length, b));
        if (arr.length > 1 && typeof arr[1] === 'string') s += arr[1];
      } catch (e) { /* non-JSON chunk: ignored */ }
    }
    return s;
  }

  function balancedObject(s, start) {
    let depth = 0, inStr = false, esc = false;
    for (let k = start; k < s.length; k++) {
      const c = s[k];
      if (inStr) {
        if (esc) esc = false; else if (c === '\\') esc = true; else if (c === '"') inStr = false;
      } else if (c === '"') inStr = true;
      else if (c === '{') depth++;
      else if (c === '}') { depth--; if (depth === 0) return s.slice(start, k + 1); }
    }
    return null;
  }

  function findFilament(s, id) {
    const keys = id ? ['"filament":{"id":' + id + ','] : [];
    keys.push('"filament":{"id":');
    for (const key of keys) {
      let from = 0, i;
      while ((i = s.indexOf(key, from)) !== -1) {
        const st = i + '"filament":'.length;
        const txt = balancedObject(s, st);
        from = i + key.length;
        if (!txt) continue;
        try {
          const o = JSON.parse(txt);
          if (o && (o.properties || o.default_properties)) return o;
        } catch (e) { /* suivant */ }
      }
    }
    return null;
  }

  function pickPrice(priceData, weightG) {
    const prods = priceData && priceData.products;
    if (!prods) return null;
    const list = Object.keys(prods).map((k) => ({ key: k, p: prods[k] }))
      .filter((x) => x.p && typeof x.p.price === 'number' && x.p.price > 0);
    const order = ['FR:', 'BE:', 'DE:', 'ES:', 'IT:', 'NL:'];
    list.sort((a, b) => {
      const ra = order.findIndex((o) => a.key.startsWith(o)), rb = order.findIndex((o) => b.key.startsWith(o));
      const ea = a.p.currency === 'EUR' ? 0 : 1, eb = b.p.currency === 'EUR' ? 0 : 1;
      return (ea - eb) || ((ra < 0 ? 99 : ra) - (rb < 0 ? 99 : rb)) || (a.p.price - b.p.price);
    });
    if (!list.length) return null;
    const best = list[0];
    return { amount: best.p.price, currency: best.p.currency || '', market: best.key.split(':')[0],
             source: 'price_data', weight_g: weightG || null };
  }

  function fromRecord(o) {
    const d = o.default_properties || {}, p = o.properties || {};
    const v = (k) => (p[k] !== null && p[k] !== undefined && p[k] !== '' ? p[k] : (d[k] !== undefined ? d[k] : null));
    const scale = (x) => (x !== null && x > 20 ? x / 1000 : x);
    const weight = v('nominal_weight');
    const r = {
      brand: o.brand_name, material: o.material, line: o.material_type, color_name: o.color,
      rgb: o.rgb || v('measured_rgb'),
      nozzle_min: v('temp_min'), nozzle_max: v('temp_max'),
      bed_min: v('bed_temp_min'), bed_max: v('bed_temp_max'),
      density: scale(v('density')), diameter: scale(v('diameter')),
      flow_ratio: v('flow_ratio'), max_volumetric_speed: v('max_volumetric_speed'),
      softening_temp: v('softening_temp'), chamber_temp: v('chamber_temp'), k_value: v('k_value'),
      dry_temp: v('dry_temp_max'), dry_time: v('dry_time'), weight_g: weight,
      site_id: o.id,
    };
    const price = pickPrice(o.price_data, weight);
    if (price) r.price = price;
    return r;
  }

  BFI.extractors.push({
    id: '3dfilamentprofiles',
    label: '3D Filament Profiles',
    matches: (url) => /^https:\/\/(www\.)?3dfilamentprofiles\.com\/filament\/details\/\d+/i.test(url),
    extract(doc, url) {
      const idm = String(url).match(/\/filament\/details\/(\d+)/);
      const id = idm ? idm[1] : null;
      const methods = [];
      let rsc = {};
      try {
        const o = findFilament(rscText(doc), id);
        if (o) { rsc = fromRecord(o); methods.push('rsc'); }
      } catch (e) { /* fallback */ }
      const lab = BFI.labelExtract(doc);
      if (Object.keys(lab).length) methods.push('labels');
      const ld = BFI.jsonLdProduct(doc);
      if (Object.keys(ld).length) methods.push('json-ld');
      // Title “<Brand> <Material> <Line> <Color>” if nothing else is available
      const r = BFI.merge(rsc, lab, ld);
      return { record: r, methods };
    },
  });
  BFI._threedfp = { rscText, findFilament, fromRecord, pickPrice };
})(globalThis);
