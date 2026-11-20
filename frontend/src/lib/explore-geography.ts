const names = new Intl.DisplayNames('en-US', {type: 'region', fallback: 'none'});
const notCountry = new Set(['AC', 'CP', 'DG', 'EA', 'EU', 'EZ', 'IC', 'QO', 'TA', 'UN', 'XA', 'XB', 'XK', 'ZZ']);

export function isExploreCountry(code: string) {
  return /^[A-Z]{2}$/.test(code) && !notCountry.has(code) &&
    new Intl.Locale('und-' + code).region === code && names.of(code) !== undefined;
}
