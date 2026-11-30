import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {getMessages, setRequestLocale} from 'next-intl/server';
import {Link} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {SourceCards} from '@/components/research-catalog';
import {ResearchTopicFinder} from '@/components/research-topic-finder';
import {ResearchWorkspaceForm} from '@/components/research-workspace-form';
import {ResearchJourney} from '@/components/research-journey';
import {questions} from '@/lib/research-catalog';
import {getResearchCatalog, isLocalCatalogRequest} from '@/lib/research-catalog-server';
import {researchCopy} from '@/lib/research-copy';
import {workspaceCopy} from '@/lib/research-workspace';
import {loadCivilArchive} from '@/lib/civil-archive-server';
import {TrendsWorkbench} from '@/components/trends-workbench';
import {modes} from '@/lib/trends-study';
import {crossCopy} from '@/lib/cross-study';
import {liveDiscourseCopy} from '@/lib/live-discourse';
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
    lang?: string | string[];
    wiki?: string | string[];
  }>;
}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const {question, preset, collection, mode, topic, lang, wiki} = await searchParams;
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
    return <main id="main-content" tabIndex={-1} className="product-shell entry-page">
      {!isResearchMethod(preset) && <Link className="entry-link entry-back" href={preset === 'text' ? '/research?question=text' : '/research?question=interest'}>
        ← {preset === 'text' ? copy.questions.text.label : copy.research.importCrumb}
      </Link>}
      {local ? <NextIntlClientProvider messages={{TopicResearch: topicMsg, Product, ResultPresentation}}>
        {isResearchMethod(preset) ? <ResearchJourney preset={preset} discoursePrefill={discoursePrefill} /> :
          <ResearchWorkspaceForm source={preset} copy={workspaceCopy[locale]} preparedCivil={preset === 'text' && collection === 'civil'} />}
      </NextIntlClientProvider> : <header className="entry-title"><h1>{preset === 'unified-360' ? unified360Copy[locale].title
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
  const simulations = manifest.sources.filter(source => source.question === active && source.tier === 'simulation' && source.next);
  const trends = manifest.sources.filter(source => source.id === 'trends' && active === 'interest');
  const savedPilot = active === 'text' && manifest.mode === 'local' && Boolean(await loadCivilArchive());
  const startJourney = !active && manifest.mode === 'local';
  const messages = startJourney ? await getMessages() : null;
  const otherQuestions = !active && <>
    <section id="questions" aria-labelledby="question-list-title">
      <h2 id="question-list-title" className="entry-section-title">{copy.research.select}</h2>
      <ul className="entry-questions">{questions.map(item => <li key={item}>
        <Link href={{pathname: '/research', query: {question: item}, hash: '#compatible-sources'}}>
          <strong>{copy.questions[item].title}</strong><span>{copy.questions[item].body}</span>
        </Link>
      </li>)}</ul>
    </section>
    <ResearchTopicFinder copy={copy.research} topics={copy.questions} local={manifest.mode === 'local'} />
  </>;
  return <main id="main-content" tabIndex={-1} className="product-shell entry-page">
    {startJourney && messages ? <NextIntlClientProvider messages={{TopicResearch: messages.TopicResearch,
      Product: messages.Product, ResultPresentation: messages.ResultPresentation}}>
      <ResearchJourney />
    </NextIntlClientProvider> : <header className="entry-title">
      <h1>{active ? copy.questions[active].title : copy.research.title}</h1>
      <p>{active ? copy.questions[active].body : copy.research.intro}</p>
      {active && <Link className="entry-link" href="/research">{copy.p1.changeQuestion}</Link>}
    </header>}
    {manifest.mode === 'read_only' && <p className="entry-note">{copy.research.readOnly}</p>}
    {manifest.mode === 'local' && (active === 'interest' || active === 'reading') &&
      <p><Link className="entry-action" href="/research?preset=cross">{crossCopy[locale].title}</Link></p>}
    {active && <section id="compatible-sources" aria-labelledby="compatible-sources-title">
      <div className="entry-section-head"><h2 id="compatible-sources-title">{copy.p1.available}</h2></div>
      {active === 'interest' && <TrendsWorkbench key={typeof mode === 'string' ? mode : undefined}
        local={manifest.mode === 'local'} expanded initialMode={modes.find(item => item === mode)} />}
      <SourceCards sources={sources} copy={copy} />
      {savedPilot && <aside className="product-result-card entry-pilot-callout">
        <h3>{copy.p1.archiveTitle}</h3><p>{copy.p1.archiveBody}</p>
        <Link className="entry-link" href="/research/civil-pilot">{copy.p1.archiveAction}</Link>
      </aside>}
      {active === 'text' && manifest.mode === 'local' && <p className="entry-boundary">
        <Link className="entry-link" href="/research?preset=text&collection=civil">{copy.p1.archiveOpenPrepared}</Link> · {copy.p1.archivePreparedHelp}
      </p>}
      {(simulations.length > 0 || trends.length > 0) && <details className="product-disclosure">
        <summary>{copy.p1.optionalSources}</summary>
        {trends.length > 0 && <p>{copy.p1.apiNotice}</p>}
        <SourceCards sources={[...trends, ...simulations]} copy={copy} />
      </details>}
    </section>}
    {startJourney ? <details className="product-disclosure">
      <summary>{locale === 'tr' ? 'Diğer araştırma yolları ve arşivler' : 'Other research paths and archives'}</summary>
      {otherQuestions}
    </details> : otherQuestions}
  </main>;
}
