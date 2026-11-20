// Opt-in real local-model acceptance with fictional and previously authorized inputs.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {existsSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, relative} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';

const baseUrl = process.env.FRONTEND_BASE_URL ?? 'http://127.0.0.1:3084';
const productionUrl = process.env.FRONTEND_PRODUCTION_URL;
for (const url of [baseUrl, productionUrl].filter(Boolean)) {
  const parsed = new URL(url);
  assert.equal(parsed.hostname, '127.0.0.1');
  assert.equal(parsed.protocol, 'http:');
}
const executable = join(process.env.ProgramFiles, 'Google/Chrome/Application/chrome.exe');
assert.ok(existsSync(executable));
const tempRoot = realpathSync(tmpdir());
const profile = mkdtempSync(join(tempRoot, 'hissiyat-local-ai-'));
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
  async function expectUnsupported(selector, language) {
    const button = JSON.stringify(selector + ' button');
    const alert = JSON.stringify(selector + ' [role=alert]');
    const labels = JSON.parse(readFileSync(new URL(`../messages/${language}.json`, import.meta.url), 'utf8'));
    const message = labels.TopicResearch.ai.errors.interpretation_not_supported;
    await waitFor(() => evaluate(`(()=>{const el=document.querySelector(${button});return el&&Object.keys(el).some(key=>key.startsWith('__reactProps$')&&typeof el[key].onClick==='function');})()`), 'hydrated unsupported AI action');
    const before = responses.length;
    await evaluate(`document.querySelector(${button}).click()`);
    await waitFor(() => evaluate(`document.querySelector(${alert})?.textContent===${JSON.stringify(message)}`), 'localized unsupported interpretation');
    const inference = responses.slice(before).filter(entry => new URL(entry.response.url).pathname === '/api/research-interpretation');
    assert.equal(inference.length, 1);
    assert.equal(inference[0].response.status, 422);
    assert.deepEqual(JSON.parse((await call('Network.getResponseBody', {requestId: inference[0].requestId})).body),
      {code: 'interpretation_not_supported'});
    assert.equal(await evaluate(`!!document.querySelector(${JSON.stringify(selector + ' [data-testid=ai-generated-result]')})`), false);
    assert.equal(await evaluate(`document.querySelector(${button}).disabled`), true);
    const evidence = JSON.stringify(selector + ' details summary');
    await evaluate(`document.querySelector(${evidence}).click()`);
    assert.ok(await evaluate(`!!document.querySelector(${JSON.stringify(selector + ' details[open] ol li')})`));
    console.log(`PASS unsupported interpretation (${language}) preserves inspectable evidence`);
  }
  if (process.env.HISSIYAT_ACCEPTANCE_WORKSPACE === '1') {
    const screens = process.env.HISSIYAT_ACCEPTANCE_SCREENSHOT_DIR;
    async function shot(name) {
      if (screens) writeFileSync(join(screens, name + '.png'), Buffer.from((await call('Page.captureScreenshot', {format: 'png'})).data, 'base64'));
    }
    async function open(path, width, target) {
      await call('Emulation.setDeviceMetricsOverride', {width, height: 940, deviceScaleFactor: 1, mobile: false});
      await call('Page.navigate', {url: baseUrl + path});
      await waitFor(() => evaluate(`location.pathname===${JSON.stringify(path.split('?')[0])} && !!document.querySelector(${JSON.stringify(target)})`), path);
      assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'));
    }
    async function generate(selector, language, source) {
      await waitFor(() => evaluate(`(()=>{const node=document.querySelector(${JSON.stringify(selector + ' button')});return node&&Object.keys(node).some(key=>key.startsWith('__reactProps$')&&typeof node[key].onClick==='function');})()`), 'hydrated AI action');
      await evaluate(`(() => {const details=document.querySelector(${JSON.stringify(selector)})?.closest('.result-ai'); if (details) details.open=true;})()`);
      const started = Date.now();
      await evaluate(`document.querySelector(${JSON.stringify(selector + ' button')}).click()`);
      await waitFor(() => evaluate(`document.querySelector(${JSON.stringify(selector)})?.getAttribute('aria-busy')==='true'`), 'visible local generation state');
      await waitFor(() => evaluate(`!!document.querySelector(${JSON.stringify(selector + ' [data-testid=ai-generated-result], ' + selector + ' [role=alert]')})`), 'validated Qwen output', 180000);
      const error = await evaluate(`document.querySelector(${JSON.stringify(selector + ' [role=alert]')})?.textContent`);
      assert.ok(!error, error);
      const inference = responses.filter(r => new URL(r.response.url).pathname === '/api/research-interpretation').at(-1);
      assert.equal(inference.response.status, 200);
      const data = JSON.parse((await call('Network.getResponseBody', {requestId: inference.requestId})).body);
      assert.equal(data.model, 'hissiyat-qwen3-1.7b');
      assert.equal(data.prompt_version, 'research_interpretation_v2');
      assert.equal(data.result.language, language);
      assert.equal(data.result.scope.source, source);
      assert.ok(data.result.findings.every(item => data.evidence_package.facts.some(fact => fact.id === item.evidence_id && fact.kind === item.kind)));
      assert.equal(await evaluate(`document.querySelector(${JSON.stringify(selector + ' [data-testid=ai-research-paragraph]')}).textContent`),
        data.result.answer.map(clause => clause.text).join(' '));
      assert.equal(await evaluate(`document.querySelector(${JSON.stringify(selector + ' details')}).open`), false);
      assert.ok(await evaluate(`(()=>{const cites=Array.from(document.querySelectorAll(${JSON.stringify(selector + ' details a[href^="#ai-evidence-"]')}));return cites.length>=3&&cites.every(a=>!!document.getElementById(a.hash.slice(1)));})()`));
      assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'));
      await evaluate(`document.querySelector(${JSON.stringify(selector + ' [data-testid=ai-generated-result]')}).scrollIntoView({block:'start'})`);
      console.log('PASS real Qwen ' + JSON.stringify({source, language, fictional: data.evidence_package.fictional,
        refs: [...new Set(data.result.answer.map(item => item.evidence_id))], seconds: Math.round((Date.now() - started) / 1000),
        words: data.result.answer.map(clause => clause.text).join(' ').split(/\s+/).length}));
      return data;
    }
    if (process.env.HISSIYAT_ACCEPTANCE_WORKSPACE_FALLBACK === '1') {
      await open('/tr?source=simulation', 430, '#topic-research form');
      await waitFor(() => evaluate('(()=>{const el=document.querySelector("#topic-research select");return el && el.value==="lemmy_fixture" && Object.keys(el).some(key=>key.startsWith("__reactProps$")&&typeof el[key].onChange==="function");})()'), 'hydrated source picker');
      await evaluate('(()=>{const el=document.querySelector("#topic-research select");el.value="bluesky";el.dispatchEvent(new Event("change",{bubbles:true}));})()');
      await evaluate('document.querySelector("#topic-research form").requestSubmit()');
      await waitFor(() => evaluate('!!document.querySelector("#topic-research [role=alert]")'), 'approval fallback');
      const alert = await evaluate('document.querySelector("#topic-research [role=alert]").textContent');
      assert.ok(alert.includes('canlı erişim açılmamış'), alert);
      assert.equal(await evaluate('document.querySelectorAll("#topic-research [role=alert] a").length'), 3);
      const research = responses.filter(r => new URL(r.response.url).pathname === '/api/topic-research').at(-1);
      assert.equal(research.response.status, 403);
      console.log('PASS unapproved source has three local alternatives and is blocked before contacting the provider');
      await open('/tr/cases/polis', 390, '#ai-research-interpretation button');
      await waitFor(() => evaluate('(()=>{const node=document.querySelector("#ai-research-interpretation button");return node&&Object.keys(node).some(key=>key.startsWith("__reactProps$")&&typeof node[key].onClick==="function");})()'), 'hydrated failure test action');
      await call('Network.setBlockedURLs', {urls: [baseUrl + '/api/research-interpretation']});
      await evaluate('document.querySelector("#ai-research-interpretation button").click()');
      await waitFor(() => evaluate('!!document.querySelector("#ai-research-interpretation [role=alert]")'), 'local connection error');
      const labels = JSON.parse(readFileSync(new URL('../messages/tr.json', import.meta.url), 'utf8'));
      assert.equal(await evaluate('document.querySelector("#ai-research-interpretation [role=alert]").textContent'), labels.TopicResearch.ai.errors.backend_unavailable);
      assert.equal(await evaluate('!!document.querySelector("[data-testid=ai-generated-result]")'), false);
      await call('Network.setBlockedURLs', {urls: []});
      console.log('PASS browser connection loss displays a localized error without an AI report');
    } else if (process.env.HISSIYAT_ACCEPTANCE_WORKSPACE_CSV_ONLY !== '1') {
      await open('/tr', 1365, '#product-title');
      assert.equal(await evaluate('document.documentElement.lang'), 'tr');
      assert.ok(await evaluate('Array.from(document.querySelectorAll(".product-hero a")).some(a=>a.getAttribute("href")==="#topic-research")'));
      assert.equal(await evaluate('document.querySelector("#civil-policy-comparison")===null'), true);
      await shot('hissiyat-workspace-tr');
      await open('/tr/cases/polis', 1365, '.vote-chart');
      assert.ok(await evaluate('document.querySelector("#polis-question").textContent.toLocaleLowerCase("tr").includes("zararlı kontrolü")'));
      await waitFor(() => evaluate('(()=>{const node=document.querySelector(".vote-track button.vote-disagree");return node&&Object.keys(node).some(key=>key.startsWith("__reactProps$")&&typeof node[key].onClick==="function");})()'), 'vote controls');
      await evaluate('document.querySelector(".vote-track button.vote-disagree").click()');
      await waitFor(() => evaluate('document.querySelector(".vote-readout").textContent.includes("54/315")'), 'vote denominator');
      await shot('hissiyat-polis-tr');
      const polis = await generate('#ai-research-interpretation', 'tr', 'polis');
      assert.deepEqual(polis.evidence_package.facts.find(fact => fact.metric === 'polis_votes').values,
        {statement: 92, agree: 224, disagree: 54, pass: 37, responses: 315});
      assert.equal(polis.evidence_package.facts.find(fact => fact.metric === 'polis_coverage').values.selected, 1);
      await shot('hissiyat-results-polis-tr');

      if (process.env.HISSIYAT_ACCEPTANCE_WORKSPACE_POLIS_ONLY !== '1') {
        await open('/en/cases/comments', 1365, '.product-comments-grid');
        assert.ok(await evaluate('document.querySelector(".product-comments-grid").textContent.includes("2 of 100 comments")'));
        assert.ok(await evaluate('document.querySelector(".product-comments-grid").textContent.includes("1 of 76 comments")'));
        await expectUnsupported('#case-ai-wages', 'en');
        assert.ok(await evaluate('document.querySelector(".product-comments-grid").textContent.includes("2 of 100 comments")'));
        assert.ok(await evaluate(`!!document.querySelector('a[href$="#historical-methods"]')`));
        await open('/tr/cases/comments', 390, '.product-comments-grid');
        await expectUnsupported('#case-ai-wages', 'tr');
        await open('/en/methods', 430, '#historical-methods');
        assert.equal(await evaluate('document.querySelector("#historical-methods").open'), false);
        await open('/en?source=simulation', 390, '#topic-research form');
        await waitFor(() => evaluate('(()=>{const el=document.querySelector("#topic-research select");return el && el.value==="lemmy_fixture" && Object.keys(el).some(key=>key.startsWith("__reactProps$")&&typeof el[key].onChange==="function");})()'), 'hydrated simulation');
        await evaluate('document.querySelector("input[name=research-mode][value=event]").click()');
        await evaluate('document.querySelector("#topic-research button[type=submit]").click()');
        await waitFor(() => evaluate('!!document.querySelector(".activity-chart button")'), 'simulation timeline');
        assert.ok(await evaluate('document.querySelector("#workspace-results").textContent.includes("Synthetic demonstration")'));
        await evaluate('document.querySelectorAll(".activity-chart button")[1].click()');
        assert.equal(await evaluate('document.querySelectorAll(".activity-chart button")[1].getAttribute("aria-pressed")'), 'true');
        const sim = await generate('#ai-research-interpretation', 'en', 'lemmy_fixture');
        assert.equal(sim.result.scope.mode, 'event');
        assert.equal(sim.result.scope.analyzed_documents, 16);
        assert.equal(sim.evidence_package.fictional, true);
        assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'));
        await shot('hissiyat-results-simulation-en-mobile');

        await open('/tr?source=simulation', 390, '#topic-research form');
        await waitFor(() => evaluate('(()=>{const el=document.querySelector("#topic-research input[type=text]");return el&&Object.keys(el).some(key=>key.startsWith("__reactProps$")&&typeof el[key].onChange==="function");})()'), 'hydrated query');
        await evaluate('(()=>{const el=document.querySelector("#topic-research input[type=text]");Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,"yapay zeka");el.dispatchEvent(new Event("input",{bubbles:true}));})()');
        const before = requests.filter(url => new URL(url).pathname === '/api/research-interpretation').length;
        await evaluate('document.querySelector("#topic-research button[type=submit]").click()');
        await waitFor(() => evaluate('!!document.querySelector("[data-testid=research-no-matches]")'), 'no matching evidence');
        assert.ok(await evaluate('document.querySelector("[data-testid=research-no-matches]").textContent.includes("yapay zeka")'));
        assert.ok(await evaluate('!document.querySelector("#ai-research-interpretation, .activity-chart, [data-testid=research-counts]")'));
        assert.equal(requests.filter(url => new URL(url).pathname === '/api/research-interpretation').length, before);
        await shot('hissiyat-results-no-match-tr-mobile');
        await evaluate('document.querySelector("[data-testid=research-no-matches] button").click()');
        await waitFor(() => evaluate('document.querySelector("#topic-research input[type=text]").value==="community services"'), 'supported example restored');
        console.log('PASS "yapay zeka" yields no model request, no chart and a working simulation reset');
      }
    }

    const csvPath = process.env.HISSIYAT_ACCEPTANCE_CSV_PATH;
    if (csvPath || process.env.HISSIYAT_ACCEPTANCE_FICTIONAL_CSV === '1') {
      const supplied = Boolean(csvPath);
      const filePath = supplied ? csvPath : realpathSync(new URL('./fixtures/fictional-trends-turkish.csv', import.meta.url));
      assert.ok(existsSync(filePath));
      await open('/tr?source=trends', 1365, '#topic-research input[type=file]');
      await waitFor(() => evaluate('(()=>{const el=document.querySelector("#topic-research input[type=file]");return !!el&&Object.keys(el).some(key=>key.startsWith("__reactProps$")&&typeof el[key].onChange==="function");})()'), 'CSV file picker');
      if (!supplied) {
        const link = 'https://trends.google.com/trends/explore?date=2025-01-05%202025-02-16&geo=TR&q=kurgusal%20ara%C5%9Ft%C4%B1rma';
        await evaluate(`(()=>{const el=document.querySelector('#topic-research input[type=url]');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,${JSON.stringify(link)});el.dispatchEvent(new Event('input',{bubbles:true}));})()`);
      }
      const doc = await call('DOM.getDocument');
      const file = await call('DOM.querySelector', {nodeId: doc.root.nodeId, selector: '#topic-research input[type=file]'});
      await call('DOM.setFileInputFiles', {nodeId: file.nodeId, files: [filePath]});
      await waitFor(() => evaluate('document.querySelector("#topic-research input[type=file]").files.length===1'), 'selected CSV');
      await evaluate('requestAnimationFrame(()=>{const check=document.querySelector("#topic-research input[type=checkbox]");if(!check.checked)check.click()})');
      await waitFor(() => evaluate('document.querySelector("#topic-research form").checkValidity()'), 'valid import form');
      await evaluate('document.querySelector("#topic-research form").requestSubmit()');
      const csvState = await waitFor(() => evaluate(`(() => {
        if (document.querySelector('.trend-plot svg') && document.querySelector('#trends-import-result')) return 'chart';
        const error = document.querySelector('#topic-research [role=status] [class*=feedback]');
        return error && !document.querySelector('#topic-research button[type=submit]').disabled ? 'import_error' : null;
      })()`), 'actual Explore chart');
      assert.equal(csvState, 'chart');
      assert.ok(await evaluate(`document.querySelector('#trends-import-result').closest('header').textContent.includes(${JSON.stringify(supplied ? 'yapay zeka' : 'kurgusal araştırma')})`));
      assert.ok(await evaluate('document.querySelector("#trends-interpretation").textContent.includes("veri boşlukları")'));
      if (supplied) assert.ok(await evaluate('document.querySelector("#trends-import-result").closest("header").textContent.includes("8 Eyl")'));
      await evaluate('document.querySelector("#trends-import-chart").scrollIntoView({block:"start"})');
      await shot('hissiyat-results-trends-chart-tr');
      const csv = await generate('#csv-ai-TR', 'tr', 'google_trends_csv');
      assert.equal(csv.result.scope.geography, 'TR');
      assert.equal(csv.result.scope.start_date, supplied ? '2026-09-01' : '2025-01-05');
      assert.equal(csv.result.scope.end_date, supplied ? '2026-10-31' : '2025-02-16');
      assert.equal(csv.evidence_package.facts.find(fact => fact.metric === 'csv_coverage').values.observations, supplied ? 61 : 5);
      await shot('hissiyat-results-trends-ai-tr');
    }
  } else if (process.env.HISSIYAT_ACCEPTANCE_POLIS === '1') {
    // Real acceptance uses an already authorized, hash-verified local directory.
    const real = process.env.HISSIYAT_ACCEPTANCE_POLIS_REAL === '1';
    const scenarios = real ? [['tr', 'topic', false]] : [['tr', 'topic', false], ['en', 'event', false], ['en', 'event', true]];
    for (const [language, mode, insufficient] of scenarios) {
      await call('Emulation.setDeviceMetricsOverride', {width: language === 'tr' ? 430 : 1365, height: 900, deviceScaleFactor: 1, mobile: false});
      await call('Page.navigate', {url: baseUrl + '/' + language});
      await waitFor(() => evaluate('(()=>{const el=document.querySelector("#topic-research select");return el && Object.keys(el).some(key=>key.startsWith("__reactProps$") && typeof el[key].onChange==="function");})()'), 'hydrated source');
      await evaluate(`(()=>{const el=document.querySelector("#topic-research select");Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,"value").set.call(el,${JSON.stringify(real ? 'polis' : 'polis_fixture')});el.dispatchEvent(new Event("change",{bubbles:true}));})()`);
      await waitFor(() => evaluate(`document.querySelector("#topic-research input[type=text]").value===${JSON.stringify(real ? 'pest control' : 'public gardens')}`), 'Polis scope');
      if (mode === 'event') await evaluate('document.querySelector("input[name=research-mode][value=event]").click()');
      if (insufficient) await evaluate('(()=>{const el=document.querySelector("#topic-research input[type=text]");Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,"unmatched statements");el.dispatchEvent(new Event("input",{bubbles:true}));})()');
      await evaluate('document.querySelector("#topic-research button[type=submit]").click()');
      await waitFor(() => evaluate('!!document.querySelector("#polis-results-heading")'), 'Polis results');
      const labels = JSON.parse(readFileSync(new URL(`../messages/${language}.json`, import.meta.url), 'utf8'));
      const query = real ? 'pest control' : insufficient ? 'unmatched statements' : 'public gardens';
      assert.equal(await evaluate('document.querySelector("#polis-results-heading").textContent'), labels.ResultPresentation.polisQuestionOther.replace('{query}', query));
      assert.ok(await evaluate(`document.querySelector("#polis-results-heading").closest("section").textContent.includes(${JSON.stringify(labels.TopicResearch.opinion.denominators)})`));
      const research = responses.filter(r => new URL(r.response.url).pathname === '/api/topic-research').at(-1);
      assert.equal(research.response.status, 200);
      const result = JSON.parse((await call('Network.getResponseBody', {requestId: research.requestId})).body);
      assert.equal(result.scope.mode, mode);
      if (!real) assert.equal(result.polis_document.respondents, insufficient ? 0 : 7);
      assert.equal(result.polis_document.fictional, !real);
      assert.equal(result.evidence_package.scope.geography, 'UNKNOWN');
      assert.ok(result.polis_document.selected.every(row => !JSON.stringify(result.evidence_package).includes(row.text)));
      if (real) {
        assert.deepEqual(result.polis_document.selected.map(row => row.id), [91, 92]);
        assert.equal(await evaluate('document.querySelector("#polis-results-heading").closest("section").querySelectorAll("blockquote").length'), result.polis_document.selected.length);
        const attribution = await evaluate('Array.from(document.querySelector("#polis-results-heading").closest("section").querySelectorAll("a"), link => link.getAttribute("href"))');
        assert.ok(attribution.includes('https://creativecommons.org/licenses/by/4.0/'));
        assert.ok(attribution.includes('https://compdemocracy.org/case-studies/2019-scoop-hivemind-biodiversity'));
      }
      if (insufficient) {
        assert.equal(await evaluate('!!document.querySelector("#workspace-results #ai-research-interpretation button, #workspace-results .vote-chart")'), false);
        console.log('PASS empty Pol.is scope omits the chart and interpretation action');
        continue;
      }
      if (!real) {
        await expectUnsupported('#ai-research-interpretation', language);
        continue;
      }
      const started = Date.now();
      await evaluate('document.querySelector("#ai-research-interpretation button").click()');
      await waitFor(() => evaluate('!!document.querySelector("#ai-research-interpretation [data-testid=ai-generated-result], #ai-research-interpretation [role=alert]")'), 'local Polis interpretation', 180000);
      const alert = await evaluate('document.querySelector("#ai-research-interpretation [role=alert]")?.textContent');
      assert.ok(!alert, alert);
      const inference = responses.filter(r => new URL(r.response.url).pathname === '/api/research-interpretation').at(-1);
      assert.equal(inference.response.status, 200);
      const report = JSON.parse((await call('Network.getResponseBody', {requestId: inference.requestId})).body);
      assert.equal(report.model, 'hissiyat-qwen3-1.7b');
      assert.equal(report.prompt_version, 'research_interpretation_v2');
      assert.equal(report.result.language, language);
      assert.equal(report.package_id, result.evidence_package.package_id);
      assert.equal(report.result.status, 'exploratory');
      assert.ok(report.result.findings.every(finding => result.evidence_package.facts.some(fact =>
        fact.id === finding.evidence_id && fact.metric === (insufficient ? 'polis_limits' : 'polis_votes'))));
      if (real) {
        const cited = report.result.findings.map(finding => result.evidence_package.facts.find(fact => fact.id === finding.evidence_id));
        assert.equal(cited.length, result.polis_document.selected.filter(row => row.counts).length);
        console.log('PASS ' + JSON.stringify({examined: result.polis_document.examined, eligible: result.polis_document.eligible,
          respondents: result.polis_document.respondents, votes: cited.map(fact => fact.values),
          withheld: result.polis_document.selected.filter(row => !row.counts).map(row => row.id)}));
      }
      assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'));
      assert.ok(!await evaluate('document.body.textContent.includes("MISSING_MESSAGE")'));
      console.log('PASS ' + JSON.stringify({language, mode, fictional: !real, model: report.model,
        status: report.result.status, seconds: Math.round((Date.now() - started) / 1000)}));
    }
  } else if (process.env.HISSIYAT_ACCEPTANCE_DISCUSSION === '1') {
    for (const [language, mode] of [['tr', 'topic'], ['en', 'event']]) {
      if (process.env.HISSIYAT_ACCEPTANCE_LANGUAGE && process.env.HISSIYAT_ACCEPTANCE_LANGUAGE !== language) continue;
      const width = language === 'tr' ? 430 : 1365;
      await call('Emulation.setDeviceMetricsOverride', {width, height: 900, deviceScaleFactor: 1, mobile: false});
      await call('Page.navigate', {url: baseUrl + '/' + language});
      await waitFor(() => evaluate('(()=>{const el=document.querySelector("#topic-research select");return el && Object.keys(el).some(key=>key.startsWith("__reactProps$") && typeof el[key].onChange==="function");})()'), 'hydrated source');
      await evaluate('(()=>{const el=document.querySelector("#topic-research select");Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,"value").set.call(el,"lemmy_fixture");el.dispatchEvent(new Event("change",{bubbles:true}));})()');
      await waitFor(() => evaluate('document.querySelector("#topic-research input[type=text]").value==="community services"'), 'fixture scope');
      if (mode === 'event') await evaluate('document.querySelector("input[name=research-mode][value=event]").click()');
      await evaluate('document.querySelector("#topic-research button[type=submit]").click()');
      await waitFor(() => evaluate('!!document.querySelector("#ai-research-interpretation button")'), 'fictional discussion evidence');
      const research = responses.filter(r => new URL(r.response.url).pathname === '/api/topic-research').at(-1);
      assert.equal(research.response.status, 200);
      const result = JSON.parse((await call('Network.getResponseBody', {requestId: research.requestId})).body);
      assert.equal(result.scope.mode, mode);
      assert.equal(result.scope.source, 'lemmy_fixture');
      assert.ok(result.records.some(record => record.kind === 'post'));
      assert.ok(result.records.some(record => record.kind === 'comment' && record.thread_reference));
      assert.ok(result.records.every(record => !('text' in record) && record.reference.startsWith('https://discussion.example.invalid/')));
      assert.equal(result.evidence_package.fictional, true);
      assert.equal(result.evidence_package.scope.geography, 'UNKNOWN');
      assert.equal(result.evidence_package.scope.analyzed_documents, 16);
      const labels = JSON.parse(readFileSync(new URL(`../messages/${language}.json`, import.meta.url), 'utf8')).TopicResearch;
      const counts = await evaluate('Array.from(document.querySelectorAll("[data-testid=research-counts] > div"), el => [el.querySelector("dt").textContent, el.querySelector("dd").textContent])');
      for (const [label, count] of [[labels.retrieved, 16], [labels.accepted, 16], [labels.analyzedDocuments, 16],
        [labels.posts, 6], [labels.comments, 10], [labels.unknownGeography, 16]]) {
        assert.equal(Object.fromEntries(counts)[label], String(count));
      }
      assert.equal(await evaluate('document.querySelector("#interpretation-heading").textContent'), labels.interpretation);
      assert.ok(await evaluate(`document.querySelector("#topic-results-heading").closest("section").textContent.includes(${JSON.stringify(labels.discussionCountBasis)})`));
      assert.ok(await evaluate(`document.querySelector("#discussion-signals-heading").parentElement.textContent.includes(${JSON.stringify(labels.signals.reported)})`));
      assert.ok(await evaluate(`document.querySelector("#discussion-signals-heading").parentElement.textContent.includes(${JSON.stringify(labels.expressionMethod)})`));
      assert.equal(await evaluate('document.querySelector("#topic-explorer-heading").parentElement.querySelector("a")===null'), true);
      const started = Date.now();
      await evaluate('document.querySelector("#ai-research-interpretation button").click()');
      await waitFor(() => evaluate('!!document.querySelector("#ai-research-interpretation [data-testid=ai-generated-result], #ai-research-interpretation [role=alert]")'), 'local model result', 180000);
      const alert = await evaluate('document.querySelector("#ai-research-interpretation [role=alert]")?.textContent');
      assert.ok(!alert, alert);
      const inference = responses.filter(r => new URL(r.response.url).pathname === '/api/research-interpretation').at(-1);
      assert.equal(inference.response.status, 200);
      const report = JSON.parse((await call('Network.getResponseBody', {requestId: inference.requestId})).body);
      assert.equal(report.model, 'hissiyat-qwen3-1.7b');
      assert.equal(report.result.language, language);
      assert.equal(report.package_id, result.evidence_package.package_id);
      for (const label of [labels.ai.exploratory, labels.ai.findings, labels.ai.verification]) {
        assert.ok(await evaluate(`document.querySelector("#ai-research-interpretation").textContent.includes(${JSON.stringify(label)})`));
      }
      assert.ok(report.result.findings.every(finding => result.evidence_package.facts.some(fact =>
        fact.id === finding.evidence_id && fact.kind === finding.kind && fact.metric === 'expression')));
      assert.ok(await evaluate('Array.from(document.querySelectorAll("#ai-research-interpretation [data-testid=ai-generated-result] a")).every(a=>!!document.getElementById(a.hash.slice(1)))'));
      assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'));
      assert.ok(!await evaluate('document.body.textContent.includes("MISSING_MESSAGE")'));
      console.log('PASS ' + JSON.stringify({language, mode, fictional: true, documents: 16,
        seconds: Math.round((Date.now() - started) / 1000), findings: report.result.findings}));
    }
  } else if (process.env.HISSIYAT_ACCEPTANCE_CSV_PATH) {
    // The owner explicitly selects this existing file. No directory enumeration.
    const csvPath = process.env.HISSIYAT_ACCEPTANCE_CSV_PATH;
    const exploreUrl = process.env.HISSIYAT_ACCEPTANCE_EXPLORE_URL;
    assert.ok(csvPath && existsSync(csvPath) && exploreUrl);
    const inputValue = async (selector, value) => evaluate('(()=>{const el=document.querySelector('+JSON.stringify(selector)+');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,'+JSON.stringify(value)+');el.dispatchEvent(new Event("input",{bubbles:true}));})()');
    const navigate = async language => {
      const messages=JSON.parse(readFileSync('messages/'+language+'.json','utf8')).TopicResearch;
      await call('Emulation.setDeviceMetricsOverride',{width:language==='tr'?430:1365,height:900,deviceScaleFactor:1,mobile:false});
      await call('Page.navigate',{url:baseUrl+'/'+language});
      try {await waitFor(()=>evaluate('(()=>{const el=Array.from(document.querySelectorAll("#topic-research button")).find(el=>el.textContent==='+JSON.stringify(messages.discussionExample)+');return el && Object.keys(el).some(key=>key.startsWith("__reactProps$") && typeof el[key].onClick==="function");})()'),'hydrated research');}
      catch(error){console.log('PAGE_DIAGNOSTIC',browserErrors.slice(0,6),await evaluate('({title:document.title,fieldset:!!document.querySelector("#topic-research fieldset")})'));throw error;}
      return messages;
    };
    const generate = async (selector,label,language) => {
      const started=Date.now();
      await evaluate('document.querySelector('+JSON.stringify(selector+' button')+').click()');
      await waitFor(()=>evaluate('!!document.querySelector('+JSON.stringify(selector+' [data-testid=ai-generated-result]')+') || !!document.querySelector('+JSON.stringify(selector+' [role=alert]')+')'),'real report',180000);
      const error=await evaluate('document.querySelector('+JSON.stringify(selector+' [role=alert]')+')?.textContent');
      assert.ok(!error,error);
      const inference=responses.filter(r=>new URL(r.response.url).pathname==='/api/research-interpretation').at(-1);
      assert.equal(inference.response.status,200);
      const data=JSON.parse((await call('Network.getResponseBody',{requestId:inference.requestId})).body);
      assert.equal(data.model,'hissiyat-qwen3-1.7b');assert.equal(data.result.language,language);
      assert.ok(data.result.findings.every(f=>data.evidence_package.facts.some(e=>e.id===f.evidence_id && e.kind===f.kind)));
      assert.ok(await evaluate('Array.from(document.querySelectorAll('+JSON.stringify(selector+' [data-testid=ai-generated-result] a')+')).every(a=>!!document.getElementById(a.hash.slice(1)))'));
      assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'));
      assert.ok(!await evaluate('document.body.textContent.includes("MISSING_MESSAGE")'));
      console.log('PASS '+JSON.stringify({label,language,seconds:Math.round((Date.now()-started)/1000),status:data.result.status,source:data.result.scope.source,
        overview:data.result.overview,findings:data.result.findings,uncertainties:data.result.uncertainties,questions:data.result.questions}));
      return data;
    };
    if (process.env.HISSIYAT_ACCEPTANCE_SKIP_CSV !== '1') {
    await navigate('tr');
    await evaluate('(()=>{const el=document.querySelector("#topic-research select");Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,"value").set.call(el,"google_trends_csv");el.dispatchEvent(new Event("change",{bubbles:true}));})()');
    try {await waitFor(()=>evaluate('!!document.querySelector("#topic-research input[type=file]")'),'file controls');}
    catch(error) {console.log('CONTROL_STATE',await evaluate('Array.from(document.querySelectorAll("#topic-research select")).map(el=>({value:el.value,options:Array.from(el.options).map(x=>x.value)}))'),browserErrors.slice(0,4));throw error;}
    await inputValue('#topic-research input[type=url]',exploreUrl);
    const doc=await call('DOM.getDocument');
    const file=await call('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'#topic-research input[type=file]'});
    await call('DOM.setFileInputFiles',{nodeId:file.nodeId,files:[csvPath]});
    await evaluate('document.querySelector("#topic-research input[type=checkbox]").click()');
    await evaluate('document.querySelector("#topic-research button[type=submit]").click()');
    await waitFor(()=>evaluate('!!document.querySelector("#csv-ai-TR button")'),'CSV analysis');
    const csv=await generate('#csv-ai-TR','owner Explore CSV','tr');
    assert.equal(csv.evidence_package.fictional,false);assert.equal(csv.result.scope.geography,'TR');
    assert.equal(csv.result.scope.start_date,'2026-09-01');assert.equal(csv.result.scope.end_date,'2026-10-31');
    assert.equal(csv.evidence_package.facts.find(f=>f.metric==='csv_coverage').values.observations,61);
    }
    for(const [question,language] of (process.env.HISSIYAT_ACCEPTANCE_HISTORICAL_TR==='1' ? [['wages','tr']] : [['wages','en'],['job_opportunities','en']])){
      await call('Page.navigate', {url: baseUrl + '/' + language + '/cases/comments'});
      await waitFor(() => evaluate('!!document.querySelector('+JSON.stringify('#case-ai-'+question+' button')+')'), 'historical case AI');
      await expectUnsupported('#case-ai-'+question, language);
    }
    if(process.env.HISSIYAT_ACCEPTANCE_HISTORICAL_TR!=='1') {
    const messages=await navigate('en');
    await evaluate('Array.from(document.querySelectorAll("#topic-research button")).find(el=>el.textContent==='+JSON.stringify(messages.discussionExample)+').click()');
    await waitFor(()=>evaluate('document.querySelector("#topic-research input[type=text]").value==="community services"'),'fictional controls');
    await inputValue('#topic-research input[type=text]','printing');
    await evaluate('document.querySelector("#topic-research button[type=submit]").click()');
    await waitFor(()=>evaluate('!!document.querySelector("#ai-research-interpretation button")'),'insufficient sample');
    await expectUnsupported('#ai-research-interpretation', 'en');
    }
  } else {
  for (const [language, query, expected, status] of [['tr', 'community services', 16, 'exploratory'], ['en', 'printing', 2, 'insufficient']]) {
    const messages = JSON.parse(readFileSync('messages/' + language + '.json', 'utf8')).TopicResearch;
    await call('Emulation.setDeviceMetricsOverride', {width: language === 'tr' ? 430 : 1365, height: 900, deviceScaleFactor: 1, mobile: false});
    await call('Page.navigate', {url: baseUrl + '/' + language});
    await waitFor(() => evaluate('(()=>{const button=Array.from(document.querySelectorAll("#topic-research button")).find(el=>el.textContent===' +
      JSON.stringify(messages.discussionExample) + ');return button && Object.keys(button).some(key=>key.startsWith("__reactProps$") && typeof button[key].onClick==="function");})()'), 'hydrated controls');
    await evaluate('Array.from(document.querySelectorAll("#topic-research button")).find(el=>el.textContent===' + JSON.stringify(messages.discussionExample) + ').click()');
    await waitFor(() => evaluate('document.querySelector("#topic-research input[type=text]").value==="community services"'), 'fictional scope');
    if (query === 'printing') {
      await evaluate('(()=>{const el=document.querySelector("#topic-research input[type=text]");Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,"printing");el.dispatchEvent(new Event("input",{bubbles:true}));})()');
      await evaluate('document.querySelector("input[name=research-mode][value=event]").click()');
    }
    await evaluate('document.querySelector("#topic-research button[type=submit]").click()');
    await waitFor(() => evaluate('!!document.querySelector("#ai-research-interpretation button")'), 'computed evidence');
    const research = responses.filter(entry => new URL(entry.response.url).pathname === '/api/topic-research').at(-1);
    assert.equal(research.response.status, 200);
    const body = await call('Network.getResponseBody', {requestId: research.requestId});
    const evidence = JSON.parse(body.body).evidence_package;
    assert.equal(evidence.scope.analyzed_documents, expected);
    assert.equal(evidence.fictional, true);
    assert.equal(evidence.status, status);
    assert.equal(evidence.scope.source, 'fictional');
    await expectUnsupported('#ai-research-interpretation', language);
  }
  }
  if (productionUrl) {
    const reply = await fetch(productionUrl + '/api/research-interpretation', {method: 'POST',
      headers: {'Content-Type': 'application/json', Origin: productionUrl}, body: JSON.stringify({package_id: 'a'.repeat(32), language: 'en'})});
    assert.equal(reply.status, 404);
    await call('Page.navigate', {url: productionUrl + '/tr'});
    await waitFor(() => evaluate('!!document.querySelector("#topic-research fieldset")'), 'production controls');
    assert.equal(await evaluate('document.querySelector("#topic-research fieldset").disabled'), true);
    assert.equal(await evaluate('document.querySelector("#ai-research-interpretation")===null'), true);
    console.log('PASS production inference and UI gates');
  }
  assert.ok(requests.every(url => !/^https?:/.test(url) || url.startsWith('http://127.0.0.1:')));
  console.log('PASS browser requests stayed on loopback');
  await call('Browser.close').catch(() => {});
} finally {
  websocket?.close();
  if (child.exitCode === null) child.kill();
  await delay(2400);
  const checked = realpathSync(profile);
  assert.match(relative(tempRoot, checked), /^hissiyat-local-ai-[A-Za-z0-9]+$/);
  rmSync(checked, {recursive: true, force: true, maxRetries: 12, retryDelay: 150});
}
