/* Generic extractor (any site): Product JSON-LD + FR/EN labels.
 * Always last in the list: used when no site-specific extractor matches. */
(function (g) {
  const BFI = g.BFI;
  BFI.extractors.push({
    id: 'generic',
    label: 'Page générique',
    matches: (url) => /^https?:\/\//i.test(url),
    extract(doc) {
      const ld = BFI.jsonLdProduct(doc);
      const lab = BFI.labelExtract(doc);
      const methods = [];
      if (Object.keys(ld).length) methods.push('json-ld');
      if (Object.keys(lab).length) methods.push('labels');
      const r = BFI.merge(lab, ld);
      if (!r.title) r.title = (doc.title || '').trim();
      return { record: r, methods };
    },
  });
})(globalThis);
