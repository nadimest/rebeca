// Run with: node --test tests/panel_compute.test.cjs
// Exercise revision/compute boundaries; real layout is checked in the browser.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Element {
  constructor(text) { this.textContent=text; this.children=[]; this.hidden=false; this.disabled=false; this._value=null; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children=children; this._value=null; }
  set value(value) { this._value=value; }
  get value() { return this._value ?? this.children[0]?.value ?? ''; }
  addEventListener(name, handler) { this[name]=handler; }
  click() { this.clicked=true; }
}
function harness(external=false) {
  const elements=new Map();
  const $=id=>{if(!elements.has(id)) elements.set(id,new Element()); return elements.get(id);};
  const history={revisions:[],current_source_published:false,source_revision:'one'};
  const calls=[],confirmations=[];
  const state={draft:{workflow_id:'dilution'},dirty:false,busy:false};
  let respond=revision=>Promise.resolve({
    revision, runtime:'runtime', dependencies:[], releases:[], operations:[],
    policy:{enabled:true,builds_remaining:1,events_remaining:4,app:'fixture-app'},
    fixtures_source:'ci-events.json',fixtures:[{button_id:revision,expect_state:{stock_ul:20}}],
  });
  const context={
    $,state,window:external?{rebecaTransport:{features:{buildTests:false}}}:{},document:{body:{hasAttribute:()=>external}},
    node:(_tag,text)=>new Element(text),badge:text=>new Element(text),
    api:async (path,method='GET',body)=>{calls.push({path,method,body});return path.startsWith('/history/')?history:respond(decodeURIComponent(path.split('revision=')[1]));},
    task:fn=>fn(),selectTab:()=>{},publishDraft:()=>{},notice:()=>{},
    confirmAction:async(...args)=>{confirmations.push(args);return false;},sessionStorage:{getItem:()=>null},setTimeout:()=>1,clearTimeout:()=>{},
  };
  vm.runInNewContext(fs.readFileSync('src/rebeca/panel_assets/compute.js','utf8'),context);
  return {$,state,history,calls,confirmations,compute:context.window.rebecaCompute,setRespond:fn=>{respond=fn;}};
}

test('fresh source offers publication and never admits compute implicitly', async()=>{
  const h=harness();
  await h.compute.load();
  assert.equal(h.$('publishForBuild').hidden,false);
  assert.equal(h.$('buildEnvironment').disabled,true);
  assert.match(h.$('buildNextStep').textContent,/Publish saved source/);
  h.history.revisions=['one'];h.history.current_source_published=true;
  await h.compute.load();
  assert.equal(h.$('publishForBuild').hidden,true);
  assert.equal(h.$('buildEnvironment').disabled,false);
  assert.match(h.$('testNextStep').textContent,/Build this revision/);
  await h.$('buildEnvironment').onclick(); // cancel the explicit compute review
  assert.ok(h.calls.every(call=>call.method==='GET'));
});

test('an authoring-only Cloud transport cannot load compute', async()=>{
  const h=harness(true);
  assert.equal(h.$('computeTab').hidden,true);
  await h.compute.load();h.compute.updateActions();
  assert.deepEqual(h.calls,[]);
  assert.equal(h.$('buildEnvironment').disabled,true);
  assert.equal(h.$('runFixtures').disabled,true);
  assert.match(h.$('buildNextStep').textContent,/does not support execution/);
});

test('edited scenarios survive refresh but cannot leak into a different revision', async()=>{
  const h=harness();h.history.revisions=['one'];
  await h.compute.load();
  const edited='[{"button_id":"custom","expect_state":{"stock_ul":99}}]';
  h.$('fixtureEvents').value=edited;h.$('fixtureEvents').input();
  await h.$('refreshCompute').onclick();
  assert.equal(h.$('fixtureEvents').value,edited);
  h.history.revisions=['two','one'];h.history.source_revision='two';
  // Reopening still prefers the previously reviewed revision.
  await h.compute.load();
  assert.equal(h.$('fixtureEvents').value,edited);
  // Publishing from Build & test explicitly reviews the new current source.
  await h.compute.load(true);
  assert.equal(h.$('computeRevision').value,'two');
  assert.equal(JSON.parse(h.$('fixtureEvents').value)[0].button_id,'two');
  h.$('fixtureEvents').value=edited;h.$('resetFixtures').onclick();
  assert.equal(JSON.parse(h.$('fixtureEvents').value)[0].button_id,'two');
});

test('late review cannot replace selected source, fixture or release', async()=>{
  const h=harness();h.history.revisions=['one','two'];await h.compute.load();
  let resolveOne;
  h.setRespond(revision=>revision==='one'?new Promise(resolve=>{resolveOne=resolve;}):Promise.resolve({
    revision,runtime:'runtime',dependencies:[],operations:[],
    policy:{enabled:true,builds_remaining:1,events_remaining:4},
    releases:[{release_id:'release-two',profile:{name:'small'}}],fixtures:[{button_id:'two'}],
  }));
  const stale=h.$('computeRevision').onchange();
  h.$('computeRevision').value='two';await h.$('computeRevision').onchange();
  resolveOne({revision:'one'});await stale;
  assert.equal(JSON.parse(h.$('fixtureEvents').value)[0].button_id,'two');
  assert.equal(h.$('computeRelease').value,'release-two');
  h.$('fixtureEvents').value='[';h.$('fixtureEvents').input();
  assert.equal(h.$('runFixtures').disabled,true);
  h.$('fixtureEvents').value=JSON.stringify(Array(5).fill({button_id:'two'}));h.$('fixtureEvents').input();
  assert.match(h.$('testNextStep').textContent,/exceeds the remaining/);
  assert.equal(h.$('runFixtures').disabled,true);
});


test('structure checking delegates to static validation and does not admit compute',async()=>{
  const h=harness();
  h.$('validateForBuild').onclick();
  assert.equal(h.$('projectCheckReport').open,true);
  assert.equal(h.$('validateButton').clicked,true);
  assert.deepEqual(h.calls,[]);
});

test('execution-only scenarios are labeled and reviewed without behavioural success claims',async()=>{
  const h=harness();h.history.revisions=['one'];await h.compute.load();
  h.$('computeRelease').value='release-one';
  h.$('fixtureEvents').value='[{"event_id":"one","button_id":"one"}]';h.$('fixtureEvents').input();
  assert.equal(h.$('runFixtures').textContent,'Run execution checks');
  await h.$('runFixtures').onclick();
  assert.equal(h.confirmations[0][0],'Run execution checks only?');
  assert.match(h.confirmations[0][1],/cannot qualify this receipt for deployment/);
  assert.ok(h.calls.every(call=>call.method==='GET'));
});
