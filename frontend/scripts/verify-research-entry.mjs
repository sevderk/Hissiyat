// Real Chrome acceptance of the B1 research entry and the read-only build.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {existsSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, relative} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';

const baseUrl = process.env.FRONTEND_BASE_URL ?? 'http://127.0.0.1:3086';
const productionUrl = process.env.FRONTEND_PRODUCTION_URL;
for (const url of [baseUrl, productionUrl].filter(Boolean)) {
  const parsed = new URL(url);
  assert.equal(parsed.hostname, '127.0.0.1');
  assert.equal(parsed.protocol, 'http:');
}
const executable = join(process.env.ProgramFiles, 'Google/Chrome/Application/chrome.exe');
assert.ok(existsSync(executable));
const tempRoot = realpathSync(tmpdir());
const profile = mkdtempSync(join(tempRoot, 'hissiyat-b1-'));
const child = spawn(executable, ['--headless=new', '--disable-background-networking', '--disable-component-update',
  '--disable-extensions', '--disable-sync', '--no-first-run', '--no-default-browser-check', '--disable-crash-reporter',
  '--no-proxy-server', '--remote-debugging-port=0', '--remote-debugging-address=127.0.0.1',
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--user-data-dir=' + profile, 'about:blank'],
{windowsHide: true, stdio: 'ignore'});
let websocket;
async function waitFor(probe, label, timeout = 20000) {
  const stop = Date.now() + timeout;
  do { const result = await probe(); if (result) return result; await delay(200); } while (Date.now() < stop);
  throw new Error('Timed out waiting for ' + label);
}
try {
  const port = await waitFor(() => {
    try { return Number(readFileSync(join(profile, 'DevToolsActivePort'), 'utf8').split(/\r?\n/)[0]); }
    catch { return 0; }
  }, 'Chrome');
  const targets = await fetch('http://127.0.0.1:' + port + '/json/list').then(reply => reply.json());
  websocket = new WebSocket(targets.find(target => target.type === 'page').webSocketDebuggerUrl);
  await new Promise((accept, reject) => {websocket.onopen = accept; websocket.onerror = reject;});
  let serial = 0;
  const pending = new Map(), requests = [], responses = [], browserErrors = [];
  websocket.onmessage = ({data}) => {
    const message = JSON.parse(data);
    if (message.method === 'Network.requestWillBeSent') requests.push(message.params.request.url);
    if (message.method === 'Network.responseReceived') responses.push(message.params);
    if (message.method === 'Runtime.exceptionThrown') browserErrors.push(message.params.exceptionDetails.exception?.description?.split('\n')[0] ?? message.params.exceptionDetails.text);
    if (message.method === 'Runtime.consoleAPICalled' && message.params.type === 'error') browserErrors.push(message.params.args.map(arg => arg.value).filter(value => typeof value === 'string').join(' ').slice(0, 300));
    const operation = pending.get(message.id);
    if (operation) {
      pending.delete(message.id);
      if (message.error) operation.reject(new Error(message.error.message));
      else operation.accept(message.result);
    }
  };
  const call = (method, params = {}) => new Promise((accept, reject) => {
    const id = ++serial; pending.set(id, {accept, reject});
    websocket.send(JSON.stringify({id, method, params}));
  });
  const evaluate = async expression => {
    const result = await call('Runtime.evaluate', {expression, returnByValue: true});
    if (result.exceptionDetails) throw new Error('Browser evaluation failed');
    return result.result.value;
  };
  await call('Network.enable'); await call('Page.enable'); await call('Runtime.enable');

  const directory = process.env.HISSIYAT_B1_SCREENSHOTS;
  async function shot(name) {
    if (!directory) return;
    writeFileSync(join(directory, name + '.png'), Buffer.from((await call('Page.captureScreenshot', {format: 'png'})).data, 'base64'));
  }

  async function open(origin, path, width = 1440) {
    await call('Emulation.setDeviceMetricsOverride', {width, height: width < 500 ? 900 : 960, deviceScaleFactor: 1, mobile: false});
    await call('Page.navigate', {url: origin + path});
    const target = new URL(origin + path);
    await waitFor(() => evaluate(`location.href.split('#')[0] === ${JSON.stringify(target.href.split('#')[0])} &&
      document.readyState !== 'loading' && !!document.querySelector('main h1')`), path);
    assert.ok(await evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), 'horizontal overflow on ' + path);
  }

  async function click(selector) {
    await waitFor(() => evaluate(`!!document.querySelector(${JSON.stringify(selector)})`), selector);
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
  }

  async function hydrated(selector) {
    await waitFor(() => evaluate(`(() => {
      const node = document.querySelector(${JSON.stringify(selector)});
      return node && Object.keys(node).some(key => key.startsWith('__reactProps$'));
    })()`), 'hydration for ' + selector);
  }

  async function typeInto(selector, value) {
    await hydrated(selector);
    await evaluate(`(() => {
      const node = document.querySelector(${JSON.stringify(selector)});
      node.focus();
      node.select();
    })()`);
    await call('Input.insertText', {text: value});
    await waitFor(() => evaluate(`(() => {
      const node = document.querySelector(${JSON.stringify(selector)});
      const key = Object.keys(node).find(key => key.startsWith('__reactProps$'));
      return key && node[key].value === ${JSON.stringify(value)};
    })()`), 'controlled field update');
  }

  async function key(name, code) {
    for (const type of ['keyDown', 'keyUp']) await call('Input.dispatchKeyEvent', {
      type, key: name, code: name, windowsVirtualKeyCode: code,
      ...(type === 'keyDown' && name === 'Enter' ? {text: '\r', unmodifiedText: '\r'} : {}),
    });
  }

  async function resultCode(path, status) {
    const last = await waitFor(() => responses.findLast(entry => new URL(entry.response.url).pathname === path &&
      entry.response.status === status), 'HTTP ' + status + ' for ' + path);
    return JSON.parse((await call('Network.getResponseBody', {requestId: last.requestId})).body);
  }

  const get = async (url, options = {}) => await fetch(url, {...options, signal: AbortSignal.timeout(10000)});
  for (const locale of ['tr', 'en']) {
    const copy = JSON.parse(readFileSync(new URL(`../messages/research-${locale}.json`, import.meta.url), 'utf8'));
    for (const width of [1440, 390, 320]) {
      await open(baseUrl, '/' + locale, width);
      assert.equal(await evaluate('document.documentElement.lang'), locale);
      assert.equal(await evaluate("document.querySelector('.entry-hero .product-primary').textContent.trim().replace(/ →$/, '')"), copy.home.start);
      assert.equal(await evaluate("document.querySelectorAll('.entry-paths li').length"), 3);
      assert.equal(await evaluate("!!document.querySelector('#t1-question') && !document.querySelector('main input[type=file]')"), true);
      assert.ok(await evaluate("document.querySelector('.entry-hero .product-primary').getBoundingClientRect().bottom < innerHeight"));
      if (locale === 'tr' && width === 1440 || locale === 'en' && width === 390) await shot(`home-${locale}-${width}`);
    }
    const before = requests.length;
    await open(baseUrl, '/' + locale, 390);
    await click('.entry-hero .product-primary');
    await waitFor(() => evaluate('!!document.querySelector(".entry-questions")'), 'question chooser');
    await typeInto('#catalog-topic', locale === 'tr' ? 'Güncel yapay zekâ deneyimleri' : 'contemporary AI experiences');
    await click('.entry-topic-controls button');
    await waitFor(() => evaluate('!!document.querySelector(".entry-topic-answer")'), 'unsupported topic');
    await waitFor(() => evaluate(`(() => {
      const rect = document.querySelector('.entry-topic-answer').getBoundingClientRect();
      return rect.top >= -1 && rect.bottom <= innerHeight + 1;
    })()`), 'visible unsupported feedback');
    assert.equal(await evaluate("document.querySelector('.entry-topic-answer h2').textContent"), copy.research.unsupportedTitle);
    assert.equal(await evaluate("location.search === '' && !document.querySelector('#workspace-results') && document.documentElement.scrollWidth <= innerWidth + 1"), true);
    assert.ok(!requests.slice(before).some(url => new URL(url).pathname === '/api/topic-research'));
    if (locale === 'tr') await shot('unsupported-topic-tr-390');

    await typeInto('#catalog-topic', locale === 'tr' ? 'asgari ücret' : 'minimum wage');
    await click('.entry-topic-controls button');
    await waitFor(() => evaluate('!!document.querySelector(".entry-topic-answer ul a")'), 'bounded catalog topic match');
    await click('.entry-topic-answer ul a');
    await waitFor(() => evaluate('!!document.querySelector("#compatible-sources [data-source=civil]")'), 'Civil match');
    assert.ok(await evaluate('!document.querySelector("#compatible-sources [data-source=lemmy]")'));
    await click('#compatible-sources [data-source=civil] .entry-action');
    await waitFor(() => evaluate('!!document.querySelector("#historic-comments-question")'), 'open matched historical case');
    await click('.product-case-page nav a[href$="/research"]');
    await waitFor(() => evaluate('!!document.querySelector(".entry-questions")'), 'back to research discovery');
    await click('.entry-questions a[href*="question=interest"]');
    await waitFor(() => evaluate('!!document.querySelector("#compatible-sources [data-source=trends]")'), 'search interest sources');
    assert.ok(await evaluate('!document.querySelector("[data-source=trends] .entry-action")'));
    assert.ok(await evaluate('!!document.querySelector("[data-source=explore] .entry-action")'));
  }
  console.log('PASS TR/EN home (1440/390/320), question selection, unsupported contemporary AI and CSV discovery');

  await open(baseUrl, '/tr/research?question=interest#compatible-sources');
  await hydrated('.product-header a[lang=en]');
  await click('.product-header a[lang=en]');
  await waitFor(() => evaluate("location.pathname === '/en/research' && location.search === '?question=interest' && location.hash === '#compatible-sources'"), 'localized question and anchor');
  await open(baseUrl, '/en/catalog?view=cases', 390);
  await click('.product-header a[lang=tr]');
  await waitFor(() => evaluate("location.pathname === '/tr/catalog' && location.search === '?view=cases'"), 'localized catalog filter');
  assert.equal(await evaluate("document.querySelectorAll('.entry-source').length"), 2);
  await shot('prepared-cases-tr-390');
  await open(baseUrl, '/tr/catalog/trends', 1440);
  assert.equal(await evaluate("document.querySelectorAll('.entry-readiness dl > div').length"), 6);
  assert.ok(await evaluate("document.querySelector('.entry-readiness').textContent.includes('Etkin')"));
  assert.ok(await evaluate("document.querySelector('.entry-readiness').textContent.includes('Etkin kapsam onayı yok')"));
  assert.ok(await evaluate("!!document.querySelector('a[href*=explore]') && !document.querySelector('main button')"));
  await shot('trends-readiness-tr-1440');
  const manifestResponse = await get(baseUrl + '/api/research/catalog');
  const manifest = await manifestResponse.json();
  assert.equal(manifestResponse.headers.get('cache-control'), 'no-store');
  assert.equal(manifest.trends.account, 'verified');
  assert.equal(manifest.trends.credential, 'missing');
  assert.equal(manifest.trends.execution, 'b2_pending');
  assert.equal(manifest.sources.find(source => source.id === 'trends').next, null);
  console.log('PASS locale context, catalog details and Google readiness');

  const redirected = await get(baseUrl + '/en?source=trends', {redirect: 'manual'});
  assert.equal(redirected.status, 307);
  assert.equal(new URL(redirected.headers.get('location'), baseUrl).pathname, '/en/research');
  assert.equal(new URL(redirected.headers.get('location'), baseUrl).search, '?preset=explore');
  const casesRedirect = await get(baseUrl + '/tr/cases', {redirect: 'manual'});
  assert.equal(casesRedirect.status, 307);
  assert.match(casesRedirect.headers.get('location'), /\/tr\/catalog\?view=cases$/);
  const simulationRedirect = await get(baseUrl + '/tr?source=simulation', {redirect: 'manual'});
  assert.equal(simulationRedirect.status, 307);
  assert.match(simulationRedirect.headers.get('location'), /\/tr\/lab\?preset=community#topic-research$/);

  await open(baseUrl, '/tr/cases/polis', 390);
  await hydrated('.vote-disagree');
  await evaluate("document.querySelector('.vote-disagree').focus()");
  await key('Enter', 13);
  assert.ok(await evaluate("document.querySelector('.vote-readout').textContent.includes('54/315')"));
  await click('main .result-details > summary');
  assert.ok(await evaluate("!!document.querySelector('main .result-details[open] a[href*=creativecommons]')"));
  if (process.env.HISSIYAT_B1_VERIFY_MODEL === '1') {
    await click('main .result-ai > summary');
    await hydrated('#ai-research-interpretation button');
    await waitFor(() => evaluate('document.querySelector("#ai-research-interpretation [type=button]").disabled===false'), 'model and evidence ready');
    await click('#ai-research-interpretation button');
    await waitFor(() => evaluate("!!document.querySelector('[data-testid=ai-generated-result]')"), 'B0 V2 answer', 170000);
    const response = await resultCode('/api/research/cases/polis/interpretation', 200);
    assert.equal(response.prompt_version, 'research_interpretation_v2');
    assert.equal(response.verification, 'evidence_bound_clause_allowlist');
    console.log('PASS existing Pol.is V2 with local Qwen');
  }
  await open(baseUrl, '/en/cases/comments', 390);
  assert.ok(await evaluate("document.querySelector('.product-comments-grid').textContent.includes('2 of 100 comments')"));
  assert.ok(await evaluate("!!document.querySelector('#civil-ai-status') && !document.querySelector('#ai-research-interpretation')"));
  const apiHeaders = {Origin: baseUrl, 'Content-Type': 'application/json'};
  const prepared = await get(baseUrl + '/api/research-evidence', {method: 'POST', headers: apiHeaders,
    body: JSON.stringify({source: 'historical', question: 'wages'})});
  assert.equal(prepared.status, 200);
  const {package_id} = await prepared.json();
  const unsupported = await get(baseUrl + '/api/research-interpretation', {method: 'POST', headers: apiHeaders,
    body: JSON.stringify({package_id, language: 'en'})});
  assert.equal(unsupported.status, 422);
  assert.deepEqual(await unsupported.json(), {code: 'interpretation_not_supported'});
  console.log('PASS real historical evidence, provenance, keyboard denominator and B0 legacy rejection');

  await open(baseUrl, '/tr/research?preset=explore', 390);
  assert.equal(await evaluate("document.querySelectorAll('#topic-research select').length"), 0);
  await typeInto('#topic-research input[type=url]', 'https://trends.google.com/trends/explore?date=2025-01-05%202025-02-16&geo=TR&q=kurgusal%20ara%C5%9Ft%C4%B1rma');
  await click('.study-inline button');
  await waitFor(() => evaluate('!!document.querySelector(".study-preview")'), 'verified Explore link');
  const doc = await call('DOM.getDocument');
  const input = await call('DOM.querySelector', {nodeId: doc.root.nodeId, selector: '#topic-research input[type=file]'});
  const fixture = realpathSync(new URL('./fixtures/fictional-trends-turkish.csv', import.meta.url));
  await call('DOM.setFileInputFiles', {nodeId: input.nodeId, files: [fixture]});
  await waitFor(() => evaluate('document.querySelector("#topic-research input[type=file]").files.length === 1'), 'fixture loaded');
  await click('#topic-research input[type=checkbox]');
  await waitFor(() => evaluate(`(() => {
    const consent = document.querySelector('#topic-research input[type=checkbox]');
    const props = Object.keys(consent).find(key => key.startsWith('__reactProps$'));
    return consent[props]?.checked && consent.form.checkValidity();
  })()`), 'CSV controls permitted');
  await click('#topic-research form button[type=submit]');
  await waitFor(() => evaluate('!!document.querySelector("#trends-import-result") && !!document.querySelector(".trend-plot svg")'), 'CSV result');
  assert.ok(await evaluate('document.querySelector("#trends-import-result").closest("header").textContent.includes("kurgusal araştırma")'));
  assert.ok(await evaluate('document.documentElement.scrollWidth <= innerWidth + 1'));
  await open(baseUrl, '/en/lab?preset=community', 390);
  assert.ok(await evaluate('document.querySelector("main").textContent.includes("fictional") && !document.querySelector("#topic-research select option[value=google_trends]")'));
  await hydrated('#topic-research form');
  await evaluate('document.querySelector("#topic-research form").requestSubmit()');
  await waitFor(() => evaluate('!!document.querySelector(".activity-chart")'), 'local fixture lab result');
  assert.ok(await evaluate('document.querySelector("#workspace-results").textContent.includes("Synthetic demonstration")'));
  console.log('PASS CSV parser and graph with fictional export, plus isolated fictional lab');

  if (productionUrl) {
    await open(productionUrl, '/en/catalog/trends', 390);
    assert.ok(await evaluate("!document.querySelector('main button, a[href*=explore]') && document.querySelector('.entry-readiness').textContent.includes('Read-only view')"));
    await open(productionUrl, '/tr/research?preset=explore', 320);
    assert.ok(await evaluate("!document.querySelector('main form, main input, main button')"));
    await open(productionUrl, '/en/cases/polis', 390);
    assert.ok(await evaluate("!!document.querySelector('.vote-chart') && !document.querySelector('#ai-research-interpretation')"));
    for (const path of ['/api/topic-research', '/api/research-evidence', '/api/research-interpretation']) {
      const response = await get(productionUrl + path, {method: 'POST', headers: {Origin: productionUrl, 'Content-Type': 'application/json'}, body: '{}'});
      assert.equal(response.status, 404, path);
    }
    console.log('PASS production is read-only and private research routes return 404');
  }

  await open(baseUrl, '/en/research', 320);
  await key('Tab', 9);
  assert.equal(await evaluate('document.activeElement.getAttribute("href")'), '#main-content');
  await key('Enter', 13);
  assert.equal(await evaluate('document.activeElement.id'), 'main-content');
  assert.ok(!browserErrors.some(error => /MISSING_MESSAGE|Hydration|ReferenceError|TypeError|Uncaught/.test(error)), browserErrors.join('\n'));
  assert.ok(requests.every(url => !/^https?:/.test(url) || new URL(url).hostname === '127.0.0.1'));
  console.log('PASS keyboard skip link, localization, no Chrome runtime errors and loopback-only requests');
  await call('Browser.close').catch(() => {});
} finally {
  websocket?.close();
  if (child.exitCode === null) child.kill();
  await delay(2400);
  const checked = realpathSync(profile);
  assert.match(relative(tempRoot, checked), /^hissiyat-b1-[A-Za-z0-9]+$/);
  rmSync(checked, {recursive: true, force: true, maxRetries: 12, retryDelay: 150});
}
