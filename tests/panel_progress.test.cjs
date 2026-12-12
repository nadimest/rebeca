// Run with: node --test tests/panel_progress.test.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
class Element {
  constructor(text='') { this.textContent=text;this.children=[];this.clicks=0; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children=children; }
  click() { this.clicks++; }
}
function harness(external=false) {
  const elements=new Map(),$=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
  const state={draft:{workflow_id:'lab',version:1},busy:false};
  const context={$,state,window:external?{rebecaTransport:{features:{buildTests:false,releaseDeployments:false}}}:{},document:{body:{hasAttribute:()=>external}},node:(_tag,text)=>new Element(text),task:fn=>fn(),loadHistory:()=>{}};
  vm.runInNewContext(fs.readFileSync('src/rebeca/panel_assets/progress.js','utf8'),context);
  return {$,state,progress:context.window.rebecaProgress,facts(){return Object.fromEntries($('progressFacts').children.map(cell=>cell.children.map(child=>child.textContent)));}};
}
function data(published=true) { return {draft_version:1,current_source_published:published,progress:{release_ids:[],passed_release_ids:[],deployments:{current:0,earlier:0,unknown:0,disabled:0}}}; }

test('unpublished and unsaved source lead to review or save without starting work',()=>{
  const h=harness();h.progress.set(data(false),'lab');
  assert.equal(h.facts().Published,'No snapshot');
  h.$('progressAction').onclick();assert.equal(h.$('computeTab').clicks,1);
  h.state.dirty=true;h.progress.render();
  assert.equal(h.facts().Draft,'Unsaved changes');
  assert.equal(h.$('progressAction').hidden,true);
  assert.equal(h.$('saveButton').clicks,0);
});

test('exact-source success still exposes a newer failure and an older deployment',()=>{
  const h=harness(),value=data();value.progress.release_ids=['release'];value.progress.passed_release_ids=['release'];
  value.progress.latest_test={status:'failed'};value.progress.deployments.earlier=1;
  h.progress.set(value,'lab');
  assert.equal(h.facts().Tested,'Passed · latest failed');
  assert.match(h.$('progressNext').textContent,/latest test failed/);
  value.progress.latest_test={status:'succeeded'};h.progress.set(value,'lab');
  assert.match(h.$('progressNext').textContent,/Earlier source is still active/);
  h.$('progressAction').onclick();assert.equal(h.$('deployTab').clicks,1);
  value.progress.deployments.current=1;h.progress.set(value,'lab');
  assert.match(h.$('progressNext').textContent,/does not verify live delivery/);
});

test('stale versions and responses from another project cannot label current source tested',()=>{
  const h=harness(),value=data();value.progress.passed_release_ids=['release'];
  h.progress.set(value,'lab');h.state.draft.version=2;h.progress.render();
  assert.equal(h.facts().Tested,'Not reported');
  assert.match(h.$('progressNext').textContent,/draft version changed/);
  h.progress.clear();h.state.draft={workflow_id:'other',version:1};h.progress.set(value,'lab');
  assert.equal(h.$('projectProgress').hidden,true);
});

test('Cloud authoring reports execution unavailable and source publication stays explicit',()=>{
  const h=harness(true);h.progress.set(data(false),'lab');
  assert.equal(h.facts().Built,'Unavailable');
  h.$('progressAction').onclick();assert.equal(h.$('publishButton').clicks,1);
  h.progress.set(data(),'lab');assert.match(h.$('progressNext').textContent,/authoring and static preview/);
  assert.equal(h.$('computeTab').clicks,0);assert.equal(h.$('deployTab').clicks,0);
});

test('interrupted work leads to review and archived source never proposes saving or publishing',()=>{
  const h=harness(),value=data();value.progress.latest_build={status:'interrupted'};
  h.progress.set(value,'lab');assert.match(h.$('progressNext').textContent,/never resubmitted/);
  h.state.draft.archived=true;h.state.dirty=true;h.progress.render();
  assert.match(h.$('progressNext').textContent,/Archived source/);
  h.$('progressAction').onclick();assert.equal(h.$('historyTab').clicks,1);
});
