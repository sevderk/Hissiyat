const enNames = new Intl.DisplayNames('en-US', {type: 'region', fallback: 'none'});
const trNames = new Intl.DisplayNames('tr', {type: 'region', fallback: 'none'});
// Exclude non-country CLDR/ISO macro and exceptionally reserved codes (including CQ = Sark,
// which is not a Google Trends region and drifts between Node.js SSR ICU and Chrome ICU in tr).
const notCountry = new Set([
  'AC', 'CP', 'CQ', 'DG', 'EA', 'EU', 'EZ', 'IC', 'QO', 'TA', 'UN', 'XA', 'XB', 'XK', 'ZZ',
]);

export function isExploreCountry(code: string) {
  if (!/^[A-Z]{2}$/.test(code) || notCountry.has(code)) return false;
  if (new Intl.Locale('und-' + code).region !== code) return false;
  const enLabel = enNames.of(code);
  const trLabel = trNames.of(code);
  return Boolean(enLabel && trLabel && enLabel !== code && trLabel !== code);
}
