import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import test from 'node:test';

const hook = registerHooks({resolve(specifier, context, nextResolve) {
  if (specifier === 'next/server') return nextResolve('next/server.js', context);
  if (specifier.startsWith('@/lib/')) return nextResolve(new URL('../src/' + specifier.slice(2) + '.ts', import.meta.url).href, context);
  if (context.parentURL?.includes('/src/lib/') && specifier.startsWith('./') && !/\.[a-z]+$/i.test(specifier)) {
    return nextResolve(specifier + '.ts', context);
  }
  return nextResolve(specifier, context);
}});
const {GET} = await import('../src/app/api/research/launcher/route.ts');
hook.deregister();

function configure(t, options = {}) {
  for (const [name, value] of Object.entries({
    NODE_ENV: 'development', HISSIYAT_LOCAL_RESEARCH: '1', HISSIYAT_WORKSPACE_DEV: '1',
    HISSIYAT_WORKSPACE_BUILD_VERSION: 'v6', HISSIYAT_WORKSPACE_WEB_PORT: '3086',
    HISSIYAT_LOCAL_RESEARCH_PORT: '8066', HISSIYAT_CIVIL_AGGREGATE_FILE: '', ...options,
  })) {
    const previous = process.env[name];
    process.env[name] = value;
    t.after(() => { if (previous === undefined) delete process.env[name]; else process.env[name] = previous; });
  }
}

const readLauncher = (host = '127.0.0.1:3086', headers = {}, query = '') =>
  GET(new Request(`http://${host}/api/research/launcher${query}`, {headers: {host, ...headers}}));

test('launcher discovery identifies the local proxy with FastAPI offline', async t => {
  configure(t);
  t.mock.method(globalThis, 'fetch', () => assert.fail('launcher discovery must not contact the backend'));
  const response = readLauncher();
  assert.equal(response.status, 200);
  assert.equal(response.headers.get('cache-control'), 'no-store');
  assert.deepEqual(await response.json(), {
    build_version: 'v6', api_port: 8066, web_port: 3086, civil_archive_configured: false,
  });
});

test('launcher discovery rejects stale ports, non-loopback hosts and external pages', t => {
  configure(t);
  assert.equal(readLauncher('127.0.0.1:3085').status, 503);
  assert.equal(readLauncher('hissiyat.example').status, 404);
  assert.equal(readLauncher('127.0.0.1:3086', {'sec-fetch-site': 'cross-site'}).status, 404);
  assert.equal(readLauncher('127.0.0.1:3086', {}, '?api_port=1234').status, 404);
});

test('launcher discovery is unavailable in production', t => {
  configure(t, {NODE_ENV: 'production'});
  assert.equal(readLauncher().status, 404);
});
