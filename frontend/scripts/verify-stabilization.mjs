// B3 Chrome acceptance on a standard loopback workspace.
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
const profile = mkdtempSync(join(tempRoot, 'hissiyat-b3-'));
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
  let interception;
  websocket.onmessage = ({data}) => {
    const message = JSON.parse(data);
    if (message.method === 'Fetch.requestPaused' && interception) void interception(message.params).catch(error => browserErrors.push(error.message));
    if (message.method === 'Network.requestWillBeSent') requests.push(message.params.request.url);
    if (message.method === 'Network.responseReceived') responses.push(message.params);
    if (message.method === 'Runtime.exceptionThrown') browserErrors.push(message.params.exceptionDetails.exception?.description?.split('\n')[0] ?? message.params.exceptionDetails.text);
    if (message.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(message.params.type)) browserErrors.push(message.params.args.map(arg => arg.value ?? arg.description).filter(value => typeof value === 'string').join(' ').slice(0, 300));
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



  const mode = process.env.HISSIYAT_B3_MODEL ?? 'model_disabled';
  const screenshots = process.env.HISSIYAT_B3_SCREENSHOTS;
  const ai = '#ai-research-interpretation';
  const polisPath = '/api/research/cases/polis/interpretation';
  const runtime = expression => evaluate(`(() => {${expression}})()`);
  async function checkWidth(label) {
    const overflow = await evaluate('document.documentElement.scrollWidth-document.documentElement.clientWidth');
    if (overflow > 1) {
      const elements = await runtime(`
        const viewport = document.documentElement.clientWidth;
        return [...document.querySelectorAll('main *')].filter(element =>
          element.getBoundingClientRect().right > viewport + 1 && !element.closest('[role=region][tabindex]'))
          .slice(0, 8).map(element => element.tagName.toLowerCase() + (element.id ? '#' + element.id : ''));
      `);
      assert.fail(label + ' horizontal overflow: ' + overflow + 'px (' + elements.join(', ') + ')');
    }
  }
  async function open(path, width = 1440, scale = 1, origin = baseUrl) {
    await call('Emulation.setDeviceMetricsOverride', {width, height: 940, deviceScaleFactor: scale, mobile: false});
    await call('Page.navigate', {url: origin + path});
    await waitFor(() => evaluate(`location.href === ${JSON.stringify(origin + path)} && document.readyState !== "loading" && !!document.querySelector("main h1")`), path);
    await waitFor(() => runtime(`
      const link = document.querySelector('.product-header a[lang]');
      return link && Object.keys(link).some(key => key.startsWith('__reactProps$'));
    `), path + ' hydrated navigation');
    await evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))', true);
    await checkWidth(path);
  }
  async function checkResponsive(label) {
    for (const [width, scale] of [[320, 1], [1440, 1], [720, 2], [390, 1]]) {
      await call('Emulation.setDeviceMetricsOverride', {width, height:940, deviceScaleFactor:scale, mobile:false});
      await evaluate('new Promise(resolve => requestAnimationFrame(resolve))', true);
      await checkWidth(`${label} at ${width} CSS px, DPR ${scale}`);
    }
  }
  function shown(selector) {
    return waitFor(() => evaluate(`!!document.querySelector(${JSON.stringify(selector)})?.getClientRects().length`), selector);
  }
  async function click(selector) {
    await shown(selector);
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
  }
  async function key(name, code) {
    for (const type of ['keyDown', 'keyUp']) await call('Input.dispatchKeyEvent', {
      type, key: name, code: name, windowsVirtualKeyCode: code,
      ...(name === 'Enter' && type === 'keyDown' ? {text:'\r', unmodifiedText:'\r'} : {}),
    });
  }
  async function choose(selector, value) {
    await waitFor(() => runtime(`
      const field = document.querySelector(${JSON.stringify(selector)});
      return field && Object.keys(field).some(key => key.startsWith('__reactProps$'));
    `), selector + ' controls are connected');
    await runtime(`
      const field = document.querySelector(${JSON.stringify(selector)});
      field.value = ${JSON.stringify(value)};
      field.dispatchEvent(new Event('change', {bubbles:true}));
    `);
    await waitFor(() => runtime(`
      const field = document.querySelector(${JSON.stringify(selector)});
      const props = Object.keys(field).find(key => key.startsWith('__reactProps$'));
      return field[props].value === ${JSON.stringify(value)};
    `), selector + ' selection saved');
  }
  async function expandAll(selector = 'main') {
    await runtime(`
      const scope = document.querySelector(${JSON.stringify(selector)});
      scope.querySelectorAll('details:not([open]) > summary').forEach(summary => summary.click());
    `);
    assert.equal(await evaluate(`document.querySelectorAll(${JSON.stringify(selector + ' details:not([open])')}).length`), 0);
  }
  async function shot(name, selector) {
    if (!screenshots) return;
    if (selector) await runtime(`document.querySelector(${JSON.stringify(selector)}).scrollIntoView({block:'start'});`);
    writeFileSync(join(screenshots, name + '.png'), Buffer.from((await call('Page.captureScreenshot', {format:'png'})).data, 'base64'));
  }
  const body = async (entry) => JSON.parse((await call('Network.getResponseBody', {requestId: entry.requestId})).body);
  const urlPath = url => new URL(url).pathname;
  async function generation(endpoint, source, locale) {
    await shown(ai + '[data-model-status="ready"] button:not(:disabled)');
    const start = Date.now(), prior = responses.length;
    await click(ai + ' button');
    await shown(ai + '[aria-busy="true"]');
    const response = await waitFor(() => responses.slice(prior).find(item => urlPath(item.response.url) === endpoint), 'actual local inference', 175000);
    assert.equal(response.response.status, 200);
    await shown(ai + '[aria-busy="false"] [data-testid=ai-generated-result]');
    const output = await body(response);
    assert.equal(output.model, 'hissiyat-qwen3-1.7b');
    assert.equal(output.prompt_version, 'research_interpretation_v2');
    assert.equal(output.verification, 'evidence_bound_clause_allowlist');
    assert.equal(output.result.scope.source, source);
    assert.equal(output.result.language, locale);
    assert.equal(output.package_id, output.evidence_package.package_id);
    assert.ok(output.result.answer.every(item => output.evidence_package.facts.some(fact => fact.id === item.evidence_id)));
    console.log('PASS actual Qwen V2 ' + source + ' ' + locale + ' · ' + Math.round((Date.now()-start)/1000) + 's');
    return output;
  }
  async function checkPolis(active) {
    await open('/tr', 390);
    await key('Tab',9);
    assert.equal(await evaluate('document.activeElement.hash'), '#main-content');
    await key('Enter',13);
    assert.equal(await evaluate('document.activeElement.id'), 'main-content');
    await click('.entry-hero .product-primary');
    await click('a[href*="question=opinion"]');
    await click('[data-source=polis] .entry-action');
    await shown('#polis-question');
    assert.equal(await evaluate('location.pathname'), '/tr/cases/polis');
    await evaluate('document.querySelector(".vote-disagree").focus()');
    await key('Tab',9);
    await key('Enter',13);
    assert.ok(await evaluate('document.querySelector(".vote-readout").textContent.includes("37/315")'));
    await expandAll();
    await checkResponsive('Pol.is vote and evidence');
    const initial = await evaluate('document.querySelector("#polis-question").closest("header").innerText');
    assert.match(initial, /315/);
    assert.ok(await evaluate('!!document.querySelector("a[href*=compdemocracy]")'));
    await shot(active ? 'polis-votes-tr-390' : 'polis-disabled-tr-390', active ? '.vote-chart' : ai);
    if (!active) {
      await shown(ai + '[data-model-status="model_disabled"] button:disabled');
      assert.match(await evaluate(`document.querySelector('${ai}').innerText`), /Bu oturumda Qwen kapalı/);
      assert.equal(requests.filter(url => urlPath(url) === polisPath).length, 0);
      console.log('PASS J1 historical Pol.is and explicit no-model mode');
      return;
    }
    const output = await generation(polisPath, 'polis', 'tr');
    assert.deepEqual(output.evidence_package.facts.find(fact => fact.metric === 'polis_votes').values,
      {statement:92, agree:224, disagree:54, pass:37, responses:315});
    assert.deepEqual(output.evidence_package.fictional, false);
    assert.equal(await evaluate('document.querySelector("#polis-question").closest("header").innerText'), initial);
    const accepted = await evaluate('document.querySelector("[data-testid=ai-research-paragraph]").innerText');
    await expandAll();
    const firstCite = await evaluate(`document.querySelector('${ai} a[href^="#ai-evidence-"]').hash`);
    await click(ai + ' a[href^="#ai-evidence-"]');
    assert.ok(await evaluate(`location.hash === ${JSON.stringify(firstCite)} && !!document.getElementById(location.hash.slice(1))`));
    await shot('polis-qwen-tr-390', ai);
    for (const [kind, pattern] of [['timeout', /zaman sınır|süre sınır/], ['connection', /ulaşılamıyor/]]) {
      const watched = baseUrl + polisPath;
      if (kind === 'timeout') {
        interception = async event => {
          assert.equal(event.request.url, watched);
          await call('Fetch.fulfillRequest', {requestId:event.requestId,responseCode:504,
            responseHeaders:[{name:'Content-Type',value:'application/json'}],
            body:Buffer.from('{"code":"model_timeout"}').toString('base64')});
        };
        await call('Fetch.enable',{patterns:[{urlPattern:watched}]});
      } else await call('Network.setBlockedURLs',{urls:[watched]});
      await click(ai + ' button');
      await shown(ai + ' [role=alert]');
      assert.match(await evaluate(`document.querySelector('${ai} [role=alert]').innerText`), pattern);
      assert.equal(await evaluate('document.querySelector("[data-testid=ai-research-paragraph]").innerText'), accepted);
      assert.ok(await evaluate(`!document.querySelector('${ai} button').disabled && document.querySelector('${ai} button').innerText.includes("yeniden")`));
      if (kind === 'timeout') {await call('Fetch.disable'); interception = undefined;}
      else await call('Network.setBlockedURLs',{urls:[]});
    }
    const retried = await generation(polisPath, 'polis', 'tr');
    assert.equal(retried.package_id, output.package_id);
    console.log('PASS J1 historical totals and original V2 output survive timeout and connection fault; explicit retry works');
  }

  async function methods(locale, width, scale = 1) {
    await open('/' + locale + '/methods', width, scale);
    await shown('#historical-methods summary');
    await waitFor(() => evaluate('!!document.querySelector("[data-testid=document-count]") && !!document.querySelector("[data-testid=trend-data] .trend-plot")'), 'rendered demo responses before opening panels');
    await expandAll();
    assert.ok(await evaluate('document.querySelector(".trend-values[open] time") !== null'));
    const cohorts = await evaluate('Array.from(document.querySelectorAll("[name=cohort]"), field => field.value)');
    for (const cohort of cohorts) {
      const before = responses.length;
      const selector = `[name=cohort][value="${cohort}"]`;
      if (await evaluate(`!document.querySelector('${selector}').checked`)) {
        await click(selector);
        await waitFor(() => responses.slice(before).some(item => new URL(item.response.url).searchParams.get('cohort') === cohort && item.response.status === 200), 'cohort ' + cohort);
      }
      await waitFor(() => evaluate('document.querySelector("[data-testid=text-results]").getAttribute("aria-busy")==="false"'), 'completed cohort render');
      await shown('[data-testid=document-count]');
    }
    assert.ok(await evaluate('!/(?:Dashboard\\.|MISSING_MESSAGE|human\\.title|search\\.title)/.test(document.querySelector("main").innerText)'));
    await checkWidth(locale + ' open Methods ' + width);
    if (width === 320 || scale === 2) await shot(`methods-${locale}-${scale === 2 ? '200' : width}`, '#synthetic-demo');
    const summaryCount = await evaluate('document.querySelectorAll("main details[open]").length');
    assert.ok(summaryCount >= 10, 'open Methods coverage');
    console.log('PASS Methods ' + locale + ' ' + width + ' CSS px, DPR ' + scale + ', open sections ' + summaryCount);
  }

  async function civil(locale) {
    await open('/' + locale + '/catalog/civil', 390);
    await click('main a[href$="/cases/comments"]');
    await shown('#historic-comments-question');
    const sample = await evaluate('document.querySelector(".product-comments-grid").innerText');
    for (const value of [2,100,1,76]) assert.match(sample, new RegExp(`(^|\\D)${value}(\\D|$)`));
    await expandAll();
    await shown('#civil-ai-status');
    assert.ok(await evaluate('!document.querySelector("#ai-research-interpretation, #civil-ai-status button")'));
    await checkResponsive(locale + ' Civil');
    await shot('civil-' + locale + '-390', '.product-comments-grid');
    await click('main a[href$="#historical-methods"]');
    await shown('#historical-methods summary');
    await expandAll();
    assert.equal(await evaluate('document.querySelectorAll("[data-comparison-question][open]").length'), 2);
    assert.ok(await evaluate('document.querySelector("[id=historical-methods] table caption") !== null'));
    console.log('PASS J3 Civil ' + locale + ' distinct denominators, methods and unsupported AI');
  }

  async function simulate(example, records, locale) {
    await open('/' + locale + '/lab?preset=community', 390);
    await choose('#simulation-example', example);
    await click('#topic-research form button[type=submit]');
    await shown(records ? '.activity-chart' : '[data-testid=research-no-matches]');
    const location = await evaluate('location.pathname');
    assert.match(location, /\/results\/[a-f0-9]{32}$/);
    const result = await evaluate(`fetch('/api/research/runs/${location.split('/').at(-1)}').then(r=>r.json())`, true);
    assert.equal(result.result.data.records.length, records);
    assert.equal(result.evidence[0].scope.geography, 'UNKNOWN');
    assert.equal(result.evidence[0].fictional, true);
    if (!records) {
      assert.ok(await evaluate(`!document.querySelector('${ai}, .activity-chart')`));
    } else {
      await expandAll('#workspace-results');
      await click('.activity-chart button:nth-child(2)');
      assert.ok(await evaluate('document.querySelector(".activity-chart button:nth-child(2)").getAttribute("aria-pressed")==="true"'));
      assert.equal(result.result.data.discussion_analysis.topics_status, records === 6 ? 'insufficient_texts' : 'nmf_only');
      assert.equal(Boolean(result.result.data.discussion_analysis.topics?.methods.nmf), records === 16);
      await checkWidth(locale + ' fictional discussion');
      if (records === 16) await shot('lab-discussion-' + locale + '-390', '#topic-timeline-heading');
    }
    console.log('PASS fictional discussion ' + records + ' records · ' + locale);
    return {location, result};
  }
  async function localTools(locale) {
    await open('/' + locale + '/lab#local-text-analysis', 320);
    await click('#local-text-analysis > summary');
    await waitFor(() => evaluate('document.querySelector("#local-text-analysis form [role=status]").textContent.match(/MiniLM.*(?:unavailable|kullanılamıyor)/)'), 'unavailable MiniLM status');
    assert.ok(await evaluate('document.querySelector("#local-text-analysis option[value=minilm]").disabled'));
    await choose('#local-text-analysis select:first-of-type', 'career');
    await click('#local-text-analysis button[type=submit]');
    await shown('.local-analysis-results');
    assert.match(await evaluate('document.querySelector(".local-analysis-results").innerText'), /TF-IDF \+ NMF/);
    await checkWidth(locale + ' NMF tool');
    await shot('local-nmf-' + locale + '-320', '.local-analysis-results');
    console.log('PASS lab local NMF with MiniLM preflight ' + locale);
  }

  if (mode === 'ready') {
    await checkPolis(true);
    const fixture = await simulate('mixed',16,'en');
    const endpoint = '/api/research/runs/' + fixture.result.id + '/interpretation';
    const output = await generation(endpoint, 'lemmy_fixture', 'en');
    assert.equal(output.package_id, fixture.result.evidence[0].package_id);
    assert.equal(output.result.scope.analyzed_documents, 16);
    await shot('lab-qwen-en-390', ai);
  } else {
    await checkPolis(false);
    for (const locale of ['tr','en']) {
      const paths = ['', '/research', '/research?question=opinion', '/research?question=interest', '/research?question=text',
        '/research?preset=explore', '/research?preset=trends', '/catalog', '/catalog?view=cases', '/catalog/polis', '/catalog/civil',
        '/catalog/explore', '/catalog/trends', '/catalog/simulation', '/catalog/lemmy', '/catalog/bluesky', '/catalog/wikimedia',
        '/cases/polis', '/cases/comments', '/lab', '/results'];
      for (const path of paths) {
        await open('/' + locale + path, 390);
        await expandAll();
        await checkResponsive(locale + path + ' expanded');
        assert.equal(await evaluate('document.documentElement.lang'), locale);
      }
      console.log('PASS route interaction matrix ' + locale + ' · ' + paths.length + ' routes');
      for (const [width, scale] of [[320,1],[390,1],[1440,1],[720,2]]) await methods(locale,width,scale);
      await civil(locale);
      await localTools(locale);
    }
    const empty = await simulate('empty',0,'tr');
    const posts = await simulate('posts',6,'en');
    await simulate('mixed',16,'tr');
    await open(empty.location, 320);
    await shown('[data-testid=research-no-matches]');
    await open(posts.location, 1440);
    await shown('.activity-chart');
    console.log('PASS laboratory history preserves separate 0/6/16-record results');
  }

  if (productionUrl) {
    for (const locale of ['tr','en']) {
      await open('/' + locale + '/methods',320,1,productionUrl);
      await expandAll();
      assert.ok(await evaluate('!document.querySelector("#synthetic-demo, #local-text-analysis")'));
      await open('/' + locale + '/cases/polis',390,1,productionUrl);
      assert.ok(await evaluate('!!document.querySelector(".vote-chart") && !document.querySelector("#ai-research-interpretation")'));
    }
    for (const endpoint of ['/api/research/cases/polis','/api/research/capabilities','/api/research/runs','/api/research-interpretation/status','/api/demo/search-interest']) {
      assert.equal((await fetch(productionUrl + endpoint)).status, 404, endpoint);
    }
    console.log('PASS production read-only views and private endpoints');
  }
  const unexpected = browserErrors.filter(text => !/^Failed to load resource: (?:the server responded with a status of 504|net::ERR_BLOCKED_BY_CLIENT)/.test(text));
  assert.deepEqual(unexpected, []);
  assert.ok(requests.every(url => !/^https?:/.test(url) || new URL(url).hostname === '127.0.0.1'));
  assert.ok(responses.every(entry => entry.response.status < 400 || (mode === 'ready' && entry.response.status === 504 && urlPath(entry.response.url) === polisPath)),
    responses.filter(entry => entry.response.status >= 400).map(entry => `${entry.response.status} ${urlPath(entry.response.url)}`).join(', '));
  console.log('PASS zero unexpected browser console, runtime, HTTP and outbound provider errors');
  await call('Browser.close').catch(()=>{});
} finally {
  websocket?.close();
  if (child.exitCode === null) child.kill();
  await delay(2400);
  const checked = realpathSync(profile);
  assert.match(relative(tempRoot, checked), /^hissiyat-b3-[A-Za-z0-9]+$/);
  rmSync(checked, {recursive:true, force:true, maxRetries:12, retryDelay:150});
}
