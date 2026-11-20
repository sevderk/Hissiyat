'use client';

import {useEffect, useRef, useState} from 'react';
import {Link} from '@/i18n/navigation';
import {matchCatalogTopic, type Question} from '@/lib/research-catalog';
import type {ResearchCopy} from '@/lib/research-copy';

export function ResearchTopicFinder({copy, topics, local}: {
  copy: ResearchCopy['research']; topics: ResearchCopy['questions']; local: boolean;
}) {
  const [value, setValue] = useState('');
  const [matches, setMatches] = useState<Question[] | null>(null);
  const feedback = useRef<HTMLDivElement>(null);
  useEffect(() => {feedback.current?.scrollIntoView({block: 'center'});}, [matches]);
  return <section className="entry-topic" aria-labelledby="topic-finder-label">
    <form onSubmit={event => {event.preventDefault(); setMatches(matchCatalogTopic(value));}}>
      <label id="topic-finder-label" htmlFor="catalog-topic">{copy.searchLabel}</label>
      <div className="entry-topic-controls">
        <input id="catalog-topic" type="search" required value={value} maxLength={120} autoComplete="off"
          placeholder={copy.placeholder} aria-describedby="topic-finder-help"
          onChange={event => {setValue(event.target.value); setMatches(null);}} />
        <button type="submit" className="entry-action">{copy.search}</button>
      </div>
      <p id="topic-finder-help">{copy.searchHelp}</p>
    </form>
    {matches !== null && <div ref={feedback} className="entry-topic-answer" role="status" aria-live="polite">
      <h2>{matches.length ? copy.found : copy.unsupportedTitle}</h2>
      {matches.length ? <ul>{matches.map(question => <li key={question}><Link href={{pathname: '/research', query: {question}}}>
        {topics[question].title} <span aria-hidden="true">→</span></Link></li>)}</ul> : <>
        <p>{copy.unsupported}</p>
        <div className="product-source-links">
          <a href="#questions">{copy.all}</a>
          <Link href="/research?question=interest">{topics.interest.label}</Link>
          {local && <Link href="/lab?preset=community">{copy.simulation}</Link>}
        </div>
      </>}
    </div>}
  </section>;
}
