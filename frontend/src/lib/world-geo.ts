export type GeoMapCountryCell = {
  country: string;
  value: number;
  peak_value: number;
  peak_day: string | null;
  share_percent: number;
  intensity: number;
  rank: number;
  edition?: string;
  title?: string;
  label_tr?: string;
  label_en?: string;
  multicountry?: boolean;
};

export type GeoMapWikiItem = {
  edition: string;
  title: string;
  country: string;
  label_tr: string;
  label_en: string;
  multicountry: boolean;
  total_views: number;
  mean_daily_views: number;
  peak_views: number;
  peak_day: string | null;
  observed_days: number;
  article_url: string;
  rank: number;
  share_percent: number;
  intensity: number;
};

export type GeoMapTrendsItem = {
  country: string;
  mean_score: number;
  peak_score: number;
  peak_day: string | null;
  observed_periods: number;
  cadence: string;
  rank: number;
  share_percent: number;
  intensity: number;
};

export type SpreadStats = {
  index: number;
  label: 'global' | 'regional' | 'hyper_local' | 'unavailable';
  top3_share_percent: number;
};

export type GlobalAttentionResponse = {
  topic: string;
  base_edition: 'tr' | 'en';
  start: string;
  end: string;
  default_layer: 'trends' | 'wikipedia';
  wikipedia: {
    status: 'ok' | 'empty' | 'not_found' | 'unavailable';
    editions_discovered: number;
    editions_active: number;
    total_views: number;
    items: GeoMapWikiItem[];
    country_map: Record<string, GeoMapCountryCell>;
    spread: SpreadStats;
    note_tr: string;
    note_en: string;
  };
  trends: {
    status: 'ok' | 'not_configured' | 'unavailable';
    countries_queried: number;
    countries_active: number;
    items: GeoMapTrendsItem[];
    country_map: Record<string, GeoMapCountryCell>;
    spread: SpreadStats;
    note_tr: string;
    note_en: string;
  };
  insights: {
    spread: SpreadStats;
    top_region: {
      layer: 'trends' | 'wikipedia';
      country: string;
      edition?: string;
      label_tr?: string;
      label_en?: string;
      value: number;
      share_percent: number;
      peak_day: string | null;
    } | null;
    cross_layer_contrast: {
      overlap_countries: number;
      search_led: {country: string; trends_share: number; wiki_share: number; gap: number} | null;
      wiki_led: {country: string; trends_share: number; wiki_share: number; gap: number} | null;
    } | null;
  };
  collected_at: string;
  cached: boolean;
};

export type WorldCountryShape = {
  code: string;
  d: string;
  cx: number;
  cy: number;
};

export const WORLD_VIEWBOX = '0 0 960 470';

/** Kavrayskiy VII projection tuned for -58°..+78° latitude into 960x470 SVG canvas. */
export function projectLonLat(lon: number, lat: number): [number, number] {
  const clampedLat = Math.max(-60, Math.min(80, lat));
  const lam = (lon * Math.PI) / 180;
  const phi = (clampedLat * Math.PI) / 180;
  const xRaw = 1.5 * lam * Math.sqrt(Math.max(0.02, 1 / 3 - (phi / Math.PI) ** 2));
  const sx = 480 + (xRaw / 2.76) * 462;
  const sy = 266 - (clampedLat / 80) * 242;
  return [Math.round(sx * 10) / 10, Math.round(sy * 10) / 10];
}

function ringsToPath(rings: [number, number][][]): {d: string; cx: number; cy: number} {
  let d = '';
  let sumX = 0;
  let sumY = 0;
  let count = 0;
  // Use the largest ring for centroid so islands don't skew label placement.
  let mainRing = rings[0];
  for (const ring of rings) {
    if (ring.length > mainRing.length) mainRing = ring;
    const pts = ring.map(([lon, lat]) => projectLonLat(lon, lat));
    if (pts.length < 3) continue;
    d += `M${pts[0][0]},${pts[0][1]}` + pts.slice(1).map(([x, y]) => `L${x},${y}`).join('') + 'Z ';
  }
  for (const [lon, lat] of mainRing) {
    const [x, y] = projectLonLat(lon, lat);
    sumX += x;
    sumY += y;
    count += 1;
  }
  return {
    d: d.trim(),
    cx: count ? Math.round((sumX / count) * 10) / 10 : 480,
    cy: count ? Math.round((sumY / count) * 10) / 10 : 235,
  };
}

// Simplified Natural-Earth-style polygon rings [lon, lat] across all major world regions.
const RAW_POLYGONS: Record<string, [number, number][][]> = {
  // North America
  CA: [[[-141, 69], [-128, 70], [-110, 68], [-94, 63], [-80, 62], [-64, 60], [-56, 52], [-60, 46], [-67, 45], [-75, 45], [-83, 42], [-95, 49], [-123, 49], [-130, 55], [-141, 60]]],
  US: [
    [[-124, 49], [-95, 49], [-83, 42], [-75, 45], [-67, 45], [-70, 41], [-75, 36], [-80, 26], [-83, 30], [-90, 29], [-97, 26], [-104, 29], [-117, 32], [-124, 40]],
    [[-165, 60], [-162, 68], [-141, 69], [-141, 60], [-152, 58]],
  ],
  MX: [[[-117, 32], [-104, 29], [-97, 26], [-96, 19], [-90, 21], [-87, 21], [-89, 16], [-93, 15], [-104, 19], [-110, 24], [-115, 30]]],
  GL: [[[-52, 60], [-42, 61], [-22, 70], [-18, 78], [-48, 79], [-68, 76], [-56, 68]]],
  // South America
  CO: [[[-78, 9], [-72, 12], [-70, 6], [-67, 1], [-71, -3], [-76, 0], [-79, 2]]],
  VE: [[[-72, 12], [-61, 10], [-60, 6], [-64, 2], [-67, 1], [-70, 6]]],
  PE: [[[-81, -4], [-76, 0], [-70, -4], [-69, -12], [-70, -18], [-76, -15], [-79, -9]]],
  BR: [[[-73, -7], [-67, 1], [-60, 5], [-50, 1], [-41, -3], [-35, -6], [-38, -14], [-41, -22], [-48, -26], [-53, -33], [-57, -29], [-58, -20], [-65, -12], [-70, -10]]],
  AR: [[[-67, -22], [-58, -26], [-54, -27], [-57, -35], [-64, -41], [-67, -53], [-72, -52], [-71, -40], [-69, -28]]],
  CL: [[[-70, -18], [-67, -23], [-70, -34], [-72, -45], [-74, -54], [-75, -45], [-72, -33], [-71, -22]]],
  // Western & Northern Europe
  IS: [[[-24, 65], [-18, 66], [-14, 65], [-17, 63], [-23, 64]]],
  IE: [[[-10, 54], [-6, 55], [-6, 52], [-10, 51.5]]],
  GB: [[[-6, 58.5], [-2, 58], [1.5, 52.5], [1, 51], [-5.5, 50], [-4.5, 53], [-5.5, 55.5]]],
  PT: [[[-9.5, 42], [-6.5, 42], [-7, 37], [-9, 37]]],
  ES: [[[-9.2, 43.5], [-1.8, 43.3], [3.2, 42.3], [0.5, 39], [-2, 36.5], [-6.5, 36.5], [-7, 37], [-6.5, 42]]],
  FR: [[[-4.8, 48.5], [2.5, 51], [8, 49], [7.2, 46.2], [7.5, 43.7], [3.2, 42.5], [-1.8, 43.3], [-1.5, 46.5]]],
  BE: [[[2.5, 51], [5.8, 51.2], [6.1, 49.5], [4, 49.8], [2.5, 50.8]]],
  NL: [[[3.4, 51.4], [5.5, 53.3], [7.2, 53.2], [6.7, 51.4], [5.5, 51.2]]],
  DE: [[[6, 51.3], [8.5, 54.8], [14.2, 53.9], [14.8, 51], [13.5, 48.5], [10.2, 47.4], [7.6, 47.6], [6.2, 49.5]]],
  CH: [[[6, 46.2], [7.6, 47.6], [10.4, 46.8], [9.6, 46], [7.2, 45.9]]],
  AT: [[[9.6, 47.4], [13.5, 48.5], [16.9, 48.6], [16.4, 46.7], [13.5, 46.5], [10.4, 46.8]]],
  IT: [[[7.2, 45.8], [13.6, 46.5], [13.8, 45.5], [12.5, 44], [16.2, 41.8], [18.4, 40], [16, 38], [15.5, 38], [12.5, 41.8], [9.8, 44], [7.5, 43.8]]],
  NO: [[[5, 59], [8, 63], [14, 68], [24, 71], [30, 70], [25, 68.5], [16, 66], [12, 61], [10, 59]]],
  SE: [[[11.5, 58.5], [12, 61], [16, 66], [23, 68.5], [24, 65.8], [19, 60], [16.5, 56], [13, 55.5]]],
  FI: [[[21, 60], [21.5, 65.5], [25, 69.5], [30, 69], [31, 63], [27.5, 60.5]]],
  DK: [[[8.2, 55], [10.5, 57.7], [12.6, 55.7], [9.5, 54.8]]],
  // Central & Eastern Europe
  PL: [[[14.2, 53.9], [19.5, 54.5], [23.6, 53.8], [23.9, 50.3], [22.5, 49], [18.8, 49.5], [14.8, 51]]],
  CZ: [[[12.2, 50.3], [14.8, 51], [18.8, 49.5], [16.9, 48.6], [13.5, 48.6]]],
  HU: [[[16.4, 47.8], [20.5, 48.5], [22.8, 48], [21.4, 46], [17.4, 46]]],
  RO: [[[20.3, 46], [23.5, 48], [28.2, 47.5], [29.6, 45.2], [28.5, 43.7], [22.5, 44.1]]],
  BG: [[[22.5, 44.1], [28.5, 43.7], [28, 42], [26.3, 41.7], [22.5, 42]]],
  GR: [[[19.5, 40], [26.3, 41.6], [26, 40.5], [24, 37.7], [22.5, 36.5], [20.5, 38.5]]],
  UA: [[[22.2, 48.4], [24, 51.8], [32.5, 52.2], [40, 49.5], [38.2, 47], [34, 44.5], [30.5, 46.2], [28.2, 47.5]]],
  BY: [[[23.6, 53.8], [28.2, 56], [32.5, 54], [32.5, 52.2], [24, 51.8]]],
  RU: [[[28, 60], [32, 68], [55, 70], [85, 73], [125, 72], [168, 67], [162, 58], [141, 53], [134, 43], [120, 50], [96, 51], [76, 54], [52, 51], [44, 43], [39, 46], [38, 51], [32.5, 54], [28.2, 56]]],
  // Turkey & Middle East
  TR: [[[26.1, 41.8], [28, 42], [32, 42], [37, 41.3], [41.6, 41.5], [44.8, 39.7], [44.6, 37.2], [41.5, 37], [36.2, 36.1], [33, 36.1], [29, 36.6], [26.2, 38.5], [26.2, 40.5]]],
  IR: [[[44.8, 39.6], [49, 38.4], [54, 37.5], [61, 36.5], [63, 29.5], [61.5, 25.2], [56.5, 26.8], [49, 30], [45.5, 34]]],
  IQ: [[[39, 33.4], [42.4, 37.2], [45.5, 35.5], [48.5, 30], [46.5, 29], [39.5, 32]]],
  SA: [[[34.8, 29.3], [39.5, 32], [47.5, 29], [50.8, 25], [55.5, 22.5], [52, 19], [43, 16.5], [39, 21.5], [35.5, 27]]],
  // Africa
  MA: [[[-10, 30], [-5.5, 35.8], [-1.8, 35], [-2.5, 31], [-9, 28]]],
  DZ: [[[-2, 35], [8.5, 37], [11.5, 25], [5, 19.5], [-4.5, 24.5], [-8.5, 27.5]]],
  LY: [[[9.5, 33], [25, 31.8], [25, 20], [15, 23], [11.5, 25]]],
  EG: [[[25, 31.6], [34.2, 31.3], [35.5, 27.5], [36.8, 22], [25, 22]]],
  NG: [[[2.8, 6.4], [3.5, 12], [13.8, 13.5], [11.5, 6.5], [8.5, 4.5], [5, 5.5]]],
  ET: [[[33.5, 8], [38, 14.5], [43, 11.5], [47.5, 8], [41.5, 4], [35.5, 4.5]]],
  KE: [[[34, 4], [41, 4], [41.5, -1.6], [39, -4.6], [34, -1]]],
  TZ: [[[29.6, -1.5], [39, -4.6], [40.5, -10.5], [35, -11.5], [30, -8]]],
  CD: [[[12.5, -5.5], [18, 4.5], [28, 4.5], [31, 1], [29.6, -8], [27.5, -13], [22, -10.5], [16, -8]]],
  ZA: [[[16.5, -28.5], [20, -24.5], [29.5, -22.2], [32.8, -27], [28, -33], [18.5, -34.5]]],
  // Asia & Oceania
  KZ: [[[47, 49.5], [55, 51.5], [75, 54], [86, 49], [80, 42.5], [68, 41], [54, 41.5], [51, 46]]],
  PK: [[[61.5, 25.2], [63, 29.5], [70, 34], [75, 36.5], [75, 32], [71, 25], [67, 24.8]]],
  IN: [[[68.5, 23.5], [74.5, 34.5], [78.5, 34], [81, 30], [88.5, 27.5], [96, 28], [93, 22.5], [88, 21.8], [80.3, 13], [77.5, 8.1], [72.8, 19]]],
  CN: [[[74, 39], [87, 48.5], [118, 49.5], [134, 48], [124, 40], [121, 31], [119, 24], [108, 21.5], [98, 22], [96, 28], [88, 28], [78.5, 34]]],
  MN: [[[88, 49], [104, 51.5], [119, 49.5], [116, 44], [100, 42], [90, 45.5]]],
  TH: [[[98, 20], [101, 20], [105.5, 15], [102.5, 12], [100, 13.5], [100.5, 6.5], [98.5, 8], [98.5, 15]]],
  VN: [[[102.5, 22.5], [108, 21.5], [109.3, 13], [105, 8.8], [104.5, 10.5], [107, 16], [103.5, 20.5]]],
  MY: [
    [[100, 6.5], [103.5, 5], [104, 1.5], [101.5, 2.5]],
    [[110, 1.5], [118, 6.5], [118.5, 4.5], [115, 3], [110, 1]],
  ],
  PH: [[[120, 18.5], [122.5, 18], [124.2, 12.5], [126.2, 7], [122.5, 6.5], [120, 13.5]]],
  ID: [
    [[95.5, 5.5], [104, -1], [105.5, -5.8], [100, -1], [95.5, 4]],
    [[105.8, -6.2], [114.5, -8.2], [114.2, -7], [106, -6]],
    [[109, 1], [117.5, 4], [117, -3.5], [110, -3]],
    [[131, -1.5], [141, -2.5], [141, -8.5], [134, -4]],
  ],
  KR: [[[126, 37.8], [128.5, 38.2], [129.5, 35.1], [126.5, 34.6]]],
  JP: [
    [[140, 42], [145.5, 44], [144, 42], [141, 41.5]],
    [[130.5, 33.8], [136, 34.5], [140.5, 36], [141.8, 41], [139.8, 40.5], [136.5, 36.8], [131, 34.3]],
    [[129.5, 33], [131.8, 33], [131, 31], [130, 31.2]],
  ],
  AU: [[[114, -22], [129, -14], [136, -12], [142.5, -11], [153.5, -26], [150, -37.5], [139, -37], [129, -32], [115, -34], [113.5, -26]]],
  NZ: [
    [[172.8, -34.5], [178.4, -37.8], [175.3, -41.4], [173.8, -39]],
    [[172.8, -40.8], [174.2, -41.8], [169, -46.5], [166.5, -45.8], [170.5, -42.5]],
  ],
};

export const WORLD_COUNTRIES: WorldCountryShape[] = Object.entries(RAW_POLYGONS).map(([code, rings]) => {
  const {d, cx, cy} = ringsToPath(rings);
  return {code, d, cx, cy};
});

export const COUNTRY_NAMES: Record<string, {tr: string; en: string}> = {
  TR: {tr: 'Türkiye', en: 'Türkiye'},
  US: {tr: 'ABD', en: 'United States'},
  GB: {tr: 'Birleşik Krallık', en: 'United Kingdom'},
  DE: {tr: 'Almanya', en: 'Germany'},
  FR: {tr: 'Fransa', en: 'France'},
  IT: {tr: 'İtalya', en: 'Italy'},
  ES: {tr: 'İspanya', en: 'Spain'},
  NL: {tr: 'Hollanda', en: 'Netherlands'},
  BR: {tr: 'Brezilya', en: 'Brazil'},
  CA: {tr: 'Kanada', en: 'Canada'},
  AU: {tr: 'Avustralya', en: 'Australia'},
  JP: {tr: 'Japonya', en: 'Japan'},
  KR: {tr: 'Güney Kore', en: 'South Korea'},
  IN: {tr: 'Hindistan', en: 'India'},
  RU: {tr: 'Rusya', en: 'Russia'},
  PL: {tr: 'Polonya', en: 'Poland'},
  SE: {tr: 'İsveç', en: 'Sweden'},
  UA: {tr: 'Ukrayna', en: 'Ukraine'},
  SA: {tr: 'Suudi Arabistan', en: 'Saudi Arabia'},
  ID: {tr: 'Endonezya', en: 'Indonesia'},
  MX: {tr: 'Meksika', en: 'Mexico'},
  AR: {tr: 'Arjantin', en: 'Argentina'},
  CO: {tr: 'Kolombiya', en: 'Colombia'},
  CL: {tr: 'Şili', en: 'Chile'},
  PE: {tr: 'Peru', en: 'Peru'},
  VE: {tr: 'Venezuela', en: 'Venezuela'},
  PT: {tr: 'Portekiz', en: 'Portugal'},
  IE: {tr: 'İrlanda', en: 'Ireland'},
  BE: {tr: 'Belçika', en: 'Belgium'},
  CH: {tr: 'İsviçre', en: 'Switzerland'},
  AT: {tr: 'Avusturya', en: 'Austria'},
  CZ: {tr: 'Çekya', en: 'Czechia'},
  NO: {tr: 'Norveç', en: 'Norway'},
  FI: {tr: 'Finlandiya', en: 'Finland'},
  DK: {tr: 'Danimarka', en: 'Denmark'},
  GR: {tr: 'Yunanistan', en: 'Greece'},
  RO: {tr: 'Romanya', en: 'Romania'},
  BG: {tr: 'Bulgaristan', en: 'Bulgaria'},
  HU: {tr: 'Macaristan', en: 'Hungary'},
  BY: {tr: 'Belarus', en: 'Belarus'},
  KZ: {tr: 'Kazakistan', en: 'Kazakhstan'},
  CN: {tr: 'Çin', en: 'China'},
  MN: {tr: 'Moğolistan', en: 'Mongolia'},
  TH: {tr: 'Tayland', en: 'Thailand'},
  VN: {tr: 'Vietnam', en: 'Vietnam'},
  MY: {tr: 'Malezya', en: 'Malaysia'},
  PH: {tr: 'Filipinler', en: 'Philippines'},
  PK: {tr: 'Pakistan', en: 'Pakistan'},
  IR: {tr: 'İran', en: 'Iran'},
  IQ: {tr: 'Irak', en: 'Iraq'},
  EG: {tr: 'Mısır', en: 'Egypt'},
  MA: {tr: 'Fas', en: 'Morocco'},
  DZ: {tr: 'Cezayir', en: 'Algeria'},
  LY: {tr: 'Libya', en: 'Libya'},
  NG: {tr: 'Nijerya', en: 'Nigeria'},
  ET: {tr: 'Etiyopya', en: 'Ethiopia'},
  KE: {tr: 'Kenya', en: 'Kenya'},
  TZ: {tr: 'Tanzanya', en: 'Tanzania'},
  CD: {tr: 'Kongo DC', en: 'DR Congo'},
  ZA: {tr: 'Güney Afrika', en: 'South Africa'},
  NZ: {tr: 'Yeni Zelanda', en: 'New Zealand'},
  GL: {tr: 'Grönland', en: 'Greenland'},
  IS: {tr: 'İzlanda', en: 'Iceland'},
};

export function countryLabel(code: string, locale: 'tr' | 'en'): string {
  return COUNTRY_NAMES[code]?.[locale] ?? code;
}

/** Smooth sequential ramp: deep cyan -> vivid sky -> coral hotspot (tuned for Obsidian & Editorial Light). */
export function choroplethFill(intensity: number | undefined): string {
  if (intensity === undefined || intensity <= 0) return 'var(--map-land-idle)';
  if (intensity >= 82) return '#FB7185'; // Coral hotspot
  if (intensity >= 58) return '#38BDF8'; // Vivid sky cyan
  if (intensity >= 34) return '#0EA5E9'; // Electric cyan
  if (intensity >= 16) return '#0284C7'; // Deep sky
  return '#155E75'; // Subtle deep cyan
}

export const geoMapCopy = {
  tr: {
    title: 'Küresel İlgi Haritası',
    subtitle: 'Konunun dünya genelinde hangi ülke ve dil sürümlerinde arandığını ve okunduğunu keşfedin.',
    loading: '16 Wikipedia dil sürümü ve ülke bazlı arama ilgisi paralel olarak hesaplanıyor…',
    trendsLayer: 'Google Trends (Ülke Bazlı)',
    wikiLayer: 'Çok Dilli Wikipedia (Dil Sürümleri)',
    trendsInactive: 'API anahtarı yok',
    spreadTitle: 'Küresel Yayılım Endeksi',
    topRegionTitle: 'Lider Bölge / Sürüm',
    contrastTitle: 'Arama vs. Ansiklopedi Farkı',
    spreadLabels: {
      global: 'Küresel Yayılım',
      regional: 'Bölgesel Yoğunluk',
      hyper_local: 'Yerel Odaklı',
      unavailable: 'Veri yok',
    },
    top3Note: 'İlk 3 pay: %{pct}',
    searchLed: 'Arama önde',
    wikiLed: 'Wikipedia önde',
    noContrast: 'İki katman örtüştüğünde hesaplanır',
    top10Trends: 'İlk 10 Ülke (Google Trends Tutarlı Ölçek)',
    top10Wiki: 'İlk 10 Wikipedia Dil Sürümü (Toplam Görüntüleme)',
    hoverHint: 'Ayrıntı görmek için haritada bir ülkenin üzerine gelin veya listeden seçin.',
    rank: 'Sıra',
    share: 'Pay',
    peakDay: 'Zirve gün',
    viewsUnit: 'görüntüleme',
    scoreUnit: 'ort. endeks',
    legendLow: 'Düşük',
    legendHigh: 'Sıcak nokta',
    empty: 'Bu konu için küresel harita verisi alınamadı.',
    retry: 'Tekrar Dene',
    standalonePlaceholder: 'Örn. Arda Güler, Formula 1, ChatGPT, İstanbul',
    standaloneButton: 'Küresel Haritayı Oluştur',
  },
  en: {
    title: 'Global Attention Map',
    subtitle: 'Explore where in the world this topic is being searched on Google Trends and read across Wikipedia editions.',
    loading: 'Fetching up to 16 multilingual Wikipedia editions and country-level search interest in parallel…',
    trendsLayer: 'Google Trends (By Country)',
    wikiLayer: 'Multilingual Wikipedia (Editions)',
    trendsInactive: 'Key missing',
    spreadTitle: 'Global Spread Index',
    topRegionTitle: 'Top Region / Edition',
    contrastTitle: 'Search vs. Encyclopedia Gap',
    spreadLabels: {
      global: 'Worldwide Spread',
      regional: 'Regional Cluster',
      hyper_local: 'Locally Concentrated',
      unavailable: 'Unavailable',
    },
    top3Note: 'Top-3 share: {pct}%',
    searchLed: 'Search-led',
    wikiLed: 'Wiki-led',
    noContrast: 'Available when both layers overlap',
    top10Trends: 'Top 10 Countries (Consistently Scaled Trends)',
    top10Wiki: 'Top 10 Wikipedia Editions (Total Pageviews)',
    hoverHint: 'Hover any highlighted country on the map or list to inspect exact figures.',
    rank: 'Rank',
    share: 'Share',
    peakDay: 'Peak day',
    viewsUnit: 'views',
    scoreUnit: 'avg index',
    legendLow: 'Low',
    legendHigh: 'Hotspot',
    empty: 'Global attention data could not be collected for this topic.',
    retry: 'Retry',
    standalonePlaceholder: 'E.g. Arda Güler, Formula 1, ChatGPT, Istanbul',
    standaloneButton: 'Explore Global Map',
  },
} as const;

export const GEO_MAP_CLIENT_TIMEOUT_MS = 28000;

export type GeoMapFallbackParams = {
  topic: string;
  wiki_article?: string | null;
  language: 'tr' | 'en';
  start?: string | null;
  end?: string | null;
};

export type GeoMapPanelState = {
  status: 'idle' | 'loading' | 'success' | 'error';
  data: GlobalAttentionResponse | null;
  error: string | null;
};

export type GeoMapRequester = (
  path: string,
  options: {method: string; data?: unknown; signal?: AbortSignal},
) => Promise<GlobalAttentionResponse>;

/**
 * StrictMode-safe, self-abort-proof state machine for Tab 4 Global Attention Map.
 * - Never re-aborts its own request when status transitions to 'loading'.
 * - Survives React 19 dev StrictMode mount -> cleanup -> remount cleanly.
 * - Enforces a strict 28s client-side timeout with a guaranteed finally guard.
 * - Automatically falls back to standalone `POST geo-map` if `runs/{id}/geo-map` returns `not_found`.
 */
export function createGeoMapLoader() {
  let state: GeoMapPanelState = {status: 'idle', data: null, error: null};
  let activeToken: symbol | null = null;
  let activeController: AbortController | null = null;

  return {
    getState(): GeoMapPanelState {
      return state;
    },
    reset() {
      if (activeController) {
        activeController.abort();
        activeController = null;
      }
      activeToken = null;
      state = {status: 'idle', data: null, error: null};
    },
    start({
      runId,
      fallback,
      requester,
      timeoutMs = GEO_MAP_CLIENT_TIMEOUT_MS,
      onState,
      onSuccess,
    }: {
      runId: string;
      fallback?: GeoMapFallbackParams;
      requester: GeoMapRequester;
      timeoutMs?: number;
      onState: (next: GeoMapPanelState) => void;
      onSuccess?: (res: GlobalAttentionResponse) => void;
    }): () => void {
      if (state.status === 'success' && state.data !== null) {
        return () => {};
      }
      if (activeController) {
        activeController.abort();
      }
      const token = Symbol('geo-map-request');
      activeToken = token;
      const controller = new AbortController();
      activeController = controller;
      let timedOut = false;

      const timer = setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, timeoutMs);

      state = {status: 'loading', data: null, error: null};
      queueMicrotask(() => {
        if (activeToken === token) {
          onState(state);
        }
      });

      (async () => {
        try {
          let res: GlobalAttentionResponse;
          try {
            res = await requester(`runs/${runId}/geo-map`, {
              method: 'POST',
              signal: controller.signal,
            });
          } catch (firstErr) {
            const errCode = firstErr instanceof Error ? firstErr.message : '';
            if (
              errCode === 'not_found' &&
              !controller.signal.aborted &&
              fallback &&
              fallback.topic.trim().length >= 2
            ) {
              const hasDates = Boolean(fallback.start && fallback.end);
              res = await requester('geo-map', {
                method: 'POST',
                data: {
                  topic: fallback.topic.trim(),
                  ...(fallback.wiki_article ? {wiki_article: fallback.wiki_article} : {}),
                  language: fallback.language,
                  window: hasDates ? 'custom' : '30d',
                  ...(hasDates ? {start: fallback.start, end: fallback.end} : {}),
                },
                signal: controller.signal,
              });
            } else {
              throw firstErr;
            }
          }
          if (activeToken !== token) return;
          activeToken = null;
          activeController = null;
          state = {status: 'success', data: res, error: null};
          onState(state);
          onSuccess?.(res);
        } catch (err) {
          if (activeToken !== token) return;
          activeToken = null;
          activeController = null;
          const rawCode = err instanceof Error && err.message ? err.message : 'upstream_error';
          const code = timedOut || rawCode === 'AbortError' || rawCode === 'TimeoutError'
            ? 'upstream_timeout'
            : rawCode;
          state = {status: 'error', data: null, error: code};
          onState(state);
        } finally {
          clearTimeout(timer);
          if (activeToken === token) {
            activeToken = null;
            activeController = null;
            if (state.status === 'loading') {
              state = {status: 'error', data: null, error: 'upstream_timeout'};
              onState(state);
            }
          }
        }
      })();

      return () => {
        clearTimeout(timer);
        if (activeToken === token) {
          activeToken = null;
          activeController = null;
          controller.abort();
          queueMicrotask(() => {
            if (activeToken === null && state.status === 'loading') {
              state = {status: 'idle', data: null, error: null};
              onState(state);
            }
          });
        }
      };
    },
  };
}
