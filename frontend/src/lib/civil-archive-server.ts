import {createHash} from 'node:crypto';
import {lstat, open} from 'node:fs/promises';
import {isAbsolute} from 'node:path';
import type {CivilProvenance, TextMetadata, TextResult, TextScope} from './text-study';

// The owner's existing B4B aggregate acceptance record, outside the checkout.
// A substituted file must never be presented as an already verified result.
const archiveDigest = '5e4714ce1d81032756b3e214d3f8ac6933e31fc236ff4e1a9a16253d4b90c347';
const archiveSize = 5061;
type Archive = {
  source: CivilProvenance;
  terms: {metadata: TextMetadata; findings: Extract<TextResult['findings'], {items: unknown}>};
  topics: {metadata: TextMetadata; findings: Extract<TextResult['findings'], {status: 'exploratory'}>};
};

export async function loadCivilArchive(): Promise<Archive | null> {
  const path = process.env.HISSIYAT_CIVIL_AGGREGATE_FILE;
  if (process.env.NODE_ENV !== 'development' || !path || !isAbsolute(path)) return null;
  try {
    if (!(await lstat(path)).isFile()) return null;
    const file = await open(path);
    try {
      const metadata = await file.stat();
      if (!metadata.isFile() || metadata.size !== archiveSize) return null;
      const bytes = Buffer.alloc(archiveSize + 1);
      const {bytesRead} = await file.read(bytes);
      if (bytesRead !== archiveSize) return null;
      const payload = bytes.subarray(0, bytesRead);
      if (createHash('sha256').update(payload).digest('hex') !== archiveDigest) return null;
      // Use only the checked terms, topics and source aggregates from these exact bytes.
      const {source, terms, topics} = JSON.parse(payload.toString('utf8')) as Archive;
      return {source, terms, topics};
    } finally {
      await file.close();
    }
  } catch {
    return null;
  }
}

export function civilArchiveResult(archive: Archive, question: TextScope['question']): TextResult {
  const {source} = archive;
  const scope: TextScope = {
    source: 'text', policy: 'civil_pilot', reference: source.upstream, review: '', attested: true,
    language: 'en', question, content: 'comment', sha256: source.sample_sha256, start: null, end: null,
  };
  return {
    version: 'local_text_study_v1', fictional: false, status: 'completed',
    scope, civil: source, ...archive[question], evidence: {coverage: 'TEXT-01', analysis: 'TEXT-02'},
  };
}
