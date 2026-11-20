import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import {projectRobustnessPlan, projectRobustnessReport} from '../src/lib/research-robustness.ts';

const run = 'b'.repeat(32), id = 'c'.repeat(32);
const url = 'https://trends.google.com/trends/explore?geo=TR&q=fictional';
const points = [...Array(30).fill(20),100,20,20].map((value,index)=>({
  date:new Date(Date.UTC(2025,0,index+1)).toISOString().slice(0,10),status:'observed',value,
}));
const evidence = {package_id:id,source_reference:url,scope:{source:'google_trends_csv',query:'fictional',geography:'TR'},
  facts:[{id:'E07',metric:'csv_origin',values:{measurement:'request_relative_0_to_100'}}]};
const data = {term:'fictional',url,interval:'daily',series:[{region:'TR',points}]};
const plan = {focus:'halves',counterweight:'movement',test:'exclude_peak'};
const response = {version:'research_robustness_v1',run_id:run,package_id:id,model:'hissiyat-qwen3-1.7b',plan};
const report = {version:response.version,run_id:run,package_id:id,origin:'E07',geography:'TR',interval:'daily',
  status:'sensitive',first:points[0].date,last:points.at(-1).date,
  coverage:{slots:33,usable:33,zero:0,missing:0,suppressed:0,absent:0},
  windows:[3,7,14].flatMap(width=>[0,1].map(offset=>({width,offset,delta:80/width}))),
  halves:{slots:16,used:[16,16],middle_omitted:true,mean_delta:5,median_delta:0,without_max_delta:0},
  movement:{pairs:32,large_steps:2,median_step:0,triples:31,reversals:1,peaks:1},
  allowed:['compare_blocks','exclude_peak','compare_reversals'],baseline:'compare_blocks',plan:null};

test('the same chart independently verifies robustness claims, methods, scope and denominators', () => {
  assert.ok(projectRobustnessReport(report,run,evidence,data));
  for (const corrupt of [
    value=>{value.windows[0].delta=-80/3;}, value=>{value.windows[0].offset=1;},
    value=>{value.status='consistent_up';}, value=>{value.halves.used=[16,15];},
    value=>{value.halves.without_max_delta=5;}, value=>{value.movement.triples=32;},
    value=>{value.movement.peaks=0;}, value=>{value.coverage.slots=35;}, value=>{value.origin='E02';},
    value=>{value.geography='US';}, value=>{value.first='2025-01-02';}, value=>{value.allowed.push('recover_coverage');},
    value=>{value.plan={...plan,focus:'windows'};},
  ]) {
    const value=structuredClone(report); corrupt(value);
    assert.equal(projectRobustnessReport(value,run,evidence,data),null);
  }
});

test('the proxy plan accepts only compatible grounded options in version and scope', () => {
  assert.deepEqual(projectRobustnessPlan(response,run,id,report.allowed),response);
  for (const bad of [
    {...response,cause:'an event'}, {...response,package_id:run}, {...response,version:'legacy'},
    {...response,plan:{...plan,focus:'movement'}}, {...response,plan:{...plan,value:10}},
    {...response,plan:{focus:'coverage',counterweight:'windows',test:'recover_coverage'}},
  ]) assert.equal(projectRobustnessPlan(bad,run,id,report.allowed),null);
});

test('decimal observations land in the exact comparison band', () => {
  const fractionalPoints = points.map((point,index)=>({...point,value:index < 16 ? 20.1 : 30.1}));
  // The odd middle row does not enter the halves; only one pair changes.
  const fractional = {...report,status:'consistent_up',windows:report.windows.map(item=>({...item,delta:10})),
    halves:{...report.halves,mean_delta:10,median_delta:10,without_max_delta:10},
    movement:{...report.movement,large_steps:1,reversals:0,peaks:0},allowed:['compare_blocks']};
  assert.ok(projectRobustnessReport(fractional,run,evidence,{...data,series:[{region:'TR',points:fractionalPoints}]}));
});

test('the Turkish and English controls have matching keys and interpolation placeholders', () => {
  const read=locale=>JSON.parse(readFileSync(new URL(`../messages/robustness-${locale}.json`,import.meta.url),'utf8'));
  const compare=(a,b)=>{
    assert.deepEqual(Object.keys(a),Object.keys(b));
    for (const key of Object.keys(a)) {
      if(typeof a[key]==='object') compare(a[key],b[key]);
      else {
        assert.ok(a[key].trim() && b[key].trim());
        const tokens=value=>[...value.matchAll(/\{\w+\}/g)].map(match=>match[0]).sort();
        assert.deepEqual(tokens(a[key]),tokens(b[key]));
      }
    }
  };
  compare(read('tr'),read('en'));
});
