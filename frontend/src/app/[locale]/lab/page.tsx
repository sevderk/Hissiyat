import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {getMessages, setRequestLocale} from 'next-intl/server';
import {Link} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {LocalAnalysis} from '@/components/local-analysis';
import {isLocalAnalysisEnabled} from '@/lib/local-analysis-contract';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';

const labCopy = {
  tr: {
    eyebrow: 'YEREL METİN LABORATUVARI',
    title: 'Metin Örüntü Labı',
    intro: 'Kendi metin derlemenizdeki tekrarlanan ifadeleri ve konu kümelerini tamamen yerel olarak inceleyin. Hiçbir metin dış sunucuya gönderilmez.',
    csvAction: 'Kendi CSV Dosyanızla Başlayın',
    u360Action: '★ 360° Canlı Konu Analizi',
    readOnly: 'Yerel metin laboratuvarı yalnızca yerel çalışma alanında çalışır.',
    methods: 'Mimari ve gizlilik sınırlarını incele',
  },
  en: {
    eyebrow: 'LOCAL TEXT PATTERN LAB',
    title: 'Text Pattern Lab',
    intro: 'Inspect recurring expressions and topic clusters inside your own permitted text collection entirely locally. No text leaves your machine.',
    csvAction: 'Start With Your Own CSV File',
    u360Action: '★ Live 360° Topic Study',
    readOnly: 'The local text lab is available only inside the local workspace.',
    methods: 'Review architecture and privacy boundaries',
  },
} as const;

export default async function LabPage({params}: {params: Promise<{locale: string}>}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const copy = labCopy[locale];
  const local = isLocalCatalogRequest(await headers());
  const {TopicResearch, Product, LocalAnalysis: analysis} = await getMessages();
  const showAnalysis = isLocalAnalysisEnabled(process.env.NODE_ENV, process.env.HISSIYAT_LOCAL_TEXT_ANALYSIS);

  return (
    <main id="main-content" tabIndex={-1} className="product-shell entry-page">
      <header className="studio-subhero">
        <p className="studio-eyebrow">{copy.eyebrow}</p>
        <h1>{copy.title}</h1>
        <p>{copy.intro}</p>
        {local && (
          <div className="product-actions">
            <Link className="entry-action" href="/research?preset=text">{copy.csvAction}</Link>
            <Link className="product-secondary" href="/research?preset=unified-360">{copy.u360Action}</Link>
          </div>
        )}
      </header>
      {local ? (
        <NextIntlClientProvider messages={{TopicResearch, Product, LocalAnalysis: analysis}}>
          {showAnalysis && (
            <section className="product-result-card" id="local-text-analysis">
              <LocalAnalysis />
            </section>
          )}
        </NextIntlClientProvider>
      ) : (
        <p className="entry-note">{copy.readOnly}</p>
      )}
      <p style={{marginTop: '1.25rem'}}>
        <Link href="/methods" className="entry-link">{copy.methods} →</Link>
      </p>
    </main>
  );
}
