import assert from 'node:assert/strict';
import {mkdtemp, rmdir, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import test from 'node:test';
import {loadCivilArchive} from '../src/lib/civil-archive-server.ts';

test('saved Civil study rejects production, relative paths and substituted aggregate bytes', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'hissiyat-civil-archive-'));
  const previousMode = process.env.NODE_ENV;
  const previousPath = process.env.HISSIYAT_CIVIL_AGGREGATE_FILE;
  try {
    const fake = join(directory, 'aggregate.json');
    await writeFile(fake, JSON.stringify({source: {selected: 999}, terms: {}, topics: {}}).padEnd(5061));
    process.env.HISSIYAT_CIVIL_AGGREGATE_FILE = fake;
    process.env.NODE_ENV = 'production';
    assert.equal(await loadCivilArchive(), null);
    process.env.NODE_ENV = 'development';
    assert.equal(await loadCivilArchive(), null, 'correct size does not establish provenance');
    process.env.HISSIYAT_CIVIL_AGGREGATE_FILE = 'aggregate.json';
    assert.equal(await loadCivilArchive(), null);
  } finally {
    if (previousMode === undefined) delete process.env.NODE_ENV;
    else process.env.NODE_ENV = previousMode;
    if (previousPath === undefined) delete process.env.HISSIYAT_CIVIL_AGGREGATE_FILE;
    else process.env.HISSIYAT_CIVIL_AGGREGATE_FILE = previousPath;
    await rm(join(directory, 'aggregate.json'), {force: true});
    await rmdir(directory);
  }
});
