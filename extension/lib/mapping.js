/* Convert an extracted record -> form fields / host request.
 * Shared by the popup and Node tests (CommonJS export when available). */
(function (g) {
  const TYPES = ['PLA', 'ABS', 'ASA', 'ASA-CF', 'PETG', 'PCTG', 'TPU', 'TPU-AMS', 'PC', 'PA', 'PA-CF', 'PA-GF',
    'PA6-CF', 'PLA-CF', 'PET-CF', 'PETG-CF', 'PVA', 'HIPS', 'PLA-AERO', 'PPS', 'PPS-CF', 'PPA-CF', 'PPA-GF',
    'ABS-GF', 'ASA-AERO', 'PE', 'PP', 'EVA', 'PHA', 'BVOH', 'PE-CF', 'PP-CF', 'PP-GF'];
  // Characters rejected by Bambu Studio’s Create Filament dialog + forbidden on Windows.
  const BLOCKED = new Set('\t\n\r\v!#$%&()*,.;<>?@\\^_|~/:"'.split(''));
  const FORBIDDEN_VENDORS = ['bambu', 'generic'];

  function guessType(material, line) {
    const s = ' ' + String((material || '') + ' ' + (line || '')).toUpperCase().replace(/[_/]/g, ' ') + ' ';
    const has = (re) => re.test(s);
    const cf = has(/[\s-]CF\b|CARBON/), gf = has(/[\s-]GF\b|GLASS/);
    if (has(/\bPPA\b/)) return cf ? 'PPA-CF' : 'PPA-GF';
    if (has(/\bPPS\b/)) return cf ? 'PPS-CF' : 'PPS';
    if (has(/\bPA6\b|\bPA ?6\b|NYLON ?6\b/) && cf) return 'PA6-CF';
    if (has(/\bPA\d*\b|NYLON/)) return cf ? 'PA-CF' : gf ? 'PA-GF' : 'PA';
    if (has(/\bPCTG\b/)) return 'PCTG';
    if (has(/\bPETG\b|\bPET-G\b|\bPET G\b/)) return cf ? 'PETG-CF' : 'PETG';
    if (has(/\bPET\b/)) return cf ? 'PET-CF' : 'PETG';
    if (has(/\bTPU\b|\bTPE\b|FLEX/)) return has(/FOR AMS|\bAMS\b/) ? 'TPU-AMS' : 'TPU';
    if (has(/\bASA\b/)) return cf ? 'ASA-CF' : has(/AERO/) ? 'ASA-AERO' : 'ASA';
    if (has(/\bABS\b/)) return gf ? 'ABS-GF' : 'ABS';
    if (has(/\bHIPS\b/)) return 'HIPS';
    if (has(/\bPVA\b/)) return 'PVA';
    if (has(/\bBVOH\b/)) return 'BVOH';
    if (has(/\bPHA\b/)) return 'PHA';
    if (has(/\bEVA\b/)) return 'EVA';
    if (has(/\bPC\b|POLYCARBONATE/)) return 'PC';
    if (has(/\bPP\b|POLYPROPYLENE/)) return cf ? 'PP-CF' : gf ? 'PP-GF' : 'PP';
    if (has(/\bPE\b/)) return cf ? 'PE-CF' : 'PE';
    if (has(/\bPLA\b|PLA\+/)) return cf ? 'PLA-CF' : has(/AERO/) ? 'PLA-AERO' : 'PLA';
    return 'PLA';
  }

  function sanitize(s) {
    let out = String(s || '')
      .replace(/(\d)[.,](\d)/g, '$1-$2')
      .replace(/[\/_]/g, ' ')
      .replace(/&/g, ' ');
    out = Array.from(out).filter((c) => !BLOCKED.has(c) && c.charCodeAt(0) >= 32).join('');
    return out.replace(/\s+/g, ' ').trim().slice(0, 48);
  }

  function invalidChars(s) {
    return Array.from(new Set(Array.from(String(s || '')).filter((c) => BLOCKED.has(c) || c.charCodeAt(0) < 32)));
  }

  /** Serial: material variant (+, Silk, Matte…) + product line (e.g. “2.0” -> “2-0”). */
  function guessSerial(material, line, type) {
    let mod = String(material || '');
    const base = String(type || '').split('-')[0];
    if (base) mod = mod.replace(new RegExp('\\b' + base + '\\b', 'i'), ' ');
    mod = mod.replace(/\b(CF|GF)\b/gi, ' ');
    if (/\+/.test(mod)) mod = mod.replace(/\/\s*pro\b/i, '').replace(/\s*\+\s*/, ' + ');
    const parts = [sanitize(mod), sanitize(line)].filter(Boolean);
    let s = parts.join(' ').replace(/\s+/g, ' ').trim();
    return s || 'Basic';
  }

  function hexColor(c) {
    if (!c) return '';
    const m = String(c).match(/#?([0-9a-f]{6})\b/i);
    return m ? '#' + m[1].toUpperCase() : '';
  }

  function round(x, d) {
    if (x === null || x === undefined || x === '' || isNaN(x)) return '';
    const f = Math.pow(10, d || 0);
    return String(Math.round(Number(x) * f) / f);
  }

  /** Extracted record -> form values (strings). */
  function toForm(rec, opts) {
    rec = rec || {};
    opts = opts || {};
    const type = guessType(rec.material || rec.title, rec.line);
    let serial = guessSerial(rec.material, rec.line, type);
    if (opts.colorInName && rec.color_name) serial = sanitize(serial + ' ' + rec.color_name);
    let cost = '';
    if (rec.price && rec.price.amount) {
      const w = rec.price.weight_g || rec.weight_g || 1000;
      cost = round(rec.price.amount / (w / 1000), 2);
    }
    return {
      vendor: sanitize(rec.brand || ''),
      type, serial,
      color_name: rec.color_name || '',
      color: hexColor(rec.rgb),
      nozzle_min: round(rec.nozzle_min), nozzle_max: round(rec.nozzle_max), nozzle_temp: '',
      bed_min: round(rec.bed_min), bed_max: round(rec.bed_max), bed_temp: '',
      density: round(rec.density, 3), diameter: round(rec.diameter, 2),
      flow_ratio: round(rec.flow_ratio, 3), max_volumetric_speed: round(rec.max_volumetric_speed, 1),
      softening_temp: round(rec.softening_temp), chamber_temp: round(rec.chamber_temp),
      k_value: round(rec.k_value, 4), cost_per_kg: cost,
      price_currency: rec.price ? rec.price.currency || '' : '',
      hint: [rec.material, rec.line, rec.title].filter(Boolean).join(' '),
    };
  }

  const NUM_FIELDS = ['nozzle_min', 'nozzle_max', 'nozzle_temp', 'bed_min', 'bed_max', 'bed_temp', 'density',
    'diameter', 'flow_ratio', 'max_volumetric_speed', 'softening_temp', 'chamber_temp', 'k_value', 'cost_per_kg'];

  /** Form -> host dry_run/create request. */
  function toRequest(form, ctx) {
    const values = {};
    for (const k of NUM_FIELDS) {
      const v = String(form[k] === undefined ? '' : form[k]).trim().replace(',', '.');
      if (v !== '') values[k] = Number(v);
    }
    if (form.color) values.color = form.color;
    return {
      uid: ctx.uid || undefined, printer: ctx.printer, base: ctx.base,
      vendor: String(form.vendor || '').trim(), type: form.type, serial: String(form.serial || '').trim(),
      values, options: { with_k: !!ctx.withK, close_studio: !!ctx.closeStudio, relaunch: !!ctx.relaunch,
        studio_exe: ctx.studioExe || undefined },
      source_url: ctx.sourceUrl || undefined,
    };
  }

  function validate(form) {
    const errs = [];
    if (!String(form.vendor || '').trim()) errs.push('Marque vide');
    if (FORBIDDEN_VENDORS.includes(String(form.vendor || '').trim().toLowerCase())) errs.push('« Bambu » et « Generic » sont interdits comme marque');
    if (!String(form.serial || '').trim()) errs.push('Série vide');
    for (const f of ['vendor', 'serial']) {
      const bad = invalidChars(form[f]);
      if (bad.length) errs.push((f === 'vendor' ? 'Marque' : 'Série') + ' : caractères refusés par Bambu Studio ' + bad.map((c) => JSON.stringify(c)).join(' '));
    }
    if (!TYPES.includes(form.type)) errs.push('Type inconnu');
    return errs;
  }

  function presetName(form, printer) {
    const t = form.type === 'PLA-AERO' ? 'PLA Aero' : form.type;
    return `${String(form.vendor || '').trim()} ${t} ${String(form.serial || '').trim()} @${printer || '?'}`;
  }

  const api = { TYPES, guessType, guessSerial, sanitize, invalidChars, hexColor, toForm, toRequest, validate, presetName, NUM_FIELDS };
  g.BFIMap = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
