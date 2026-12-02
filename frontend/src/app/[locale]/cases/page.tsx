import {hasLocale} from 'next-intl';
import {setRequestLocale} from 'next-intl/server';
import {notFound} from 'next/navigation';
import {routing} from '@/i18n/routing';
import {CaseStudyGallery} from '@/components/case-gallery';

export default async function CasesPage({params}: {params: Promise<{locale: string}>}) {
  const {locale} = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  return (
    <main id="main-content" tabIndex={-1} className="product-shell entry-page">
      <CaseStudyGallery />
    </main>
  );
}
