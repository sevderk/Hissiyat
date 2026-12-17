import {headers} from 'next/headers';
import {notFound} from 'next/navigation';
import {hasLocale} from 'next-intl';
import {setRequestLocale} from 'next-intl/server';
import {routing} from '@/i18n/routing';
import {MonthlyPulseStudio} from '@/components/monthly-pulse';
import {pulseCopy} from '@/lib/monthly-pulse';
import {isLocalCatalogRequest} from '@/lib/research-catalog-server';

export default async function MonthlyPulsePage({params}: {params: Promise<{locale: string}>}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);

  const local = isLocalCatalogRequest(await headers());
  const copy = pulseCopy[locale];

  return (
    <main id="main-content" tabIndex={-1} className="product-shell entry-page pulse-page">
      {local ? (
        <MonthlyPulseStudio />
      ) : (
        <header className="entry-title">
          <h1>{copy.title}</h1>
          <p>{copy.readOnly}</p>
        </header>
      )}
    </main>
  );
}
