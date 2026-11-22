// Real Chrome acceptance of the local research workspace.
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
const profile = mkdtempSync(join(tempRoot, 'hissiyat-b2-'));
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
  const evaluate = async (expression, awaitPromise = false) => {
    const result = await call('Runtime.evaluate', {expression, returnByValue: true, awaitPromise});
    if (result.exceptionDetails) throw new Error('Browser evaluation failed');
    return result.result.value;
  };
  await call('Network.enable'); await call('Page.enable'); await call('Runtime.enable');


  const shots = process.env.HISSIYAT_B2_SCREENSHOTS;
  async function shot(name) {
    if (!shots) return;
    writeFileSync(join(shots, name + '.png'), Buffer.from((await call('Page.captureScreenshot', {format: 'png'})).data, 'base64'));
  }
  async function checkWidth(label) {
    const overflow = await evaluate(`document.documentElement.scrollWidth - document.documentElement.clientWidth`);
    assert.ok(overflow <= 1, label + ' horizontal overflow: ' + overflow + 'px');
  }
  async function open(path, width = 1440, origin = baseUrl) {
    await call('Emulation.setDeviceMetricsOverride', {width, height: 940, deviceScaleFactor: 1, mobile: false});
    await call('Page.navigate', {url: origin + path});
    const target = new URL(origin + path);
    await waitFor(() => evaluate(`location.href.split('#')[0] === ${JSON.stringify(target.href.split('#')[0])}
      && document.readyState === 'complete' && !!document.querySelector('main h1')`), path);
    await checkWidth(path);
  }
  const hydrated = selector => waitFor(() => evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(selector)});
    return node && Object.keys(node).some(key => key.startsWith('__reactProps$'));
  })()`), selector);
  async function click(selector) {
    await hydrated(selector);
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
  }
  async function key(name, code) {
    for (const type of ['keyDown', 'keyUp']) await call('Input.dispatchKeyEvent', {
      type, key: name, code: name, windowsVirtualKeyCode: code,
      ...(type === 'keyDown' && name === 'Enter' ? {text: '\r', unmodifiedText: '\r'} : {}),
    });
  }
  async function type(selector, value, date = false) {
    await hydrated(selector);
    if (date) {
      await evaluate(`(() => {
        const el = document.querySelector(${JSON.stringify(selector)});
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, ${JSON.stringify(value)});
        el.dispatchEvent(new Event('input', {bubbles:true}));
        el.dispatchEvent(new Event('change', {bubbles:true}));
      })()`);
    } else {
      await evaluate(`document.querySelector(${JSON.stringify(selector)}).focus();document.querySelector(${JSON.stringify(selector)}).select()`);
      await call('Input.insertText', {text: value});
    }
    await waitFor(() => evaluate(`(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      const key = Object.keys(el).find(key => key.startsWith('__reactProps$'));
      return el[key].value === ${JSON.stringify(value)};
    })()`), 'captured controlled input');
  }
  async function selectFixture(name, selector = '#study-file') {
    await hydrated(selector);
    const doc = await call('DOM.getDocument');
    const el = await call('DOM.querySelector', {nodeId: doc.root.nodeId, selector});
    await call('DOM.setFileInputFiles', {nodeId: el.nodeId, files: [realpathSync(new URL('./fixtures/' + name, import.meta.url))]});
    await waitFor(() => evaluate(`document.querySelector(${JSON.stringify(selector)}).files.length === 1`), 'fictional file selected');
  }
  const tableTr = 'fictional-trends-turkish.csv';
  const tableCompare = 'fictional-trends-comparison.csv';
  const csvTr = 'https://trends.google.com/trends/explore?date=2025-01-05%202025-02-16&geo=TR&q=kurgusal%20ara%C5%9Ft%C4%B1rma';
  const csvCompare = 'https://trends.google.com/trends/explore?date=2025-01-05%202025-02-16&geo=US%2CCA&q=career+planning%2Ccareer+planning';
  const resultPath = () => waitFor(() => evaluate('location.pathname.match(/\\/results\\/[a-f0-9]{32}$/) && location.pathname'), 'result navigation');
  const chart = () => waitFor(() => evaluate('!!document.querySelector("#trends-import-result") && !!document.querySelector(".trend-plot svg")'), 'CSV chart');
  const alert = () => waitFor(() => evaluate('document.querySelector(".study-error")?.textContent'), 'recoverable scope/file error');
  async function confirmAndRun() {
    await click('.study-consent input');
    await click('.study-form button[type=submit]');
    return await resultPath();
  }
  async function prepare(url, file) {
    if (await evaluate('!!document.querySelector("#research-question")')) {
      await type('#research-question', file === tableCompare ? 'career planning' : 'kurgusal araştırma');
    }
    await type('#study-link', url);
    await selectFixture(file);
    await waitFor(() => evaluate('!!document.querySelector("[data-testid=explore-file-scope]")'), 'Explore file metadata');
    await click('.study-inline button');
  }

  async function rejectedProvider(scenario) {
    await open('/en/research?preset=trends', 390);
    await type('#study-term', 'career');
    await type('.study-months input:first-of-type', '2026-09', true);
    await type('.study-months label:nth-child(2) input', '2026-10', true);
    await click('.study-form button[type=submit]');
    if (scenario === 'unverified_units') {
      await waitFor(() => evaluate('!!document.querySelector(".study-form .entry-note")'), 'unverified units gate');
      assert.ok(await evaluate('!document.querySelector(".study-consent") && !!document.querySelector("a[href*=explore]")'));
      assert.ok(!requests.some(url => url.includes('/api/research/runs')));
    } else {
      await waitFor(() => evaluate('!!document.querySelector(".study-consent")'), 'authorized fictional scope');
      await confirmAndRun();
      assert.match(await alert(), /response failed the verified measurement or scope checks/);
      assert.ok(await evaluate('!document.querySelector("#official-trends-result, .trend-plot")'));
    }
    console.log('PASS Chrome C negative provider scenario: ' + scenario);
  }

  async function mainJourneys() {

    await open('/tr', 390);
    await click('.entry-hero .product-primary');
    await waitFor(() => evaluate('!!document.querySelector("#research-question")'), 'question-first research entry');
    await click('[data-method=explore]');
    await hydrated('#study-link');
    await selectFixture(tableTr);
    await waitFor(() => evaluate('!!document.querySelector("[data-testid=explore-file-scope]")'), 'file metadata');
    await type('#study-link', csvTr.replace('2025-02-16', '2025-01-10'));
    await key('Tab', 9);
    assert.ok(await evaluate('document.activeElement === document.querySelector(".study-inline button") && document.activeElement.matches(":focus-visible")'));
    await key('Enter', 13);
    assert.ok(await alert());
    await prepare(csvTr, tableTr);
    await click('.study-form button[type=submit]');
    const permission = await alert();
    assert.ok(permission.includes('yetkinizi'));
    await prepare(csvTr, tableCompare);
    const metadata = await alert();
    assert.notEqual(metadata, permission);
    await evaluate(`(() => {
      const files = new DataTransfer();
      files.items.add(new File(['fictional header\\nnot a Trends export'], 'broken.csv', {type:'text/csv'}));
      const input = document.querySelector('#study-file');
      input.files = files.files;
      input.dispatchEvent(new Event('change', {bubbles:true}));
    })()`);
    assert.notEqual(await alert(), metadata);
    await selectFixture(tableTr);
    await type('#study-link', csvTr);
    await type('#research-question', 'kurgusal araştırma');
    await waitFor(() => evaluate('!!document.querySelector("[data-testid=explore-file-scope]")'), 'correct file metadata');
    await click('#topic-research .product-actions button[type=button]');
    const draftId = await waitFor(() => evaluate('document.querySelector("#topic-research").dataset.draftId'), 'saved draft identity');
    const draftPath = '/tr/research/' + draftId;
    await waitFor(() => evaluate('document.querySelector(".study-form [role=status]")?.textContent.includes("önizlemesi")'), 'saved draft preview');
    await type('#study-link', csvTr.replace('geo=TR', 'geo=US'));
    await click('.study-inline button');
    assert.match(await alert(), /coğrafya|ülke|uyuşmuyor|eşleşmiyor/i);
    await open(draftPath, 320);
    await waitFor(() => evaluate('document.querySelector("#study-link")?.value'), 'restore draft scope');
    assert.equal(await evaluate('document.querySelector("#study-file").files.length'), 0);
    await selectFixture(tableTr);
    const first = await confirmAndRun();
    await chart();
    assert.ok(await evaluate('document.querySelector("#trends-import-result").closest("header").textContent.includes("kurgusal araştırma")'));
    await evaluate('document.querySelector("main input[type=range]").focus()');
    await key('ArrowRight', 39);
    await waitFor(() => evaluate('document.querySelector("main input[type=range]").valueAsNumber === 1'), 'keyboard selects the next period');
    assert.equal(await evaluate("location.search"), '');
    await checkWidth('rendered CSV result at 320px');
    await shot('csv-result-tr-320');
    await click('.product-header a[lang=en]');
    const firstEn = '/en' + first.slice(3);
    await waitFor(() => evaluate(`location.pathname === ${JSON.stringify(firstEn)} && document.documentElement.lang === "en"`), 'locale retains result id');
    await chart();
    await call('Page.reload');
    await chart();
    const newTab = await call('Target.createTarget', {url: baseUrl + firstEn});
    try {
      const tab = await waitFor(async () => {
        const openTabs = await fetch('http://127.0.0.1:' + port + '/json/list').then(reply => reply.json());
        return openTabs.find(item => item.id === newTab.targetId && item.url === baseUrl + firstEn);
      }, 'same session new Chrome tab');
      // Use the second tab's own document to verify it rendered the result.
      const secondSocket = new WebSocket(tab.webSocketDebuggerUrl);
      await new Promise((resolve, reject) => {secondSocket.onopen = resolve; secondSocket.onerror = reject;});
      let tabSerial = 0;
      try {
        await waitFor(() => new Promise(resolve => {
          secondSocket.onmessage = event => resolve(JSON.parse(event.data).result?.result?.value);
          secondSocket.send(JSON.stringify({id: ++tabSerial, method: 'Runtime.evaluate',
            params: {expression: '!!document.querySelector("#trends-import-result")', returnByValue: true}}));
        }), 'graph in new tab');
      } finally {secondSocket.close();}
    } finally {await call('Target.closeTarget', {targetId: newTab.targetId});}
    console.log('PASS A/B fixture CSV, precise validation and consent, saved draft recovery, locale/reload/new tab');

    await open('/en/research?preset=explore', 390);
    await prepare(csvCompare, tableCompare);
    const cancelled = await confirmAndRun();
    await click('.product-actions button');
    await waitFor(() => evaluate('!![...document.querySelectorAll("main [role=status]")].find(x=>x.textContent.includes("cancelled"))'), 'cancelled without late result');
    assert.ok(await evaluate('!document.querySelector("#trends-import-result")'));
    // The fixture keeps the cancelled worker alive briefly, like an in-flight provider request.
    await delay(2800);
    assert.ok(await evaluate('!document.querySelector("#trends-import-result")'));
    await open('/en/research?preset=explore', 1440);
    await prepare(csvCompare, tableCompare);
    const second = await confirmAndRun();
    assert.notEqual(firstEn, second);
    await chart();
    assert.ok(await evaluate('document.querySelector("#trends-import-result").closest("header").textContent.includes("career planning")'));
    assert.ok(await evaluate('document.documentElement.scrollWidth <= innerWidth + 1'));

    const runId = firstEn.split('/').at(-1);
    assert.equal(await evaluate(`fetch('/api/research/runs/${runId}', {credentials:'omit'}).then(r => r.status)`, true), 404);
    const firstPayload = await evaluate(`fetch('/api/research/runs/${runId}').then(r => r.json())`, true);
    assert.ok(await evaluate("!document.cookie.includes('hissiyat_research_session')"));
    const secondId = second.split('/').at(-1);
    const cross = await evaluate(`fetch('/api/research/runs/${secondId}/interpretation', {method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({package_id:${JSON.stringify(firstPayload.evidence[0].package_id)},language:'en'})}).then(r=>r.status)`, true);
    assert.equal(cross, 409);
    await open('/en/results', 390);
    await waitFor(() => evaluate('document.querySelectorAll(".study-history .entry-source").length === 3'), 'multiple recorded runs');
    await click(`.study-history a[href$="/${runId}"]`);
    await chart();
    assert.ok(await evaluate('document.querySelector("#trends-import-result").closest("header").textContent.includes("kurgusal araştırma")'));
    await waitFor(() => evaluate('!!document.querySelector("#csv-ai-TR details")'), 'evidence visible without model');
    await click('main > .product-actions button:first-child');
    await waitFor(() => evaluate('!!document.querySelector(".study-preview") && location.pathname.startsWith("/en/research/")'), 'copy old scope into new draft');
    assert.equal(await evaluate('document.querySelector("#study-file").files.length'), 0);
    const removed = await evaluate(`fetch('/api/research/runs/${cancelled.split('/').at(-1)}',{method:'DELETE'}).then(r=>r.status)`, true);
    assert.equal(removed, 200);
    await open(cancelled, 390);
    await waitFor(() => evaluate('document.querySelector(".study-error")?.textContent.includes("expired")'), 'unavailable result message');
    console.log('PASS D/E independent history/evidence, foreign session, safe cancellation and removal, model-independent charts');

    await open('/en/research?question=interest', 390);
    await click('[data-source=trends] h3 a');
    await click('main a[href*="preset=trends"]');
    await type('#study-term', 'other query');
    await type('.study-months input:first-of-type', '2026-09', true);
    await type('.study-months label:nth-child(2) input', '2026-10', true);
    await click('.study-form button[type=submit]');
    await waitFor(() => evaluate('!!document.querySelector(".study-form .entry-note")'), 'exact authorization gate');
    assert.ok(await evaluate('document.querySelector(".study-form .entry-note").textContent.includes("no active local server approval")'));
    assert.ok(await evaluate('document.querySelector(".study-form button[type=submit]").textContent.includes("Validate")'));
    const officialDraft = await evaluate('location.pathname.split("/").at(-1)');
    for (const scope of [
      {source:'trends', term:'career', start:'2026-09-05', end:'2026-10', geography:'TR'},
      {source:'trends', term:'career', start:'2026-09', end:'2026-10', geography:'GB'},
    ]) {
      const status = await evaluate(`(async () => {
        const path = '/api/research/drafts/${officialDraft}';
        const draft = await fetch(path).then(r => r.json());
        const reply = await fetch(path, {method:'PATCH',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({version:draft.version,scope:${JSON.stringify(scope)}})});
        return reply.status;
      })()`, true);
      assert.equal(status, 400);
    }
    await type('#study-term', 'career');
    await click('.study-form button[type=submit]');
    await waitFor(() => evaluate('!!document.querySelector(".study-consent")'), 'authorized fixture scope');
    const official = await confirmAndRun();
    await waitFor(() => evaluate('!!document.querySelector("#official-trends-result")'), 'official fixture summary');
    assert.ok(await evaluate('document.querySelector("main").textContent.includes("Fictional API verification")'));
    assert.ok(await evaluate('document.querySelector("main").textContent.includes("1 suppressed")'));
    assert.ok(await evaluate('!document.querySelector(".trend-plot, [data-testid=ai-generated-result], #ai-research-interpretation")'));
    await checkWidth('official fixture result at 390px');
    await shot('official-fixture-en-390');
    const officialRun = await evaluate(`fetch('/api/research/runs/${official.split('/').at(-1)}').then(r=>r.json())`, true);
    assert.equal(officialRun.result.data.summary.cadence, 'daily');
    assert.ok(!JSON.stringify(officialRun).includes('"points"'));
    const duplicate = await evaluate(`fetch('/api/research/runs',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({draft_id:${JSON.stringify(officialRun.draft_id)},version:${officialRun.version},permission:true})}).then(r=>r.json())`, true);
    assert.equal(duplicate.id, officialRun.id);
    await call('Page.reload');
    await waitFor(() => evaluate('!!document.querySelector("#official-trends-result")'), 'summary reload without API call');
    await waitFor(() => evaluate('!document.querySelector("#official-trends-result") && document.querySelector(".study-error")?.textContent.includes("expired")'), 'open result closes at fixture expiry');
    await call('Page.reload');
    await waitFor(() => evaluate('document.querySelector(".study-error")?.textContent.includes("expired")'), 'fixture retention expiry');
    console.log('PASS C official fixture, wrong scope blocked, suppressed/zero separated, summary only and idempotent re-open');

    if (productionUrl) {
      await open('/en/research?preset=explore', 320, productionUrl);
      assert.equal(await evaluate('document.querySelector("main form") === null'), true);
      for (const path of ['/api/research/runs', '/api/research/drafts/' + runId]) assert.equal((await fetch(productionUrl + path)).status, 404);
      assert.equal((await fetch(productionUrl + '/en/results/' + runId)).status, 404);
      console.log('PASS production workspace gates and private run/route restrictions');
    }
  }

  async function choose(selector, value) {
    await hydrated(selector);
    await evaluate(`(() => {
      const select = document.querySelector(${JSON.stringify(selector)});
      select.value = ${JSON.stringify(value)};
      select.dispatchEvent(new Event('change', {bubbles: true}));
    })()`);
    await waitFor(() => evaluate(`(() => {
      const select = document.querySelector(${JSON.stringify(selector)});
      const react = Object.keys(select).find(key => key.startsWith('__reactProps$'));
      return select[react]?.value === ${JSON.stringify(value)};
    })()`), selector);
  }
  async function textJourneys() {
    const card = '[data-testid=text-study-result]';
    const checked = () => waitFor(() => evaluate('!!document.querySelector("[data-testid=text-preview]")'), 'text collection preview');
    const result = () => waitFor(() => evaluate(`!!document.querySelector('${card}')`), 'text result');
    const validateFile = async name => {
      await selectFixture(name, '#text-file');
      await click('#text-attest');
      await click('#text-validate');
    };
    async function prepareText(lang, method, typeFilter = 'all') {
      await choose('#text-policy', 'fictional');
      await type('#text-reference', 'FICTIONAL-01');
      await type('#text-review', 'REVIEW-001');
      await choose('#text-language', lang);
      await choose('#text-content', typeFilter);
      await choose('#text-question', method);
    }
    await open('/tr/research?question=text', 320);
    await click('[data-source=text] a.entry-action');
    await waitFor(() => evaluate('!!document.querySelector("#text-policy")'), 'text research linked from discovery');
    assert.ok(await evaluate('document.querySelector("main > .entry-back").textContent.includes("Metin örüntüleri")'));
    await prepareText('en', 'terms');
    await validateFile(tableTr);
    assert.match(await alert(), /sütun/);
    await validateFile('fictional-local-text.csv');
    await checked();
    assert.ok(await evaluate('document.querySelector("[data-testid=text-preview]").textContent.includes("15")'));
    assert.ok(await evaluate('!document.querySelector("main").textContent.includes("fictional@example")'));
    await checkWidth('TR collection preview at 320px');
    await evaluate('document.querySelector("[data-testid=text-preview]").scrollIntoView({block: "start"})');
    await shot('b4a-text-preview-tr-320');
    await evaluate('document.querySelector("#text-run").focus()');
    await key('Enter', 13);
    const first = await resultPath();
    await result();
    assert.ok(await evaluate(`document.querySelector('${card}').textContent.includes("Kurgusal test")`));
    const runId = first.split('/').at(-1);
    const payload = await evaluate(`fetch('/api/research/runs/${runId}').then(reply => reply.json())`, true);
    assert.equal(payload.result.data.findings.denominator, 15);
    assert.equal(payload.result.data.findings.alternative_denominator, 14);
    assert.ok(!JSON.stringify(payload).includes('Library access and learning'));
    assert.ok(!JSON.stringify(payload).includes('text_base64'));
    await evaluate(`document.querySelector('${card} details summary').focus()`);
    await key('Enter', 13);
    await waitFor(() => evaluate(`!!document.querySelector('${card} details[open]')`), 'keyboard opens provenance');
    assert.ok(await evaluate(`document.querySelector('${card} details').textContent.includes("REVIEW-001")`));
    await checkWidth('TR text result at 320px');
    await shot('b4a-text-terms-tr-320');
    await click('.product-header a[lang=en]');
    await waitFor(() => evaluate(`location.pathname === '/en${first.slice(3)}' && !!document.querySelector('${card}')`), 'EN same result');
    await call('Page.reload');
    await result();
    assert.ok(await evaluate(`document.querySelector('${card}').textContent.includes("Fictional test")`));
    await open('/en/results', 390);
    await click(`a[href="/en/results/${runId}"]`);
    await result();
    await open('/en/research?preset=text', 1440);
    await prepareText('en', 'topics');
    await validateFile('fictional-local-text.csv');
    await checked();
    await click('#text-run');
    const topics = await resultPath();
    await result();
    assert.notEqual(topics, first);
    assert.ok(await evaluate(`document.querySelector('${card}').textContent.includes("Exploratory groups")`));
    await checkWidth('EN topic result at 1440px');
    await shot('b4a-text-nmf-en-1440');
    await open('/en/research?preset=text', 390);
    await prepareText('en', 'topics', 'comment');
    await validateFile('fictional-local-text.csv');
    await checked();
    await click('#text-run');
    await resultPath();
    await result();
    assert.ok(await evaluate(`document.querySelector('${card}').textContent.includes("Insufficient evidence")`));
    assert.equal((await fetch(baseUrl + '/api/research/runs/' + runId)).status, 404);
    if (productionUrl) {
      await open('/en/research?preset=text', 320, productionUrl);
      assert.ok(await evaluate('!document.querySelector("main form")'));
      assert.equal((await fetch(productionUrl + '/api/research/runs/' + runId)).status, 404);
      assert.equal((await fetch(productionUrl + '/api/research/drafts/' + payload.draft_id + '/text-preview',
        {method: 'POST', headers: {'Content-Type': 'application/json', Origin: productionUrl}, body: '{}'})).status, 404);
    }
    console.log('PASS B4A TR/EN validation, keyboard, coverage, terms, NMF, sparse scope, revisit and local-only gates (fictional)');
  }

  async function civilJourney(code) {
    assert.ok(/^[a-f0-9]{48}$/.test(code), 'valid one-use test code format');
    const fixture = process.env.HISSIYAT_B4B_FIXTURE === '1';
    const card = '[data-testid=text-study-result]';
    const provenance = '[data-testid=civil-provenance]';
    async function research(method, width, start, end) {
      await open('/en/research?preset=text', width);
      await choose('#text-policy', 'civil_pilot');
      await waitFor(() => evaluate(`!!document.querySelector('${provenance}')`), 'bound Civil source');
      await choose('#text-question', method);
      if (start) {
        await evaluate('document.querySelector("#text-scope").open = true');
        await type('#text-start', start, true);
        await type('#text-end', end, true);
      }
      await click('#text-attest');
      await click('#text-validate');
      await waitFor(() => evaluate('!!document.querySelector("[data-testid=text-preview]")'), 'Civil preview');
      await evaluate('document.querySelector("#text-run").focus()');
      await key('Enter', 13);
      const path = await resultPath();
      await waitFor(() => evaluate(`!!document.querySelector('${card}')`), 'Civil report');
      await checkWidth('Civil result');
      const id = path.split('/').at(-1);
      const value = await evaluate(`fetch('/api/research/runs/${id}').then(reply=>reply.json())`, true);
      const {result} = value;
      assert.equal(result.kind, 'text');
      assert.equal(result.data.fictional, fixture);
      assert.equal(value.scope.policy, 'civil_pilot');
      assert.equal(value.scope.sha256, result.data.civil.sample_sha256);
      const serialized = JSON.stringify(result);
      for (const key of ['comment_text', 'article_id', 'publication_id', 'text_base64', 'records_text', 'assignments']) {
        assert.ok(!serialized.includes('"' + key + '"'));
      }
      return {path, id, data: result.data};
    }
    await open('/tr/research?question=text', 320);
    await click('[data-source=text] a.entry-action');
    await choose('#text-policy', 'civil_pilot');
    await type('#civil-code', '0'.repeat(48));
    await click('#civil-claim');
    assert.match(await alert(), /Pilot kodu/);
    await type('#civil-code', code);
    await click('#civil-claim');
    await waitFor(() => evaluate(`!!document.querySelector('${provenance}')`), 'authorized Civil source');
    const terms = await research('terms', 1440);
    assert.equal(terms.data.status, 'completed');
    assert.ok(terms.data.findings.denominator <= terms.data.civil.selected);
    await click('.product-header a[lang=tr]');
    await waitFor(() => evaluate(`location.pathname === '/tr${terms.path.slice(3)}' &&
      document.querySelector('${card}')?.textContent.includes(${JSON.stringify(fixture ? 'Kurgusal test' : 'Doğrulanmış tarihsel korpus')})`), 'same verified result in Turkish');
    await call('Page.reload');
    await waitFor(() => evaluate(`!!document.querySelector('${card}')`), 'reopened Civil result');
    await evaluate(`document.querySelector('${card} .result-details').open = true;
      document.querySelector('${provenance} summary').focus()`);
    await key('Enter', 13);
    await waitFor(() => evaluate(`!!document.querySelector('${provenance}[open]')`), 'keyboard provenance');
    await evaluate(`document.querySelector('${provenance}').scrollIntoView({block:"start"})`);
    await shot('b4b-civil-evidence-tr');
    await open('/tr/results', 390);
    await click(`a[href="/tr/results/${terms.id}"]`);
    await waitFor(() => evaluate(`!!document.querySelector('${card}')`), 'history item belongs to same session');
    if (!fixture) {
      const repeat = await research('terms', 390);
      assert.notEqual(repeat.id, terms.id);
      assert.deepEqual(repeat.data.metadata, terms.data.metadata);
      assert.deepEqual(repeat.data.findings, terms.data.findings);
    }
    const topics = await research('topics', 1440);
    await shot('b4b-civil-topics-en');
    const empty = await research('topics', 390, '2015-01-01', '2015-01-01');
    assert.equal(empty.data.status, 'insufficient');
    assert.equal((await fetch(baseUrl + '/api/research/civil-pilot')).status, 404);
    assert.equal((await fetch(baseUrl + '/api/research/runs/' + terms.id)).status, 404);
    if (productionUrl) {
      assert.equal((await fetch(productionUrl + '/api/research/civil-pilot')).status, 404);
      assert.equal((await fetch(productionUrl + '/api/research/runs/' + terms.id)).status, 404);
    }
    console.log(JSON.stringify({source: terms.data.civil, terms: {metadata: terms.data.metadata, findings: terms.data.findings},
      topics: {metadata: topics.data.metadata, findings: topics.data.findings}, insufficient: {status: empty.data.status,
        eligible: empty.data.metadata.counts.eligible}, tr_en: true, keyboard: true, reopened: true, real_repeat: !fixture}));
    console.log(`PASS B4B ${fixture ? 'explicitly fictional rehearsal' : 'real source'}, bounded scope, privacy, linked results, locale and history`);
  }

  async function productJourneys() {
    async function openDetails() {
      await evaluate('document.querySelector("main .result-details > summary").focus()');
      await key('Enter', 13);
      await waitFor(() => evaluate('!!document.querySelector("main .result-details[open]")'), 'keyboard opens research details');
    }
    for (const [locale, width, other] of [['en', 1440, 'tr'], ['tr', 390, 'en']]) {
      await open('/' + locale, width);
      await shot('after-home-' + locale);
      assert.equal(await evaluate('document.querySelectorAll(".entry-paths li").length'), 3);
      await click('.entry-paths a[href*="view=cases"]');
      await click('[data-source=polis] a.entry-action');
      await waitFor(() => evaluate('!!document.querySelector("#polis-question")'), 'Pol.is question from home');
      assert.match(await evaluate('document.querySelector("#polis-question").textContent'), /224/);
      assert.match(await evaluate('document.querySelector("#polis-question").textContent'), /315/);
      assert.match(await evaluate('document.querySelector(".result-caution").innerText'), /2019/);
      assert.ok(await evaluate('!document.querySelector(".result-details[open], .result-ai[open]")'));
      await checkWidth('Pol.is result');
      await shot('after-polis-' + locale);
      await openDetails();
      assert.ok(await evaluate('!!document.querySelector(".result-details a[href*=creativecommons]")'));

      await open('/' + locale, width);
      await click('.entry-paths a[href*="question=text"]');
      await click('#compatible-sources a[href$="/research/civil-pilot"]');
      await waitFor(() => evaluate('document.querySelector("#text-result")?.textContent.includes("time")'), 'actual saved B4B finding');
      assert.match(await evaluate('document.querySelector("#text-result").textContent'), /26/);
      assert.match(await evaluate('document.querySelector("#text-result").textContent'), /360/);
      assert.ok(await evaluate('!document.querySelector("main form, .result-details[open], .result-ai") && !document.querySelector("main").innerText.includes("SHA-256")'));
      await checkWidth('Civil terms');
      await shot('after-civil-terms-' + locale);
      await openDetails();
      await evaluate('document.querySelector("[data-testid=civil-provenance] > summary").focus()');
      await key('Enter', 13);
      assert.ok(await evaluate('!!document.querySelector("[data-testid=civil-provenance][open] a[href*=creativecommons]")'));
      await click('.entry-filters a[href*="study=topics"]');
      await waitFor(() => evaluate('document.querySelector("#text-result")?.textContent.includes("132")'), 'actual saved B4B topic finding');
      assert.match(await evaluate('document.querySelector("#text-result").textContent'), /360/);
      assert.match(await evaluate('document.querySelector(".result-caution").innerText'), locale === 'tr' ? /önemli ölçüde değişti/ : /changed substantially/);
      assert.ok(await evaluate('!document.querySelector("main").innerText.includes("ARI")'));
      await checkWidth('Civil topics');
      await shot('after-civil-topics-' + locale);
      await click(`.product-header a[lang=${other}]`);
      await waitFor(() => evaluate(`location.pathname === '/${other}/research/civil-pilot' && location.search === '?study=topics'
        && document.querySelector("#text-result")?.textContent.includes("132")`), 'Civil locale retains selected result');
      await call('Page.reload');
      await waitFor(() => evaluate('document.querySelector("#text-result")?.textContent.includes("132")'), 'Civil reload');
      await click('.product-header a[href$="/results"]');
      await click('main a[href$="/research/civil-pilot"]');
      await waitFor(() => evaluate('document.querySelector("#text-result")?.textContent.includes("time")'), 'reopen verified study from Results');
    }
    console.log('PASS P1 TR/EN home, historical votes, real B4B archive (terms, topics, provenance, locale, reload, Results)');

    await open('/tr', 390);
    await click('.entry-paths a[href*="question=interest"]');
    await click('[data-source=explore] .entry-action');
    await type('#study-link', 'https://example.invalid/');
    await click('.study-inline button');
    assert.ok(await alert());
    await prepare(csvTr, tableTr);
    const path = await confirmAndRun();
    await chart();
    assert.match(await evaluate('document.querySelector(".result-caution").innerText'), /göreli|dışa aktarıma/);
    await waitFor(() => evaluate('!!document.querySelector("[data-testid=robustness-status]")'), 'verified window stability status');
    assert.ok(await evaluate('!document.querySelector("main .result-details[open], main .result-ai[open]")'));
    await checkWidth('Trends TR mobile');
    await shot('after-trends-tr-mobile');
    await openDetails();
    assert.ok(await evaluate('document.querySelector("#trends-interpretation a[target=_blank]").href.startsWith("https://trends.google.com/")'));
    await click('.product-header a[lang=en]');
    await waitFor(() => evaluate(`location.pathname === '/en${path.slice(3)}' && document.documentElement.lang === 'en'`), 'CSV locale retains result');
    await chart();
    assert.match(await evaluate('document.querySelector(".result-caution").innerText'), /relative to this export/);
    await checkWidth('Trends EN mobile');
    await shot('after-trends-en-mobile');
    if (productionUrl) {
      for (const study of ['/en/research/civil-pilot', '/tr/research/civil-pilot?study=topics']) {
        assert.equal((await fetch(productionUrl + study)).status, 404);
      }
      await open('/en', 390, productionUrl);
      assert.equal(await evaluate('!!document.querySelector("main a[href$=civil-pilot]")'), false);
    }
    console.log('PASS P1 Explore browser import and error recovery, relative index, window limits, source link and production gating');
  }

  async function apiFirstJourney(mode) {
    async function question(input) {
      await type('#t1-question', input);
      await click('#trends-workbench form button[type=submit]');
      await waitFor(() => evaluate('!!document.querySelector("#t1-mode")'), 'supported research controls');
    }
    async function startSimulation() {
      await click('#t1-run-simulation');
      const path = await resultPath();
      await waitFor(() => evaluate('!!document.querySelector("#t1-study-result")'), 'explicit simulation result');
      const id = path.split('/').at(-1);
      const run = await evaluate(`fetch('/api/research/runs/${id}').then(response => response.json())`, true);
      assert.equal(run.result.data.source, 'fictional_trends_study');
      assert.deepEqual(run.evidence, []);
      assert.equal((await fetch(baseUrl + '/api/research/runs/' + id)).status, 404);
      await checkWidth('T1 simulation result');
      return {path, run};
    }
    if (mode === 'fixture') {
      await open('/en', 1440);
      await click('[data-intent=series]');
      assert.equal(await evaluate('document.querySelector("#t1-term").value'), 'career');
      await click('#t1-review');
      await waitFor(() => evaluate('!!document.querySelector("#t1-run-official")'), 'exact approved fixture');
      assert.match(await evaluate('document.querySelector("#t1-run-official").textContent'), /offline API test/);
      await click('#t1-run-official');
      const path = await resultPath();
      await waitFor(() => evaluate('!!document.querySelector("#official-trends-result")'), 'summary-only result from existing official adapter');
      assert.match(await evaluate('document.querySelector("#official-trends-result").closest("header").textContent'), /Simulation/);
      assert.ok(await evaluate('!document.querySelector(".trend-plot")'));
      const run = await evaluate(`fetch('/api/research/runs/${path.split('/').at(-1)}').then(r=>r.json())`, true);
      assert.equal(run.result.data.source, 'fictional_trends_research');
      assert.ok(!JSON.stringify(run.result).includes('"points"'));
      await shot('t1-official-offline-en');
      await open('/en', 390);
      await click('[data-intent=series]');
      await click('#t1-review');
      await waitFor(() => evaluate('document.querySelector("#trends-workbench [role=status]")?.textContent.includes("no active local server approval")'), 'single approval consumed');
      assert.ok(await evaluate('!document.querySelector("#t1-run-official")'));
      console.log('PASS T1 known approved scope executes the real adapter path through the isolated fictional transport, once');
      return;
    }
    await open('/en', 1440);
    assert.ok(await evaluate('document.querySelector("#t1-question").getBoundingClientRect().bottom < innerHeight'));
    await shot('t1-home-en-desktop');
    await open('/tr', 390);
    await shot('t1-home-tr-mobile');
    await question('Türkiye’de yapay zekâya yönelik arama ilgisi nasıl değişti ve hangi ilişkili aramalar öne çıktı?');
    assert.equal(await evaluate('document.querySelectorAll(".t1-intents button").length'), 2);
    assert.equal(await evaluate('document.querySelector("#t1-geo").value'), 'TR');
    assert.equal(await evaluate('document.querySelector("#t1-term").value'), 'yapay zekâ');
    await type('#t1-start', '2025-01', true);
    await type('#t1-end', '2025-03', true);
    await click('#t1-review');
    await waitFor(() => evaluate('document.querySelector("#trends-workbench [role=status]")?.textContent.includes("Google’a istek göndermez")'), 'production-independent local scientific gate');
    assert.ok(await evaluate('!document.querySelector("#t1-run-official")'));
    const {path} = await startSimulation();
    await evaluate('document.querySelector("#t1-period").focus()');
    await key('ArrowRight', 39);
    await waitFor(() => evaluate('document.querySelector("#t1-period").value === "1"'), 'keyboard chart interaction');
    await shot('t1-series-tr-mobile');
    await click('.product-header a[lang=en]');
    await waitFor(() => evaluate(`location.pathname === '/en${path.slice(3)}' && !!document.querySelector("#t1-study-result")`), 'same simulated result in English');
    await call('Page.reload');
    await waitFor(() => evaluate('!!document.querySelector("#t1-study-result")'), 'result reload');
    await click('.product-header a[href$="/results"]');
    await click(`a[href="/en${path.slice(3)}"]`);
    await waitFor(() => evaluate('!!document.querySelector("#t1-study-result")'), 'result history');
    await open('/en', 1440);
    await click('[data-intent=top_queries]');
    await click('#t1-review');
    await waitFor(() => evaluate('document.querySelector("#trends-workbench [role=status]")?.textContent.includes("sends no request to Google")'),
      'unreviewed related method blocked before provider');
    assert.ok(await evaluate('!document.querySelector("#t1-run-official")'));
    const related = (await startSimulation()).run;
    assert.equal(related.result.data.method, 'getTopQueries');
    assert.equal(related.result.data.measurement, 'fictional_rank');
    await click('a[href*="mode=rising_queries"]');
    await waitFor(() => evaluate('document.querySelector("#t1-mode")?.value === "rising_queries"'), 'next research mode selected');
    await type('#t1-term', 'career');
    assert.equal(await evaluate('document.querySelector("#t1-mode").value'), 'rising_queries');
    const rising = (await startSimulation()).run;
    assert.equal(rising.result.data.rows[0].status, 'breakout');
    await shot('t1-rising-en');
    await open('/en', 390);
    await click('[data-intent=comparison]');
    const comparison = (await startSimulation()).run;
    assert.deepEqual(comparison.result.data.rows.map(row => row.key), ['solar energy', 'wind energy']);
    assert.match(await evaluate('document.querySelector(".result-caution").textContent'), /shared scale/);
    await shot('t1-comparison-en-mobile');
    await open('/en', 1440);
    await click('[data-intent=geography]');
    assert.equal(await evaluate('document.querySelector("#t1-mode").value'), 'geography');
    const geography = (await startSimulation()).run;
    assert.equal(geography.result.data.method, 'regions().list');
    assert.match(await evaluate('document.querySelector(".result-caution").textContent'), /default scope is unverified/);
    await shot('t1-geography-en');
    await open('/tr', 390);
    await question('Türkiye’de 2019-03-07 için günlük trend aramaları');
    const daily = (await startSimulation()).run;
    assert.equal(daily.result.data.method, null);
    assert.equal(daily.scope.day, '2019-03-07');
    assert.match(await evaluate('document.querySelector(".result-caution").textContent'), /ülke çapında/);
    await shot('t1-historical-ranking-tr-mobile');
    if (productionUrl) {
      await open('/en', 390, productionUrl);
      await click('[data-intent=series]');
      assert.ok(await evaluate('!document.querySelector("#t1-run-official,#t1-run-simulation,#t1-review")'));
      assert.equal((await fetch(productionUrl + '/api/research/trends-review', {method: 'POST',
        headers: {'Content-Type': 'application/json', Origin: productionUrl}, body: '{}'})).status, 404);
    }
    console.log('PASS T1 guided series, top/rising queries, follow-up navigation, comparison, geography, historical rankings, keyboard, locales, history and production boundary');
  }

  async function relatedJourney(scenario) {
    await open('/en', 1440);
    await type('#t1-question', 'Which related searches appear for “jobs”?');
    await click('#trends-workbench form button');
    await click('#t1-review');
    await waitFor(() => evaluate('document.querySelector("#trends-workbench [role=status]")?.textContent.includes("no active local server approval")'),
      'related scope rejects other term');
    assert.ok(await evaluate('!document.querySelector("#t1-run-official")'));
    await type('#t1-term', 'career');
    await click('#t1-review');
    await waitFor(() => evaluate('!!document.querySelector("#t1-run-official")'), 'reviewed fictional scope');
    await click('#t1-run-official');
    const path = await resultPath();
    const id = path.split('/').at(-1);
    if (scenario !== 'related') {
      const expected = {related_auth: 'provider_auth_required', related_denied: 'provider_denied',
        related_rate: 'rate_limited', related_invalid: 'invalid_response'}[scenario];
      await alert();
      const failed = await evaluate(`fetch('/api/research/runs/${id}').then(r=>r.json())`, true);
      assert.equal(failed.code, expected);
      assert.ok(!failed.result);
      assert.ok(await evaluate('!document.querySelector("#related-trends-result,.trend-plot,#t1-study-result")'));
      console.log('PASS T2 related provider scenario ' + expected + ' without fallback');
      return;
    }
    await waitFor(() => evaluate('!!document.querySelector("#related-trends-result")'), 'reviewed query projection');
    const result = await evaluate(`fetch('/api/research/runs/${id}').then(r=>r.json())`, true);
    assert.deepEqual(result.result.data.matches, [{concept: 'job_search', rank: 2}, {concept: 'career_planning', rank: 3}]);
    assert.deepEqual(result.evidence, []);
    const serialized = JSON.stringify(result);
    for (const value of ['fixture-private-related-string', '98765', 'fixture_rows', 'fictional-browser-key']) {
      assert.ok(!serialized.includes(value));
    }
    assert.match(await evaluate('document.querySelector("#related-trends-result").closest("header").textContent'), /Simulation/);
    await shot('t2-related-en-desktop');
    await click('.product-header a[lang=tr]');
    await waitFor(() => evaluate(`location.pathname === '/tr${path.slice(3)}' && !!document.querySelector("#related-trends-result")`),
      'related result translated in same session');
    await call('Page.reload');
    await waitFor(() => evaluate('!!document.querySelector("#related-trends-result")'), 'related reload');
    await call('Emulation.setDeviceMetricsOverride', {width: 390, height: 940, deviceScaleFactor: 1, mobile: false});
    await checkWidth('related mobile');
    assert.match(await evaluate('document.querySelector("main").innerText'), /Kariyer planlama/);
    await shot('t2-related-tr-mobile');
    await click('.product-header a[href$="/results"]');
    await waitFor(() => evaluate('!!document.querySelector(".study-history")'), 'related result in history');
    assert.match(await evaluate('document.querySelector(".study-history").textContent'), /Simülasyon/);
    assert.equal((await fetch(baseUrl + '/api/research/runs/' + id)).status, 404);
    console.log('PASS T2 related projection, scope isolation, bilingual result, reload, history and no raw rows');
  }

  async function repairJourney() {
    const scopeRoute = '/research?question=interest';
    const scopeOnly = process.env.HISSIYAT_T2_SCOPE_CHECK_ONLY === '1';
    const scopeValues = () => evaluate('[document.querySelector("#t1-start").value, document.querySelector("#t1-end").value]');
    const noDateInputs = () => evaluate('!document.querySelector("#t1-start,#t1-end")');
    async function chooseMode(mode) {
      await hydrated('#t1-mode');
      await evaluate(`(() => {
        const select = document.querySelector('#t1-mode');
        select.value = ${JSON.stringify(mode)};
        select.dispatchEvent(new Event('change', {bubbles: true}));
      })()`);
      await waitFor(() => evaluate(`document.querySelector('#t1-mode').value === ${JSON.stringify(mode)}`), 'new research mode');
    }
    async function inspectDevTools() {
      await waitFor(() => evaluate('!!document.querySelector("nextjs-portal")?.shadowRoot?.querySelector("button")'), 'visible Next dev tools');
      assert.equal(await evaluate(`!!document.querySelector('nextjs-portal').shadowRoot.querySelector(
        '[data-issues-count-animation],[data-nextjs-dialog-overlay]')`), false);
    }
    async function simulation(method) {
      await click('#t1-run-simulation');
      const path = await resultPath();
      await waitFor(() => evaluate('!!document.querySelector("#t1-study-result")'), 'completed simulation');
      const run = await evaluate(`fetch('/api/research/runs/${path.split('/').at(-1)}').then(r=>r.json())`, true);
      assert.equal(run.result.data.method, method);
      assert.equal(run.result.data.source, 'fictional_trends_study');
      assert.deepEqual(run.evidence, []);
      return path;
    }
    for (const language of ['tr', 'en']) {
      const tr = language === 'tr';
      await open('/' + language + scopeRoute, tr ? 1440 : 390);
      await click('[data-intent=series]');
      assert.equal(await evaluate('document.querySelectorAll("#t1-scope-heading").length'), 1);
      assert.ok(await evaluate('document.querySelector("#t1-scope-heading").textContent !== document.querySelector("label[for=t1-mode]").textContent'));
      assert.deepEqual(await scopeValues(), ['2026-09', '2026-10']);
      assert.match(await evaluate('document.querySelector("#t1-review").textContent'),
        tr ? /koşullarını kontrol et/ : /Check live query prerequisites/);
      const runRequests = requests.filter(url => url.startsWith(baseUrl + '/api/research/runs')).length;
      await click('#t1-review');
      await waitFor(() => evaluate('document.querySelector("[data-testid=trends-recorded-coverage]")?.textContent.includes("61")'),
        'exact recorded coverage summary');
      assert.match(await evaluate('document.querySelector("[data-testid=trends-recorded-coverage] strong").textContent'),
        tr ? /Önceki API doğrulaması/ : /Previous API verification/);
      assert.match(await evaluate('document.querySelector("#trends-workbench .t1-source [role=status]").textContent'),
        tr ? /Canlı sorgu başlatılmadı/ : /No live query was started/);
      assert.equal(requests.filter(url => url.startsWith(baseUrl + '/api/research/runs')).length, runRequests);
      assert.ok(await evaluate('!document.querySelector(".study-error,#t1-run-official")'));
      await inspectDevTools();
      await evaluate('document.querySelector("#t1-scope-heading").scrollIntoView({block:"start"})');
      await shot('repair-scope-' + language);
      if (scopeOnly) continue;

      await type('#t1-end', '2026-08', true);
      await click('#t1-review');
      assert.equal(await alert(), tr ? 'Bitiş ayı başlangıç ayından önce olamaz.' : 'The end month cannot be before the start month.');
      await shot('repair-range-' + language);
      await chooseMode('comparison');
      assert.ok(await noDateInputs());
      assert.ok(await evaluate('!document.querySelector(".study-error")'));
      await click('#t1-run-simulation');
      assert.match(await alert(), tr ? /ikinci arama terimi/ : /second search term/);
      await type('#t1-second', 'career');
      await click('#t1-run-simulation');
      assert.match(await alert(), tr ? /iki farklı/ : /two different/);
      await type('#t1-second', 'education');
      const compared = await simulation('getGraphAverages');
      await inspectDevTools();
      if (tr) await shot('repair-comparison-tr');

      await open('/' + language + scopeRoute, tr ? 1440 : 390);
      await click('[data-intent=top_queries]');
      assert.ok(await noDateInputs());
      await click('#t1-review');
      await waitFor(() => evaluate('!!document.querySelector("#trends-workbench .t1-source [role=status]")'), 'related scope review');
      assert.ok(await evaluate('!document.querySelector(".study-error,#t1-run-official")'));
      await simulation('getTopQueries');
      await inspectDevTools();
      await shot('repair-related-' + language);

      await open('/' + language + scopeRoute, tr ? 1440 : 390);
      await click('[data-intent=series]');
      const series = await simulation('getGraph');
      await waitFor(() => evaluate('!!document.querySelector(".trend-plot svg")'), 'series chart');
      await inspectDevTools();
      await shot('repair-series-' + language);
      await call('Page.reload');
      await waitFor(() => evaluate('!!document.querySelector(".trend-plot svg")'), 'series survives reload');
      if (tr) {
        await click('.product-header a[lang=en]');
        await waitFor(() => evaluate(`location.pathname === '/en${series.slice(3)}' && !!document.querySelector(".trend-plot svg")`), 'localized same result');
      }
      await click('.product-header a[href$="/results"]');
      await click(`a[href="/en${compared.slice(3)}"]`);
      await waitFor(() => evaluate('!!document.querySelector("#t1-study-result")'), 'comparison survives in session history');
      await inspectDevTools();
    }
    for (const response of responses.filter(item => item.response.url.startsWith(baseUrl + '/api/research/'))) {
      assert.ok(response.response.status < 400, `Unexpected local research error ${response.response.status} for ${response.response.url}`);
    }
    assert.deepEqual(browserErrors, []);
    if (productionUrl) {
      await open('/en' + scopeRoute, 390, productionUrl);
      assert.ok(await evaluate('!document.querySelector("#t1-review,#t1-run-simulation,#t1-run-official")'));
      assert.equal((await fetch(productionUrl + '/api/research/capabilities')).status, 404);
      assert.equal((await fetch(productionUrl + '/api/research/trends-review', {method: 'POST',
        headers: {'Content-Type': 'application/json', Origin: productionUrl}, body: '{}'})).status, 404);
    }
    console.log(scopeOnly ? 'PASS TR/EN local scope check labels the archived record and creates no research run'
      : 'PASS T2 repair in TR/EN: recorded scope, invalid range, date-free comparison and related queries, series, reload, history and clear Next dev tools');
  }

  async function liveWikiJourney() {
    async function edition(value) {
      await hydrated('#wiki-edition');
      await evaluate(`(() => {
        const select = document.querySelector('#wiki-edition');
        select.value = ${JSON.stringify(value)};
        select.dispatchEvent(new Event('change', {bubbles: true}));
      })()`);
    }
    async function result(expectedTitle, expectedEdition, file) {
      await click('#wiki-pageviews button[type=submit]');
      await waitFor(() => evaluate('!!document.querySelector("[data-testid=wiki-confirmed-articles],main .study-error")'),
        'single article identity');
      assert.ok(!await evaluate('!!document.querySelector("main .study-error")'));
      await click('#wiki-pageviews button[type=submit]');
      const path = await resultPath();
      await waitFor(() => evaluate('!!document.querySelector("#wiki-pageviews-result,main .study-error")'), 'Wikimedia result');
      const error = await evaluate('document.querySelector("main .study-error")?.textContent');
      assert.ok(!error, error);
      const run = await evaluate(`fetch('/api/research/runs/${path.split('/').at(-1)}').then(reply=>reply.json())`, true);
      assert.equal(run.result.kind, 'wiki_pageviews');
      const data = run.result.data;
      assert.equal(data.title, expectedTitle);
      assert.equal(data.edition, expectedEdition);
      assert.equal(data.source, 'wikimedia_analytics');
      assert.equal(data.measurement, 'article_pageviews');
      assert.equal(data.points.length, 31);
      const values = data.points.filter(point => point.status === 'observed').map(point => point.value);
      assert.ok(values.length > 0 && values.every(Number.isSafeInteger));
      assert.equal(data.summary.total, values.reduce((sum, value) => sum + value, 0));
      assert.equal(data.summary.peak_views, Math.max(...values));
      assert.equal(data.summary.observed_days, values.length);
      assert.deepEqual(run.evidence, []);
      assert.match(await evaluate('document.querySelector("[aria-labelledby=wiki-pageviews-result] header").textContent'), /Wikimedia Analytics API/);
      assert.equal(await evaluate('document.querySelector("[aria-labelledby=wiki-pageviews-result] .trend-plot svg")?.getAttribute("aria-label")'),
        path.startsWith('/tr/') ? 'Günlük sayfa görüntülemeleri (UTC)' : 'Daily pageviews (UTC)');
      assert.ok(await evaluate("!![...document.querySelectorAll('.result-details a')].find(link => link.href.startsWith('https://wikimedia.org/api/rest_v1/metrics/pageviews'))"));
      await hydrated('#wiki-chart-day');
      await evaluate('document.querySelector("#wiki-chart-day").focus()');
      await key('ArrowRight', 39);
      await waitFor(() => evaluate('document.querySelector("#wiki-chart-day").value === "1"'), 'keyboard chart interaction');
      await shot(file);
      console.log(JSON.stringify({source: data.source, edition: data.edition, title: data.title, page_id: data.page_id,
        start: data.start, end: data.end, api_url: data.api_url, summary: data.summary, run: path}));
      return {path, data};
    }
    await open('/tr', 1440);
    await click('.entry-paths a[href*="preset=pageviews"]');
    await type('#wiki-title', 'Solar energy');
    await edition('en');
    await type('#wiki-start', '2025-10-01', true);
    await type('#wiki-end', '2025-09-30', true);
    const prior = requests.filter(url => url.includes('/api/research/runs')).length;
    await click('#wiki-pageviews button[type=submit]');
    assert.equal(await alert(), 'Bitiş günü başlangıç gününden sonra olmalı.');
    assert.equal(requests.filter(url => url.includes('/api/research/runs')).length, prior);
    await shot('wiki-invalid-tr');
    await type('#wiki-end', '2025-10-31', true);
    const first = await result('Solar energy', 'en', 'wiki-solar-tr');
    await click('.product-header a[lang=en]');
    const firstEnglish = '/en' + first.path.slice(3);
    await waitFor(() => evaluate(`location.pathname === ${JSON.stringify(firstEnglish)} && !!document.querySelector("#wiki-pageviews-result")`), 'translated actual result');
    await call('Page.reload');
    await waitFor(() => evaluate('!!document.querySelector("#wiki-pageviews-result")'), 'same actual result after reload');
    await shot('wiki-solar-en');
    await click('.result-next a[href*="preset=pageviews"]');
    await type('#wiki-title', 'Yanardağ');
    await edition('tr');
    await type('#wiki-start', '2025-10-01', true);
    await type('#wiki-end', '2025-10-31', true);
    const second = await result('Yanardağ', 'tr', 'wiki-volcano-en');
    assert.notEqual(first.data.summary.total, second.data.summary.total);
    assert.notDeepEqual(first.data.points.map(point => point.value), second.data.points.map(point => point.value));
    await open('/en/results', 390);
    await click(`.study-history a[href="${firstEnglish}"]`);
    await waitFor(() => evaluate('!!document.querySelector("#wiki-pageviews-result")'), 'first actual result from history');
    assert.equal(await evaluate('location.pathname'), firstEnglish);
    console.log('PASS live Wikimedia for two titles, invalid range without submission, provenance, keyboard, locale, reload and session history');
  }

  async function w2Journey() {
    async function enterWiki(first, second, language = 'tr', dates = ['2025-10-01', '2025-10-31']) {
      await open('/' + language + '/research?preset=' + (second ? 'wiki-compare' : 'pageviews'));
      await type('#research-question', second ? first + ' / ' + second : first);
      await type('#wiki-title', first);
      if (second) {
        await type('#wiki-second', second);
      }
      await type('#wiki-start', dates[0], true);
      await type('#wiki-end', dates[1], true);
    }
    const submit = () => click('#wiki-pageviews button[type=submit]');
    async function readRun(path) {
      return evaluate(`fetch('/api/research/runs/${path.split('/').at(-1)}').then(r=>r.json())`, true);
    }
    async function compare(first, second, screenshot) {
      await enterWiki(first, second);
      await submit();
      await waitFor(() => evaluate('!!document.querySelector("[data-testid=wiki-confirmed-articles],.study-error")'), 'exact title confirmation');
      assert.ok(!await evaluate('!!document.querySelector(".study-error")'));
      assert.equal(await evaluate('document.querySelectorAll("[data-testid=wiki-confirmed-articles] li").length'), 2);
      await submit();
      const path = await resultPath();
      await waitFor(() => evaluate('!!document.querySelector("#wiki-comparison-result,.study-error")'), 'actual comparison result');
      assert.ok(!await evaluate('!!document.querySelector(".study-error")'));
      const result = await readRun(path);
      assert.equal(result.result.kind, 'wiki_comparison');
      const {articles, collected_at} = result.result.data;
      const {analysis} = result;
      assert.equal(analysis.unit, 'pageviews');
      assert.deepEqual(articles.map(item => item.requested_title), [first, second]);
      assert.deepEqual(articles.map(item => item.edition), ['tr', 'tr']);
      assert.notEqual(articles[0].page_id, articles[1].page_id);
      assert.deepEqual(articles[0].points.map(item => item.date), articles[1].points.map(item => item.date));
      assert.equal(articles[0].points.length, 31);
      const totals = articles.map(item => item.points.reduce((sum, point) => sum + (point.value ?? 0), 0));
      const paired = articles[0].points.flatMap((point, index) => point.value !== null && articles[1].points[index].value !== null
        ? [point.value - articles[1].points[index].value] : []);
      assert.equal(analysis.aligned.days, paired.length);
      assert.equal(analysis.aligned.total_difference, paired.reduce((sum, value) => sum + value, 0));
      for (const [index, article] of articles.entries()) {
        const observed = article.points.filter(point => point.value !== null);
        assert.equal(analysis.series[index].total, totals[index]);
        assert.equal(analysis.series[index].peak.value, Math.max(...observed.map(point => point.value)));
        if (analysis.series[index].windows) {
          assert.equal(analysis.series[index].windows.first.mean, article.points.slice(0, 7).reduce((sum, point) => sum + point.value, 0) / 7);
          assert.equal(analysis.series[index].windows.last.mean, article.points.slice(-7).reduce((sum, point) => sum + point.value, 0) / 7);
        }
      }
      assert.equal(await evaluate('document.querySelectorAll(".trend-plot svg g").length'), 2);
      assert.equal(await evaluate("Array.from(document.querySelectorAll('.result-details a')).filter(a=>a.href.includes('/metrics/pageviews/per-article/')).length"), 2);
      await hydrated('#wiki-chart-day'); await evaluate('document.querySelector("#wiki-chart-day").focus()'); await key('ArrowRight', 39);
      await waitFor(() => evaluate('document.querySelector("#wiki-chart-day").value === "1"'), 'comparison chart keyboard');
      await shot(screenshot);
      console.log(JSON.stringify({operation: 'wiki_comparison', path, collected_at, aligned: analysis.aligned,
        articles: articles.map((article, index) => ({title: article.title, url: article.api_url, ...analysis.series[index]}))}));
      return {path, result};
    }
    await enterWiki('Yanardağ', 'Deprem', 'tr', ['2025-10-01', '2025-09-30']);
    const networkBefore = requests.filter(url => url.includes('/api/research/drafts')).length;
    await submit();
    assert.equal(await alert(), 'Bitiş günü başlangıç gününden sonra olmalı.');
    assert.equal(requests.filter(url => url.includes('/api/research/drafts')).length, networkBefore);
    const first = await compare('Yanardağ', 'Deprem', 'w2-wiki-earth-tr');
    await click('.product-header a[lang=en]');
    const english = '/en' + first.path.slice(3);
    await waitFor(() => evaluate(`location.pathname === ${JSON.stringify(english)} && !!document.querySelector("#wiki-comparison-result")`), 'same result in English');
    await call('Page.reload');
    await waitFor(() => evaluate('!!document.querySelector("#wiki-comparison-result")'), 'comparison reload');
    await shot('w2-wiki-earth-en');
    const second = await compare('Güneş enerjisi', 'Rüzgâr enerjisi', 'w2-wiki-energy-tr');
    assert.notDeepEqual(first.result.analysis.series.map(item => item.total), second.result.analysis.series.map(item => item.total));
    await open('/en/results', 390);
    await click(`.study-history a[href="${english}"]`);
    await waitFor(() => evaluate('!!document.querySelector("#wiki-comparison-result")'), 'comparison from history');
    const model = await evaluate(`fetch('/api/research/runs/${first.path.split('/').at(-1)}/series-interpretation',
      {method:"POST"}).then(async r=>({status:r.status,data:await r.json()}))`, true);
    if (first.result.analysis.ai_available) assert.equal(model.status, 200);
    else assert.deepEqual(model, {status: 503, data: {code: 'model_disabled'}});
    assert.ok(await evaluate('!!document.querySelector("[data-testid=measured-series-analysis]")'));
    await enterWiki('Mercury', 'Solar energy', 'en');
    await submit();
    assert.match(await alert(), /disambiguation/);
    assert.ok(!await evaluate('!!document.querySelector("[data-testid=wiki-confirmed-articles]")'));
    await enterWiki('COVID-19 pandemic', null, 'en', ['2015-10-01', '2015-10-14']);
    await submit();
    await resultPath();
    assert.match(await alert(), /returned no pageviews/);
    assert.ok(!await evaluate('!!document.querySelector(".trend-plot")'));
    console.log('PASS W2 genuine comparisons, title confirmation, ambiguity, missing coverage, language, reload, history, and model fallback');
  }

  async function w2RealCsv() {
    await open('/tr/research?preset=explore');
    const scope = 'https://trends.google.com/trends/explore?date=2026-09-01%202026-10-31&geo=TR&q=yapay%20zeka&hl=en-US';
    await type('#research-question', 'Yapay zekâ arama ilgisi');
    await type('#study-link', scope);
    await hydrated('#study-file');
    const doc = await call('DOM.getDocument');
    const el = await call('DOM.querySelector', {nodeId: doc.root.nodeId, selector: '#study-file'});
    const file = realpathSync(process.env.HISSIYAT_W2_CSV);
    assert.equal(file.toLowerCase(), 'c:\\users\\asus\\downloads\\multitimeline.csv');
    await call('DOM.setFileInputFiles', {nodeId: el.nodeId, files: [file]});
    await waitFor(() => evaluate('!!document.querySelector("[data-testid=explore-file-scope]")'), 'authentic file metadata');
    const path = await confirmAndRun();
    await waitFor(() => evaluate('!!document.querySelector("[data-testid=measured-window-comparison]")'), 'real CSV window analysis');
    const counts = await evaluate(`fetch('/api/research/runs/${path.split('/').at(-1)}').then(r=>r.json()).then(run=>{
      const points = run.result.data.series[0].points, a = run.analysis.series[0], usable = points.filter(x => x.status === 'observed' && x.value !== 0);
      const mean = rows => rows.reduce((sum, point) => sum + point.value, 0) / rows.length;
      return {unit:run.analysis.unit, cadence:run.analysis.cadence, usable:usable.length, calculated:mean(usable), mean:a.mean,
        slots:a.slots, used:a.used, window:a.windows, first:mean(points.slice(0,7)), last:mean(points.slice(-7))};
    })`, true);
    assert.equal(counts.unit, 'explore_index_points');
    assert.equal(counts.cadence, 'daily');
    assert.equal(counts.mean, counts.calculated);
    assert.equal(counts.used, counts.usable);
    assert.equal(counts.window.first.mean, counts.first);
    assert.equal(counts.window.last.mean, counts.last);
    assert.equal(counts.window.relative_percent, null);
    if (shots) {
      const clip = await evaluate(`(() => {
        const e = document.querySelector('[data-testid=measured-window-comparison]');
        e.scrollIntoView({block:'center'});
        const b=e.getBoundingClientRect();
        return {x:b.left+scrollX,y:b.top+scrollY,width:b.width,height:b.height,scale:1};
      })()`);
      writeFileSync(join(shots, 'w2-real-csv-window.png'), Buffer.from((await call('Page.captureScreenshot', {format:'png',clip,captureBeyondViewport:true})).data, 'base64'));
    }
    console.log(JSON.stringify({operation:'verified_explore_import', slots:counts.slots, usable:counts.used, mean:counts.mean, windows:counts.window}));
  }

  if (process.env.HISSIYAT_W2_CSV) await w2RealCsv();
  else if (process.env.HISSIYAT_W2_LIVE === '1') await w2Journey();
  else if (process.env.HISSIYAT_LIVE_WIKI === '1') await liveWikiJourney();
  else if (process.env.HISSIYAT_T2_REPAIR === '1') await repairJourney();
  else if (process.env.HISSIYAT_T2) await relatedJourney(process.env.HISSIYAT_T2);
  else if (process.env.HISSIYAT_T1) await apiFirstJourney(process.env.HISSIYAT_T1);
  else if (process.env.HISSIYAT_P1 === '1') await productJourneys();
  else if (process.env.HISSIYAT_B4B_CLAIM) await civilJourney(process.env.HISSIYAT_B4B_CLAIM);
  else if (process.env.HISSIYAT_B4A === '1') await textJourneys();
  else if (process.env.HISSIYAT_B2_PROVIDER_CHECK) await rejectedProvider(process.env.HISSIYAT_B2_PROVIDER_CHECK);
  else await mainJourneys();
  assert.ok(!browserErrors.some(error => /MISSING_MESSAGE|Hydration|ReferenceError|TypeError|Uncaught/.test(error)), browserErrors.join('\n'));
  assert.ok(requests.every(url => !/^https?:/.test(url) || new URL(url).hostname === '127.0.0.1'));
  console.log('PASS Chrome loopback-only request log, no checked runtime/locale failures');
  await call('Browser.close').catch(() => {});
} finally {
  websocket?.close();
  if (child.exitCode === null) child.kill();
  await delay(2400);
  const checked = realpathSync(profile);
  assert.match(relative(tempRoot, checked), /^hissiyat-b2-[A-Za-z0-9]+$/);
  rmSync(checked, {recursive: true, force: true, maxRetries: 12, retryDelay: 150});
}
