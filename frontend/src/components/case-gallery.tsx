'use client';

import {useMemo, useState} from 'react';
import {useLocale} from 'next-intl';
import {Link} from '@/i18n/navigation';
import {
  CASE_CATEGORIES,
  CASE_GALLERY,
  caseGalleryCopy,
  caseLive360Href,
  casePrefillForLocale,
  filterCaseGallery,
  type CaseCategoryId,
  type CaseStudyItem,
} from '@/lib/case-gallery';

function Sparkline({values, highlightIndex, accent}: {values: number[]; highlightIndex: number; accent: string}) {
  const max = Math.max(1, ...values);
  const min = Math.min(...values);
  const span = Math.max(1, max - min);
  const width = 180;
  const height = 44;
  const padX = 6;
  const padY = 6;
  const coords = values.map((v, i) => {
    const x = padX + (i / Math.max(1, values.length - 1)) * (width - padX * 2);
    const y = padY + (1 - (v - min) / span) * (height - padY * 2);
    return {x, y};
  });
  const linePath = coords.map((pt, i) => `${i === 0 ? 'M' : 'L'}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`).join(' ');
  const areaPath = `${linePath} L${coords[coords.length - 1].x.toFixed(1)},${height} L${coords[0].x.toFixed(1)},${height} Z`;
  const hi = coords[Math.min(highlightIndex, coords.length - 1)];

  return (
    <svg className="case-sparkline" viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      <path d={areaPath} fill={accent} fillOpacity="0.11" />
      <path d={linePath} fill="none" stroke={accent} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      {hi && (
        <>
          <circle cx={hi.x} cy={hi.y} r="5.5" fill="#F43F5E" fillOpacity="0.22" />
          <circle cx={hi.x} cy={hi.y} r="2.8" fill="#F43F5E" />
        </>
      )}
    </svg>
  );
}

function CaseCard({
  item,
  locale,
  expanded,
  onToggle,
}: {
  item: CaseStudyItem;
  locale: 'tr' | 'en';
  expanded: boolean;
  onToggle: () => void;
}) {
  const copy = caseGalleryCopy[locale];
  const category = CASE_CATEGORIES.find(c => c.id === item.category);
  const pref = casePrefillForLocale(item, locale);

  return (
    <article
      className="case-studio-card"
      data-testid={`case-card-${item.id}`}
    >
      <div className="case-card-head">
        <span className="case-cat-badge">
          <i className="obs-dot" style={{background: item.accent}} aria-hidden="true" />
          {category?.label[locale]}
        </span>
        <span className="case-angle-badge">{item.angleBadge[locale]}</span>
      </div>

      <h2 className="case-card-title">{item.title[locale]}</h2>
      <p className="case-card-hook">{item.hook[locale]}</p>

      <div className="case-card-visual">
        <Sparkline values={item.sparkline} highlightIndex={item.highlightIndex} accent="#38BDF8" />
        <span className="case-scope-chip">
          {pref.language.toUpperCase()} · {pref.geo === 'worldwide' ? 'GLOBAL' : pref.geo} · {pref.window}
        </span>
      </div>

      <ul className="case-tag-row">
        {item.tags[locale].slice(0, 4).map(tag => (
          <li key={tag}>#{tag}</li>
        ))}
      </ul>

      {expanded && (
        <div className="case-detail-drawer" data-testid={`case-detail-${item.id}`}>
          <div>
            <strong>{copy.whyItMatters}</strong>
            <p>{item.whyItMatters[locale]}</p>
          </div>
          <div>
            <strong>{copy.patternToWatch}</strong>
            <p>{item.patternToWatch[locale]}</p>
          </div>
          <div>
            <strong>{copy.suggestedComparison}</strong>
            <p>{item.suggestedComparison[locale]}</p>
          </div>
        </div>
      )}

      <div className="case-card-actions">
        <Link className={item.mode === 'compare' ? 'case-run-cta is-compare' : 'case-run-cta'} href={caseLive360Href(item, locale)}>
          {item.mode === 'compare' ? copy.runCompare : copy.runLive} →
        </Link>
        <button
          type="button"
          className="case-preview-btn"
          aria-expanded={expanded}
          onClick={onToggle}
        >
          {expanded ? copy.previewClose : copy.previewOpen}
        </button>
      </div>
    </article>
  );
}

export function CaseStudyGallery({compact = false, limit}: {compact?: boolean; limit?: number}) {
  const locale = useLocale() === 'tr' ? 'tr' : 'en';
  const copy = caseGalleryCopy[locale];
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<CaseCategoryId | 'all'>('all');
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const visible = useMemo(() => {
    const matched = filterCaseGallery(CASE_GALLERY, {query, category, locale});
    return typeof limit === 'number' ? matched.slice(0, limit) : matched;
  }, [query, category, locale, limit]);

  const categoryCounts = useMemo(() => {
    const counts: Record<string, number> = {all: filterCaseGallery(CASE_GALLERY, {query, category: 'all', locale}).length};
    for (const cat of CASE_CATEGORIES) {
      counts[cat.id] = filterCaseGallery(CASE_GALLERY, {query, category: cat.id, locale}).length;
    }
    return counts;
  }, [query, locale]);

  return (
    <section className="case-gallery-section" aria-labelledby="case-gallery-heading" data-testid="case-gallery">
      {!compact && (
        <header className="studio-subhero">
          <p className="studio-eyebrow">{copy.eyebrow}</p>
          <h1 id="case-gallery-heading">{copy.title}</h1>
          <p>{copy.subtitle}</p>
        </header>
      )}

      {!compact && (
        <div className="case-filter-bar" role="search">
          <div className="case-search-row">
            <input
              type="search"
              className="history-search-input"
              aria-label={copy.searchPlaceholder}
              placeholder={copy.searchPlaceholder}
              value={query}
              maxLength={100}
              onChange={event => setQuery(event.target.value)}
            />
            <span className="case-count-pill">{copy.resultCount.replace('{count}', String(visible.length))}</span>
          </div>
          <div className="history-kind-pills" role="group" aria-label={copy.allCategories}>
            <button
              type="button"
              className={category === 'all' ? 'history-pill is-active' : 'history-pill'}
              aria-pressed={category === 'all'}
              onClick={() => setCategory('all')}
            >
              {copy.allCategories} <span className="pill-count">{categoryCounts.all}</span>
            </button>
            {CASE_CATEGORIES.map(cat => (
              <button
                key={cat.id}
                type="button"
                className={category === cat.id ? 'history-pill is-active' : 'history-pill'}
                aria-pressed={category === cat.id}
                onClick={() => setCategory(cat.id)}
              >
                {cat.label[locale]} <span className="pill-count">{categoryCounts[cat.id]}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {visible.length === 0 ? (
        <div className="product-result-card case-empty-card">
          <p>{copy.noMatches}</p>
          <button
            type="button"
            className="product-secondary"
            onClick={() => {setQuery(''); setCategory('all');}}
          >
            {copy.clearFilters}
          </button>
        </div>
      ) : (
        <div className="case-studio-grid">
          {visible.map(item => (
            <CaseCard
              key={item.id}
              item={item}
              locale={locale}
              expanded={expandedId === item.id}
              onToggle={() => setExpandedId(curr => curr === item.id ? null : item.id)}
            />
          ))}
        </div>
      )}

      {!compact && (
        <details className="product-disclosure case-archive-disclosure">
          <summary>{copy.archiveTitle}</summary>
          <p className="result-chart-note">{copy.archiveIntro}</p>
          <div className="product-actions">
            <Link className="product-secondary" href="/cases/polis">Pol.is · Biodiversity (2019)</Link>
            <Link className="product-secondary" href="/cases/comments">Civil Comments · Wages & Jobs (2015–2017)</Link>
          </div>
        </details>
      )}
    </section>
  );
}
