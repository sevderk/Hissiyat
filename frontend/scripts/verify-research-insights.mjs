// Chrome acceptance for R1, using only a loopback workspace.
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
const profile = mkdtempSync(join(tempRoot, 'hissiyat-r1-'));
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
    if (message.method === 'Runtime.consoleAPICalled' && message.params.type === 'error') browserErrors.push(message.params.args.map(arg => arg.value ?? arg.description).filter(value => typeof value === 'string').join(' ').slice(0, 300));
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



  const root = process.env.HISSIYAT_R1_SCREENSHOTS;
  const realPath = process.env.HISSIYAT_R1_CSV;
  const robustness = process.env.HISSIYAT_R2 === '1';
  const available = process.env.HISSIYAT_R1_MODEL === 'ready';
  const panel = '[data-testid=study-insights]';
  const rank = panel + ' .product-actions button';
  const result = '[data-testid=insight-priorities]';
  const link = realPath ? 'https://trends.google.com/trends/explore?date=2026-09-01%202026-10-31&geo=TR&q=yapay%20zeka&hl=en-US' :
    'https://trends.google.com/trends/explore?date=2025-01-01%202025-02-' + (robustness ? '03' : '01') + '&geo=TR&q=fictional%20research';
  const evaluateUntil = (script, label, timeout) => waitFor(() => evaluate(script), label, timeout);
  async function click(selector) {
    await evaluateUntil(`(() => {
      const node = document.querySelector(${JSON.stringify(selector)});
      return node && !node.disabled && Object.keys(node).some(key => key.startsWith('__reactProps$'));
    })()`, selector);
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
  }
  async function open(path, width = 390) {
    await call('Emulation.setDeviceMetricsOverride', {width,height:940,deviceScaleFactor:1,mobile:false});
    await call('Page.navigate', {url:baseUrl+path});
    await evaluateUntil(`location.pathname === ${JSON.stringify(path.split('?')[0])} && !!document.querySelector('main h1')`, path);
  }
  async function screenshot(name, selector) {
    if (!root || realPath) return;
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).scrollIntoView({block:'start'})`);
    const pixels = await call('Page.captureScreenshot', {format:'png'});
    writeFileSync(join(root, name + '.png'), Buffer.from(pixels.data, 'base64'));
  }
  await open('/tr/research?preset=explore',320);
  await evaluateUntil(`(() => {
    const field = document.querySelector('#study-link');
    return field && Object.keys(field).some(key => key.startsWith('__reactProps$'));
  })()`, 'CSV form hydrated');
  await evaluate('document.querySelector("#research-question").focus()');
  await call('Input.insertText', {text: 'Research the search-interest evidence'});
  await evaluate('document.querySelector("#study-link").focus(); document.querySelector("#study-link").select()');
  await call('Input.insertText', {text:link});
  const doc = await call('DOM.getDocument');
  const file = await call('DOM.querySelector', {nodeId:doc.root.nodeId, selector:'#study-file'});
  let input = realPath || new URL('./fixtures/fictional-trends-insights.csv', import.meta.url);
  if (robustness && !realPath) {
    input = join(profile, 'fictional-peak.csv');
    const values = [...Array(30).fill(20), 100, 20, 20];
    const rows = values.map((value, index) => new Date(Date.UTC(2025, 0, index + 1)).toISOString().slice(0, 10) + ',' + value);
    writeFileSync(input, ['Category: All categories', '', 'Day,fictional research: (Türkiye)', ...rows, ''].join('\n'));
  }
  const filePath = realpathSync(input);
  await call('DOM.setFileInputFiles', {nodeId:file.nodeId, files:[filePath]});
  await evaluateUntil('!!document.querySelector("[data-testid=explore-file-scope]")','file scope detected');
  await click('.study-inline button');
  await click('#explore-use-file');
  await evaluateUntil('document.querySelector("#explore-use-file").checked','file permission accepted');
  await click('#topic-research button[type=submit]');
  const first = await evaluateUntil('location.pathname.match(/\\/results\\/[a-f0-9]{32}$/) && location.pathname','existing B2 run route');
  await evaluateUntil(`!!document.querySelector('${panel} details')`,'R1 analysis from B2-held data');
  const runId = first.split('/').at(-1);
  const evidencePath = responses.findLast(entry => new RegExp('/runs/' + runId + '/insights/[a-f0-9]{32}$').test(new URL(entry.response.url).pathname));
  assert.equal(evidencePath.response.status,200);
  const report = JSON.parse((await call('Network.getResponseBody',{requestId:evidencePath.requestId})).body);
  assert.equal(report.run_id,runId);
  assert.equal((await fetch(baseUrl + new URL(evidencePath.response.url).pathname)).status,404);
  assert.equal(await evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth+1'),true);
  if (robustness) {
    const card = '[data-testid=research-robustness]';
    const badge = '[data-testid=robustness-status]';
    const planCard = '[data-testid=robustness-plan]';
    const analysisUrl = evidencePath.response.url + '/robustness';
    const planUrl = analysisUrl + '/interpretation';
    const action = card + ' .product-actions button';
    const text = await evaluateUntil(`document.querySelector('${badge}')?.textContent`, 'verified R2 analysis');
    const entry = responses.findLast(item => item.response.url === analysisUrl);
    assert.equal(entry.response.status, 200);
    const analysis = JSON.parse((await call('Network.getResponseBody', {requestId:entry.requestId})).body);
    assert.equal(analysis.run_id, runId);
    assert.equal(analysis.package_id, report.package_id);
    assert.equal((await fetch(analysisUrl)).status, 404);
    if (!realPath) {
      assert.equal(analysis.status, 'sensitive');
      assert.ok(text.includes('karşılaştırma'));
      assert.equal(analysis.windows.length, 6);
      assert.equal(analysis.halves.median_delta, 0);
      assert.equal(analysis.movement.peaks, 1);
      assert.equal(await evaluate(`document.querySelectorAll('${card} table tbody tr').length`), 6);
    }
    // Open the evidence from the keyboard, including at a mobile width.
    await evaluate('document.querySelector("[data-testid=robustness-method]").open = true');
    await evaluate(`document.querySelector('${card} .study-hypotheses a').focus()`);
    await call('Input.dispatchKeyEvent', {type:'keyDown', key:'Enter', code:'Enter', windowsVirtualKeyCode:13});
    await call('Input.dispatchKeyEvent', {type:'keyUp', key:'Enter', code:'Enter', windowsVirtualKeyCode:13});
    await evaluateUntil('location.hash.startsWith("#robustness-") && !!document.querySelector(location.hash + " details[open], " + location.hash + "[open]")', 'keyboard opened evidence');
    let genuine = null, v2Count = null;
    if (available && analysis.status !== 'insufficient' && analysis.allowed.length >= 2) {
      for (const plan of realPath ? [] : [
        {focus:'movement',counterweight:'windows',test:'compare_blocks'},
        {focus:'windows',counterweight:'halves',test:'compare_blocks',value:900},
        {focus:'windows',counterweight:'halves',test:'An event caused the peak'},
      ]) {
        interception = event => call('Fetch.fulfillRequest', {requestId:event.requestId,responseCode:200,
          responseHeaders:[{name:'Content-Type',value:'application/json'}],
          body:Buffer.from(JSON.stringify({version:analysis.version,run_id:runId,package_id:analysis.package_id,
            model:'hissiyat-qwen3-1.7b',plan})).toString('base64')});
        await call('Fetch.enable',{patterns:[{urlPattern:planUrl}]});
        await click(action);
        await evaluateUntil(`!!document.querySelector('${card} [role=alert]')`, 'R2 rejects an unsafe response');
        assert.equal(await evaluate(`document.querySelector('${badge}').textContent`), text);
        assert.equal(await evaluate(`!!document.querySelector('${planCard}')`), false);
        await call('Fetch.disable');
        interception = undefined;
      }
      await click(action);
      const selection = await evaluateUntil(`document.querySelector('${planCard}') ? 'accepted' :
        document.querySelector('${card} [role=alert]') ? 'rejected' : ''`, 'genuine Qwen follow-up', 177000);
      assert.equal(selection, 'accepted', 'The genuine Qwen output was rejected');
      const response = responses.findLast(item => item.response.url === planUrl);
      genuine = JSON.parse((await call('Network.getResponseBody', {requestId:response.requestId})).body).plan;
      assert.ok(analysis.allowed.includes(genuine.test));
      await screenshot('r2-qwen-tr-320',planCard);
    } else if (!available && analysis.allowed.length >= 2) {
      await evaluateUntil(`document.querySelector('${card} [role=status]')?.textContent.includes('Qwen kapalı')`, 'model disabled');
      assert.ok(!requests.includes(planUrl));
    }
    if (realPath && available) {
      // V2 was run through its normal same-origin gateway. The only value
      // returned to the harness is its already validated clause count.
      v2Count = await evaluate(`(async()=>{
        const reply=await fetch('/api/research/runs/${runId}/interpretation',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({package_id:'${analysis.package_id}',language:'tr'})});
        if(!reply.ok) throw new Error('V2 acceptance failed');
        return (await reply.json()).result.answer.length;
      })()`, true);
      assert.ok(v2Count > 0);
    }
    await click('.product-header a[lang=en]');
    const english = '/en' + first.slice(3);
    await evaluateUntil(`location.pathname === ${JSON.stringify(english)} && !!document.querySelector('${badge}')`, 'English result');
    await call('Page.reload');
    await evaluateUntil(`location.pathname === ${JSON.stringify(english)} && !!document.querySelector('${badge}')`, 'reload');
    if (genuine) await evaluateUntil(`!!document.querySelector('${planCard}')`, 'AI plan recovered without another model call');
    assert.equal(requests.filter(url => url === planUrl).length, genuine ? (realPath ? 1 : 4) : 0);
    for (const width of [320,390,1440]) {
      await call('Emulation.setDeviceMetricsOverride',{width,height:940,deviceScaleFactor:1,mobile:false});
      assert.ok(await evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth+1'));
    }
    await evaluate(`document.querySelector('${card} details').open = true`);
    await screenshot('r2-analysis-en-1440',card);
    if (productionUrl) {
      const path = new URL(analysisUrl).pathname;
      assert.equal((await fetch(productionUrl + path)).status,404);
      assert.equal((await fetch(productionUrl + path + '/interpretation', {method:'POST', headers:{
        'Content-Type':'application/json',Origin:productionUrl},body:JSON.stringify({package_id:analysis.package_id,language:'en'})})).status,404);
    }
    assert.ok(!browserErrors.some(error=>/MISSING_MESSAGE|Hydration|ReferenceError|TypeError|Uncaught/.test(error)), browserErrors.join('\n'));
    assert.ok(requests.every(url => !/^https?:/.test(url) || new URL(url).hostname === '127.0.0.1'));
    console.log(JSON.stringify({source:realPath ? 'owner_authorized_explore_export' : 'fictional_peak', mode:'R2',
      status:analysis.status, coverage:analysis.coverage, windows:analysis.windows, halves:analysis.halves, movement:analysis.movement,
      deterministic:analysis.baseline, v2Clauses:v2Count, fixed:report.candidates.slice(0,2).map(item=>item.id), qwen:genuine,
      locale_reload_verified:true, keyboard_verified:true, production_checked:Boolean(productionUrl), no_outbound_calls:true}));
  } else {
  await evaluate('document.querySelector(".result-details").open=true; document.querySelector("[data-testid=previous-insights]").open=true');
  const visibleBefore = await evaluate(`document.querySelector('${panel} .study-insight-claim')?.innerText`);
  if (!realPath) {
    assert.deepEqual(report.claims.map(claim => [claim.id, claim.changes]), [['I1',[110/3]], ['I2',[35,-25]]]);
    assert.ok(visibleBefore.includes('dönem'));
  }
  const route = evidencePath.response.url + '/interpretation';
  const trigger = () => click(rank);
  let priorities = null;
  if (available && report.candidates.length) {
    await evaluateUntil(`!!document.querySelector('${rank}:not(:disabled)')`,'Qwen ready');
    if (!realPath) {
      for (const extra of [{cause:'An event caused the reversal'}, {count:900}]) {
        const prior = responses.length;
        interception = async event => {
          await call('Fetch.fulfillRequest',{requestId:event.requestId,responseCode:200,
            responseHeaders:[{name:'Content-Type',value:'application/json'}],
            body:Buffer.from(JSON.stringify({version:'research_insights_v1',run_id:runId,package_id:report.package_id,
              model:'hissiyat-qwen3-1.7b',language:'tr',priorities:['persist','context'],...extra})).toString('base64')});
        };
        await call('Fetch.enable',{patterns:[{urlPattern:route}]});
        await trigger();
        await waitFor(() => responses.slice(prior).some(item => item.response.url === route), 'adversarial response received');
        await evaluateUntil(`!!document.querySelector('${panel} [role=alert]')`,'unsafe plan was rejected');
        assert.equal(await evaluate(`!!document.querySelector('${result}')`),false);
        assert.equal(await evaluate(`document.querySelector('${panel} .study-insight-claim').innerText`),visibleBefore);
        await call('Fetch.disable');
        interception = undefined;
      }
    }
    await trigger();
    await evaluateUntil(`!!document.querySelector('${result}')`,'genuine local Qwen prioritization',177000);
    const resultLinks = await evaluate(`[...document.querySelectorAll('${result} a')].map(a=>a.hash.slice(1))`);
    assert.equal(resultLinks.length,2);
    assert.ok(resultLinks.every(id => id.startsWith('insight-' + report.package_id)));
    const accepted = responses.findLast(entry => entry.response.url === route);
    const plan = JSON.parse((await call('Network.getResponseBody',{requestId:accepted.requestId})).body);
    assert.equal(plan.model,'hissiyat-qwen3-1.7b');
    assert.equal(plan.package_id,report.package_id);
    priorities = plan.priorities;
    await screenshot('r1-fixture-qwen-tr-320',result);
  } else if (report.candidates.length) {
    assert.ok(await evaluateUntil(`document.querySelector('${panel} [role=status]')?.textContent.includes("Qwen kapalı")`,'Qwen disabled message'));
    assert.equal(await evaluate(`document.querySelector('${rank}').disabled`),true);
    assert.ok(!requests.some(item=>item===route));
    await screenshot('r1-fixture-analysis-tr-320',panel);
  }
  await click('.product-header a[lang=en]');
  const english = '/en' + first.slice(3);
  await evaluateUntil(`location.pathname === ${JSON.stringify(english)} && document.querySelector('${panel} h3')?.textContent.includes("Additional findings") && !!document.querySelector('${panel} details')`,'same result in English');
  await call('Page.reload');
  await evaluateUntil('!!document.querySelector("[data-testid=previous-insights]")','earlier insights disclosure');
  await evaluate('document.querySelector(".result-details").open=true; document.querySelector("[data-testid=previous-insights]").open=true');
  await evaluateUntil(`location.pathname === ${JSON.stringify(english)} && !!document.querySelector('${panel} details')`,'same result after refresh');
  if (available && report.candidates.length) await evaluateUntil(`!!document.querySelector('${result} a')`,'validated priorities survive locale/reload');
  for (const width of [390,1440]) {
    await call('Emulation.setDeviceMetricsOverride',{width,height:940,deviceScaleFactor:1,mobile:false});
    assert.ok(await evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth+1'));
  }
  await screenshot('r1-fixture-analysis-en-1440',panel);
  if (productionUrl) assert.equal((await fetch(productionUrl + new URL(evidencePath.response.url).pathname)).status,404);
  assert.ok(!browserErrors.some(error=>/MISSING_MESSAGE|Hydration|ReferenceError|TypeError|Uncaught/.test(error)), browserErrors.join('\n'));
  assert.ok(requests.every(url => !/^https?:/.test(url) || new URL(url).hostname === '127.0.0.1'));
  console.log(JSON.stringify({source:realPath ? 'owner_authorized_explore_export' : 'fictional_explore_fixture', model:available,
    coverage:report.coverage, claims:report.claims.map(claim=>({method:claim.method,
      windows:claim.periods.map(p=>({first:p.first,last:p.last,n:p.n})),changes:claim.changes})),
    geographic_scope:report.scope.geography, supported_follow_up:report.candidates.length>0,
    priorities, locale_reload_verified:true, production_checked:Boolean(productionUrl), no_outbound_calls:true}));
  }
  await call('Browser.close').catch(()=>{});
} finally {
  websocket?.close();
  if (child.exitCode === null) child.kill();
  await delay(2400);
  const checked = realpathSync(profile);
  assert.match(relative(tempRoot, checked), /^hissiyat-r1-[A-Za-z0-9]+$/);
  rmSync(checked,{recursive:true,force:true,maxRetries:12,retryDelay:150});
}
