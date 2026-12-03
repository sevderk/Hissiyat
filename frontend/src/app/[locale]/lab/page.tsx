import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {hasLocale, NextIntlClientProvider} from 'next-intl';
import {getMessages, setRequestLocale} from 'next-intl/server';
import {Link} from '@/i18n/navigation';
import {routing} from '@/i18n/routing';
import {TextLabForm} from '@/components/text-lab';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';

const labCopy = {
  tr: {
    eyebrow: 'METİN & MAKALE ÖRÜNTÜ LABORATUVARI',
    title: 'Metin & Makale Laboratuvarı',
    intro: 'Kendi makalenizi, raporunuzu, anket CSV’nizi veya PDF belgenizi tamamen yerel bellekte inceleyin. 4 boyutlu Hissiyat akışı, temalar ve isteğe bağlı AI sentezi tek ekranda.',
    u360Action: '★ 360° Canlı Konu Analizi',
    civilArchive: 'Hazır Civil Comments arşivi',
    readOnly: 'Yerel metin laboratuvarı yalnızca yerel çalışma alanında çalışır.',
    methods: 'Mimari ve gizlilik sınırlarını incele',
  },
  en: {
    eyebrow: 'TEXT & ARTICLE PATTERN LAB',
    title: 'Text & Article Pattern Lab',
    intro: 'Inspect your own article, report, survey CSV, or PDF document entirely in volatile local RAM. 4-dimension Hissiyat flow, theme clusters, and optional AI synthesis in one view.',
    u360Action: '★ Live 360° Topic Study',
    civilArchive: 'Prepared Civil Comments archive',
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
  const {TopicResearch, Product, ResultPresentation} = await getMessages();

  return (
    <main id="main-content" tabIndex={-1} className="product-shell entry-page">
      <header className="studio-subhero">
        <p className="studio-eyebrow">{copy.eyebrow}</p>
        <h1>{copy.title}</h1>
        <p>{copy.intro}</p>
        {local && (
          <div className="product-actions">
            <Link className="product-secondary" href="/research?preset=unified-360">{copy.u360Action}</Link>
            <Link className="product-secondary" href="/research?preset=text&collection=civil">{copy.civilArchive}</Link>
          </div>
        )}
      </header>
      {local ? (
        <NextIntlClientProvider messages={{TopicResearch, Product, ResultPresentation}}>
          <TextLabForm />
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
