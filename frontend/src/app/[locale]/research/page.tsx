import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {getMessages, setRequestLocale} from 'next-intl/server';
import {Link} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {SourceCards} from '@/components/research-catalog';
import {ResearchWorkspaceForm} from '@/components/research-workspace-form';
import {ResearchJourney} from '@/components/research-journey';
import {TextLabForm} from '@/components/text-lab';
import {questions} from '@/lib/research-catalog';
import {getResearchCatalog, isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {researchCopy} from '@/lib/research-copy';
import {workspaceCopy} from '@/lib/research-workspace';
import {loadCivilArchive} from '@/lib/civil-archive-server';
import {crossCopy} from '@/lib/cross-study';
import {liveCompareCopy, normalizeWindowParam, parseCompareTopicsParam, parseCompareWikisParam} from '@/lib/live-compare';
import {liveDiscourseCopy} from '@/lib/live-discourse';
import {textLabCopy} from '@/lib/text-lab';
import {unified360Copy} from '@/lib/unified-360';
import {isResearchMethod} from '@/lib/research-journey-scope';

export default async function ResearchPage({params, searchParams}: {
  params: Promise<{locale: string}>;
  searchParams: Promise<{
    question?: string | string[];
    preset?: string | string[];
    collection?: string | string[];
    mode?: string | string[];
    topic?: string | string[];
    topics?: string | string[];
    wikis?: string | string[];
    topicA?: string | string[];
    topicB?: string | string[];
    wikiA?: string | string[];
    wikiB?: string | string[];
    lang?: string | string[];
    wiki?: string | string[];
    geo?: string | string[];
    window?: string | string[];
    days?: string | string[];
  }>;
}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const {question, preset, collection, topic, topics, wikis, topicA, topicB, wikiA, wikiB, lang, wiki, geo, window: win, days} = await searchParams;
  const copy = researchCopy[locale];
  const requestHeaders = await headers();
  if (isResearchMethod(preset) || preset === 'trends' || preset === 'text') {
    const local = isLocalCatalogRequest(requestHeaders);
    const {TopicResearch: topicMsg, Product, ResultPresentation} = await getMessages();
    const discoursePrefill = preset === 'discourse' ? {
      topic: typeof topic === 'string' ? topic.slice(0, 120) : undefined,
      lang: (lang === 'tr' ? 'tr' : lang === 'en' ? 'en' : undefined) as 'tr' | 'en' | undefined,
      wiki: typeof wiki === 'string' ? wiki.slice(0, 200) : undefined,
    } : undefined;
    const unified360Prefill = preset === 'unified-360' && typeof topic === 'string' && topic.trim() ? {
      topic: topic.slice(0, 120),
      wiki_article: typeof wiki === 'string' ? wiki.slice(0, 200) : undefined,
      language: (lang === 'tr' ? 'tr' : lang === 'en' ? 'en' : undefined) as 'tr' | 'en' | undefined,
      geo: typeof geo === 'string' && /^(?:worldwide|[A-Z]{2}(?:-[A-Z0-9]{1,3})?)$/.test(geo) ? geo : undefined,
      window: normalizeWindowParam(win ?? days),
    } : undefined;
    const parsedTopics = parseCompareTopicsParam(topics);
    const parsedWikis = parseCompareWikisParam(wikis);
    const comparePrefill = preset === 'compare' && (parsedTopics || typeof topicA === 'string' || typeof topicB === 'string') ? {
      topics: parsedTopics,
      wiki_articles: parsedWikis,
      topic_a: parsedTopics?.[0] ?? (typeof topicA === 'string' ? topicA.slice(0, 120) : undefined),
      topic_b: parsedTopics?.[1] ?? (typeof topicB === 'string' ? topicB.slice(0, 120) : undefined),
      wiki_article_a: parsedWikis?.[0] ?? (typeof wikiA === 'string' ? wikiA.slice(0, 200) : undefined),
      wiki_article_b: parsedWikis?.[1] ?? (typeof wikiB === 'string' ? wikiB.slice(0, 200) : undefined),
      language: (lang === 'tr' ? 'tr' : lang === 'en' ? 'en' : undefined) as 'tr' | 'en' | undefined,
      geo: typeof geo === 'string' && /^(?:worldwide|[A-Z]{2}(?:-[A-Z0-9]{1,3})?)$/.test(geo) ? geo : undefined,
      window: normalizeWindowParam(days ?? win),
    } : undefined;
    const isModernTextLab = preset === 'text' && collection !== 'civil';
    return <main id="main-content" tabIndex={-1} className="product-shell entry-page">
      {!isResearchMethod(preset) && <Link className="entry-link entry-back" href={isModernTextLab ? '/research' : preset === 'text' ? '/research?question=text' : '/research?question=interest'}>
        ← {isModernTextLab ? (locale === 'tr' ? 'Canlı Araştırma Stüdyosu' : 'Live Research Studio') : preset === 'text' ? copy.questions.text.label : copy.research.importCrumb}
      </Link>}
      {local ? <NextIntlClientProvider messages={{TopicResearch: topicMsg, Product, ResultPresentation}}>
        {isResearchMethod(preset) ? (
          <ResearchJourney
            preset={preset}
            discoursePrefill={discoursePrefill}
            unified360Prefill={unified360Prefill}
            comparePrefill={comparePrefill}
          />
        ) : isModernTextLab ? (
          <TextLabForm />
        ) : (
          <ResearchWorkspaceForm source={preset} copy={workspaceCopy[locale]} preparedCivil={preset === 'text' && collection === 'civil'} />
        )}
      </NextIntlClientProvider> : <header className="entry-title"><h1>{preset === 'unified-360' ? unified360Copy[locale].title
        : preset === 'compare' ? liveCompareCopy[locale].title
        : preset === 'geo-map' ? (locale === 'tr' ? 'Küresel İlgi Haritası' : 'Global Attention Map')
        : preset === 'text' ? textLabCopy[locale].title
        : preset === 'cross' ? crossCopy[locale].title
        : preset === 'discourse' ? liveDiscourseCopy[locale].title
        : preset === 'trends-live' || preset === 'wiki-trends' ? copy.sources.trends.title
        : copy.sources[preset === 'wiki-compare' ? 'pageviews' : preset].title}</h1><p>{copy.research.readOnly}</p></header>}
    </main>;
  }

  const active = questions.find(item => item === question);
  const manifest = await getResearchCatalog(requestHeaders);
  const sources = manifest.sources.filter(source => source.question === active && (source.tier === 'available' || source.tier === 'file' || source.tier === 'live'))
    .sort((first, second) => Number(second.tier === 'file') - Number(first.tier === 'file'));
  const savedPilot = active === 'text' && manifest.mode === 'local' && Boolean(await loadCivilArchive());
  const startJourney = !active && manifest.mode === 'local';
  const messages = startJourney ? await getMessages() : null;
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page">
    {startJourney && messages ? <NextIntlClientProvider messages={{TopicResearch: messages.TopicResearch,
      Product: messages.Product, ResultPresentation: messages.ResultPresentation}}>
      <ResearchJourney preset="unified-360" />
    </NextIntlClientProvider> : <header className="entry-title">
      <h1>{active ? copy.questions[active].title : copy.research.title}</h1>
      <p>{active ? copy.questions[active].body : copy.research.intro}</p>
      {active && <Link className="entry-link" href="/research">{copy.p1.changeQuestion}</Link>}
    </header>}
    {manifest.mode === 'read_only' && <p className="entry-note">{copy.research.readOnly}</p>}
    {active && <section id="compatible-sources" aria-labelledby="compatible-sources-title">
      <div className="entry-section-head"><h2 id="compatible-sources-title">{copy.p1.available}</h2></div>
      <SourceCards sources={sources} copy={copy} />
      {savedPilot && <aside className="product-result-card entry-pilot-callout">
        <h3>{copy.p1.archiveTitle}</h3><p>{copy.p1.archiveBody}</p>
        <Link className="entry-link" href="/research/civil-pilot">{copy.p1.archiveAction}</Link>
      </aside>}
      {active === 'text' && manifest.mode === 'local' && <p className="entry-boundary">
        <Link className="entry-link" href="/research?preset=text&collection=civil">{copy.p1.archiveOpenPrepared}</Link> · {copy.p1.archivePreparedHelp}
      </p>}
    </section>}
  </main>;
}
