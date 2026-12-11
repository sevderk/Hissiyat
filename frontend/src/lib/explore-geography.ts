import {EXPLORE_COUNTRY_SET} from './country-labels.ts';

export function isExploreCountry(code: string) {
  return /^[A-Z]{2}$/.test(code) && EXPLORE_COUNTRY_SET.has(code);
}
