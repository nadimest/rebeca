'use strict';
(() => {
  let review=null,project=null,selected=null,pending=null,timer=null,fixtureRevision=null,reviewRequest=0;
  const active=status=>['queued','running','cancel_requested'].includes(status);
  const url=suffix=>'/compute/projects/'+encodeURIComponent(project)+suffix;
  const pendingKey=()=> 'rebeca-compute:'+JSON.stringify([$('workspaceName').textContent,project]);
  function remember(value){pending=value;try{if(value)sessionStorage.setItem(pendingKey(),JSON.stringify(value));else sessionStorage.removeItem(pendingKey());}catch{}$('retryCompute').hidden=!pending;}
  function clear(){window.rebecaChecks?.clearReport();$('computeTestGuidance').replaceChildren();review=null;project=null;selected=null;pending=null;fixtureRevision=null;reviewRequest++;if(timer)clearTimeout(timer);timer=null;}
  function available(){return !document.body.hasAttribute('data-external-session')||window.rebecaTransport?.features?.buildTests===true;}
  function dirty(){return state.dirty||state.designDirty||state.tagsDirty;}
  function body(data){return {request_id:crypto.randomUUID().replaceAll('-',''),expected_runtime:review.runtime,expected_policy_version:review.policy.version,acknowledge_compute:true,...data};}
  function heading(text){return node('h3',text);}
  function code(text,cls=''){return node('pre',text,'compute-code '+cls);}
  function assertions(events){return Array.isArray(events)?events.reduce((total,e)=>total+(e?.expect_page!=null?1:0)+Object.keys(e?.expect_state||{}).length+Object.keys(e?.expect_updates||{}).length,0):0;}
  function updateActions(){
    const busy=review?.operations.some(op=>active(op.status)||op.status==='interrupted');
    const shared=!available()?'This workspace does not support execution.':dirty()?'Save or reload your changes before building or testing.':!review?'Publish saved source to review a build.':review.revision!==$('computeRevision').value?'Wait for the selected revision to load.':!review.policy.enabled?'Ask the operator to configure Modal and compute allowances.':pending?'Recover the submitted request before starting another operation.':busy?'Wait for the current operation, or resolve its interrupted provider state.':'';
    const buildReason=shared||(!review.policy.builds_remaining?'The build allowance is exhausted. Ask the operator to increase it.':'');
    let events;try{events=JSON.parse($('fixtureEvents').value);}catch{}
    const testReason=shared||(!$('computeRelease').value?'Build this revision to select a release.':!Array.isArray(events)||!events.length?'Supply at least one event in the advanced JSON editor.':events.length>review.policy.events_remaining?'The scenario exceeds the remaining event allowance. Ask the operator to increase it.':'');
    $('buildEnvironment').disabled=state.busy||!!buildReason;
    $('runFixtures').disabled=state.busy||!!testReason;
    $('buildNextStep').textContent=buildReason||'Ready to review a build. You will confirm before compute is admitted.';
    $('testNextStep').textContent=testReason||'Ready to review '+events.length+' events. Each run starts with fresh test state.';
    $('runFixtures').textContent=assertions(events)?'Run sample scenario':'Run execution checks';
    $('validateForBuild').disabled=state.busy||dirty()||!!state.draft?.archived;
    $('publishForBuild').disabled=state.busy||!state.draft||state.draft.archived||dirty()||state.valid===false;
  }
  function renderFixtures(){
    const box=$('fixtureSummary');box.replaceChildren();let events;
    try{events=JSON.parse($('fixtureEvents').value);}catch{}
    if(!Array.isArray(events)||!events.length){box.append(node('p','No readable scenario. Check the advanced JSON editor.','callout'));return;}
    const list=node('ol');
    for(const event of events.slice(0,20)){
      const item=node('li');item.append(node('strong',typeof event?.button_id==='string'?event.button_id:'Missing button'));
      for(const [key,label] of [['inputs','Inputs'],['expect_page','Expected screen'],['expect_state','Expected state'],['expect_updates','Expected updates'],['records','Synthetic records']]){
        const value=event?.[key];if(value===undefined)continue;
        if(value&&typeof value==='object'&&!Object.keys(value).length)continue;
        const display=v=>v===null?'cleared':typeof v==='object'?JSON.stringify(v):String(v);
        const text=value&&typeof value==='object'&&!Array.isArray(value)?Object.entries(value).map(([k,v])=>k+': '+display(v)).join(' · '):display(value);
        item.append(node('p',label+': '+text));
      }
      list.append(item);
    }
    box.append(list);if(!assertions(events))box.append(node('p','This scenario has no behavioural assertions. It can check execution, but cannot establish correct results or qualify this receipt for deployment.','callout'));updateActions();
  }
  function renderReview(){
    const box=$('computeReview'),p=review.policy;box.replaceChildren();
    if(!p.enabled){box.append(node('p','The operator must configure compute allowances before builds or tests can run.','callout'),code('rebeca panel --state-dir <workspace> --modal-app <app> --build-allowance 3 --test-event-allowance 20'));}
    const facts=node('dl',undefined,'compute-facts');
    for(const [name,value] of [['Modal app',p.app||'Not configured'],['Runtime',review.runtime],['Python','3.12'],['Action limits','0.5 CPU · 1 GiB · 60 seconds per event'],['Allowances',p.builds_remaining+' builds / '+p.events_remaining+' fixture events remaining']])facts.append(node('dt',name),node('dd',value));
    box.append(facts,heading('Declared dependencies'),code(review.dependencies.length?review.dependencies.join('\n'):'No additional packages.'));
    box.append(node('p','Compute uses your Modal account. Allowances count admitted requests and events, including failures and cancellations; they are not a currency cap.','muted'));
    const previous=$('computeRelease').value;$('computeRelease').replaceChildren();
    if(!review.releases.length){const o=node('option','Build this revision to create a release');o.value='';$('computeRelease').append(o);}
    for(const r of review.releases){const o=node('option',r.release_id.slice(0,16)+' · '+r.profile.name);o.value=r.release_id;$('computeRelease').append(o);}
    if(review.releases.some(r=>r.release_id===previous))$('computeRelease').value=previous;
    $('retryCompute').hidden=!pending;updateActions();
  }
  function renderOperations(){
    const box=$('computeOperations');box.replaceChildren();
    if(!review.operations.length){box.append(node('p','No builds or fixture tests yet.','muted'));$('computeDetail').hidden=true;return;}
    for(const op of review.operations){const row=node('div',undefined,'compute-operation');const b=node('button',(op.kind==='build'?'Build':'Test')+' · '+new Date(op.created*1000).toLocaleString(),'text-button');b.onclick=()=>{selected=op.id;renderDetail(op);};row.append(b,badge(op.status,op.status==='failed'||op.status==='interrupted'?'amber':''),node('code',op.revision.slice(0,12)));box.append(row);}
    selected=review.operations.some(op=>op.id===selected)?selected:review.operations[0].id;renderDetail(review.operations.find(op=>op.id===selected));
  }
  function renderDetail(op){
    const box=$('computeDetail');box.hidden=false;box.replaceChildren(heading((op.kind==='build'?'Build':'Fixture test')+' · '+op.status),node('p',op.id,'muted'),node('p','Source '+op.revision,'git-meta'),node('p',op.phase.replaceAll('_',' ')));
    for(const [name,check] of Object.entries(op.result?.checks||{}))box.append(node('p',({structure:'Structure',execution:'Execution checks',behaviour:'Behavioural assertions'}[name]||name)+' · '+check.status.replaceAll('_',' ')+(name==='execution'?' · '+check.action_events+' Python action events':'')+(name==='behaviour'?' · '+(check.checked_assertions===undefined?check.assertions+' declared assertions':check.checked_assertions+'/'+check.assertions+' assertions checked'):''),'check-result'));
    if(op.result?.coverage?.unexecuted_actions?.length)box.append(node('p','Actions not completed by this scenario: '+op.result.coverage.unexecuted_actions.join(', '),'callout'));
    if(op.result?.checks?.execution?.status==='not_run'&&op.result?.coverage?.unexecuted_actions?.length)box.append(node('p','This scenario did not execute Python. Include an action event to check module imports and all declared handler bindings before deployment.','callout'));
    if(op.result?.checks?.behaviour?.status==='not_run')box.append(node('p','No behavioural assertions were run. Execution-only checks do not establish scientific correctness or qualify this receipt for deployment.','callout'));
    if(op.error)box.append(node('p',op.error,'error'));
    if(op.details.execution_id){const inspect=node('button','Inspect execution receipt','secondary');inspect.onclick=()=>task(async()=>{const receipt=await api('/operations/runs/'+encodeURIComponent(op.details.execution_id));const details=node('details');details.open=true;details.append(node('summary','Execution receipt'),code(JSON.stringify(receipt,null,2)));box.append(details);});box.append(inspect);}
    if(active(op.status)){const cancel=node('button','Cancel operation','secondary');cancel.disabled=op.status==='cancel_requested';cancel.onclick=()=>task(async()=>{await api(url('/operations/'+op.id+'/cancel'),'POST',{});await refresh(true);});box.append(cancel);if(op.status==='cancel_requested')box.append(node('p','Cancellation is recorded. A running image layer may finish before acknowledgement.','muted'));}
    if(op.status==='interrupted'){
      box.append(node('p','This request will not run again automatically. Review the named operation and any active sandbox in Modal before resolving it. Reservations remain consumed.','callout'));
      const label=node('label','Provider review note'),input=node('input');input.maxLength=500;input.placeholder='Describe the provider resources you checked';label.append(input);const resolve=node('button','Mark provider review complete','secondary');resolve.onclick=async()=>{if(!input.value.trim()){notice('Add a provider review note.',true);return;}if(!await confirmAction('Resolve interrupted operation?','Confirm you checked or stopped its provider resources. This does not rerun code or refund its allowance.','Resolve operation'))return;task(async()=>{await api(url('/operations/'+op.id+'/resolve'),'POST',{note:input.value,acknowledge_provider_review:true});await refresh(true);});};box.append(label,resolve);
    }
    if(op.kind==='test'){const inputs=node('details');inputs.append(node('summary','Submitted fixture inputs and assertions'),code(JSON.stringify(op.payload.events,null,2)));box.append(inputs);}const phases=node('details');phases.append(node('summary','Progress history'));for(const entry of op.progress)phases.append(node('p',new Date(entry.created*1000).toLocaleTimeString()+' · '+entry.message,'compute-progress'));box.append(phases);
    if(op.result?.manifest){const m=op.result.manifest;box.append(heading('Built environment'),node('p','Release '+op.result.release_id,'git-meta'),heading('Resolved dependency lock'),code(m.requirements_lock||'No additional packages.'),node('p','Image '+m.image_id,'git-meta'));}
    for(const event of op.result?.events||[]){const card=node('article',undefined,'fixture-result');card.append(heading('Event '+(event.index+1)+' · '+event.button_id),badge(event.status,event.status==='failed'?'amber':''),node('p','Page: '+event.page));for(const failure of event.failures)card.append(node('p',failure,'error'));if(event.logs)card.append(heading('Action logs'),code(event.logs));const values=node('details');values.append(node('summary','Updates, state and flow trace'),code(JSON.stringify({updates:event.updates,state:event.state,trace:event.trace,execution_id:event.execution_id},null,2)));card.append(values);box.append(card);}
  }
  function schedule(){if(timer)clearTimeout(timer);if(review?.operations.some(op=>active(op.status)))timer=setTimeout(async()=>{if(!project||document.body.dataset.view!=='detail'||$('computePane').hidden){timer=null;return;}try{await refresh(true);}catch(e){notice(e.message,true);}},1500);}
  async function refresh(preserve=false){const request=++reviewRequest,currentProject=project,revision=$('computeRevision').value;if(!revision)return;const value=await api(url('?revision='+encodeURIComponent(revision)));if(request!==reviewRequest||project!==currentProject||$('computeRevision').value!==revision)return;const changed=JSON.stringify(review?.operations.map(op=>[op.id,op.status]))!==JSON.stringify(value.operations.map(op=>[op.id,op.status]));review=value;if(!preserve||fixtureRevision!==revision){$('fixtureEvents').value=JSON.stringify(review.fixtures,null,2);fixtureRevision=revision;}window.rebecaChecks?.renderPlan($('computeTestGuidance'),review.test_plan);$('fixtureOrigin').textContent=review.fixtures_source==='invalid'?'The supplied ci-events.json needs repair. It has not been replaced with a generated scenario.':review.fixtures_source==='ci-events.json'?'Sample scenario from ci-events.json in this published revision. Review the inputs and expected results below.':'Generated starting event. Add suitable inputs and assertions in the advanced editor before relying on this test.';renderReview();renderFixtures();renderOperations();schedule();if(changed&&review.operations.length&&!active(review.operations[0].status))notice('Request '+review.operations[0].id+' · '+review.operations[0].status+'.');if(changed&&window.rebecaProgress)await loadHistory();}
  async function load(preferCurrent=false){
    if(!available())return;
    if(dirty())throw new Error('Save or reload your source, design and tag changes before reviewing compute.');
    const id=state.draft.workflow_id;if(project!==id){clear();project=id;try{pending=JSON.parse(sessionStorage.getItem(pendingKey())||'null');}catch{pending=null;}}
    const history=await api('/history/'+encodeURIComponent(project)),select=$('computeRevision'),previous=select.value;select.replaceChildren();
    $('computeSourceStatus').textContent=history.current_source_published?'Saved source has a published snapshot. Select a revision below; building and testing do not deploy it.':'Saved source has not been published. Publish an immutable snapshot here before building your changes. Older revisions remain available below.';
    $('publishForBuild').hidden=history.current_source_published;
    for(const revision of history.revisions){const o=node('option',revision.slice(0,16)+(revision===history.source_revision?' · current source':''));o.value=revision;select.append(o);}
    if(preferCurrent&&history.revisions.includes(history.source_revision))select.value=history.source_revision;else if(history.revisions.includes(previous))select.value=previous;else if(history.revisions.includes(history.source_revision))select.value=history.source_revision;
    if(!history.revisions.length){review=null;fixtureRevision=null;$('computeReview').replaceChildren(node('p','Publish saved source using the button above. Publication validates structure without running Python and allocates no compute.','callout'));$('fixtureEvents').value='[]';$('fixtureSummary').replaceChildren();$('fixtureOrigin').textContent='The published revision supplies the sample scenario.';$('computeRelease').replaceChildren();$('computeOperations').replaceChildren(node('p','No published revision.','muted'));$('computeDetail').hidden=true;$('retryCompute').hidden=true;updateActions();return;}
    await refresh(!!review);selectTab('compute');
  }
  async function send(request){
    remember(request);
    try{const op=await api(url(request.kind==='build'?'/builds':'/tests'),'POST',request.body);remember(null);selected=op.id;await refresh(true);const current=review?.operations.find(value=>value.id===op.id)||op;notice('Request '+current.id+' · '+current.status+'.');}
    catch(e){if(e.code)remember(null);throw e;}
  }
  $('computeTab').onclick=()=>task(async()=>{await load();selectTab('compute');});
  $('validateForBuild').onclick=()=>{$('projectCheckReport').open=true;$('validateButton').click();};
  $('publishForBuild').onclick=()=>publishDraft('compute');
  $('fixtureEvents').addEventListener('input',()=>{renderFixtures();updateActions();});
  $('resetFixtures').onclick=()=>{if(!review)return;$('fixtureEvents').value=JSON.stringify(review.fixtures,null,2);renderFixtures();};
  $('computeRelease').onchange=updateActions;
  $('refreshCompute').onclick=()=>task(()=>load());$('computeRevision').onchange=()=>task(()=>refresh(false));
  $('retryCompute').onclick=()=>task(async()=>{if(pending)await send(pending);});
  $('buildEnvironment').onclick=async()=>{if(!review||dirty())return;if(!await confirmAction('Build this source revision?','Build '+review.revision.slice(0,16)+' in '+review.policy.app+'. This reserves one build allowance and can consume paid Modal compute.','Build environment'))return;task(()=>send({kind:'build',body:body({revision:review.revision})}));};
  $('runFixtures').onclick=async()=>{if(!review||dirty())return;let events;try{events=JSON.parse($('fixtureEvents').value);}catch{notice('Fix the fixture JSON before running.',true);return;}if(!Array.isArray(events)||!events.length){notice('Supply an ordered list of fixture events.',true);return;}const count=assertions(events);if(!await confirmAction(count?'Run these interaction fixtures?':'Run execution checks only?',(count?'Includes '+count+' behavioural assertions. ':'No behavioural assertions: this checks execution only and cannot qualify this receipt for deployment. ')+'Run '+events.length+(events.length===1?' event on release ':' events on release ')+$('computeRelease').value.slice(0,16)+'. Uses synthetic scientific records and reserves '+events.length+' fixture event allowances. Actions can consume paid Modal compute.','Run fixtures'))return;task(()=>send({kind:'test',body:body({release_id:$('computeRelease').value,events})}));};
  window.rebecaCompute={load,clear,updateActions};
  $('computeTab').hidden=!available();
})();
