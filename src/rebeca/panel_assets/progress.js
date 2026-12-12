'use strict';
(() => {
  let snapshot=null,project=null;
  const feature=name=>!document.body.hasAttribute('data-external-session')||window.rebecaTransport?.features?.[name]===true;
  const active=op=>op&&['queued','running','cancel_requested','interrupted'].includes(op.status);
  function clear(){snapshot=null;project=null;$('projectProgress').hidden=true;}
  function render(){
    const box=$('projectProgress'),facts=$('progressFacts');facts.replaceChildren();
    if(!state.draft||project!==state.draft.workflow_id){box.hidden=true;return;}
    box.hidden=false;
    const stale=snapshot.draft_version!==undefined&&snapshot.draft_version!==state.draft.version;
    const edited=state.dirty||state.designDirty||state.tagsDirty;
    const p=stale?null:snapshot.progress,built=!!p?.release_ids?.length,passed=!!p?.passed_release_ids?.length,d=p?.deployments;
    function fact(label,value){const cell=node('div');cell.append(node('strong',label),node('span',value));facts.append(cell);}
    fact('Draft',edited?'Unsaved changes':'Saved v'+state.draft.version);
    fact('Published',stale?'Refresh needed':snapshot.current_source_published?(edited?'Saved version only':'Current source'):'No snapshot');
    fact('Built',!feature('buildTests')?'Unavailable':stale||!p?'Not reported':built?(edited?'Saved version only':p.latest_build?.status==='failed'?'Built · latest failed':'Current source'):active(p.latest_build)?p.latest_build.status:'No current build');
    fact('Tested',!feature('buildTests')?'Unavailable':stale||!p?'Not reported':passed?(edited?'Saved version only':p.latest_test?.status==='failed'?'Passed · latest failed':'Current source passed'):p.latest_test&&p.latest_test.status!=='succeeded'?'Latest '+p.latest_test.status:'No current pass');
    fact('Deployment',!feature('releaseDeployments')?'Unavailable':!d?'Not reported':d.current?(edited?'Saved source active':d.current+' current target(s)'):d.earlier?d.earlier+' earlier target(s)':d.unknown?'Source unavailable':d.disabled?'Disabled':'Not active');
    let text,label,run;
    const click=id=>()=>$(id).click();
    const compute=click('computeTab'),deploy=click('deployTab');
    if(state.draft.archived){text='Archived source is read-only. Recorded deployments and existing Canvas pins remain separate.';label='Version history';run=click('historyTab');}
    else if(edited){text=state.tagsDirty?'Save your tags in Settings & Git before continuing.':'Use Save changes above before publishing or testing this draft.';}
    else if(stale){text='The draft version changed. Refresh status before reviewing its build or deployment.';label='Refresh status';run=()=>task(loadHistory);}
    else if(!snapshot.current_source_published){text='Publish saved source to prepare an immutable snapshot. Publication does not run Python.';label=feature('buildTests')?'Prepare build':'Publish source…';run=feature('buildTests')?compute:click('publishButton');}
    else if(!feature('buildTests')){text='This workspace supports authoring and static preview. Build, test and deployment are unavailable.';label='Version history';run=click('historyTab');}
    else if(!p){text='This workspace has not reported build and test status. Review its records before continuing.';label='Build & test';run=compute;}
    else if(active(p.latest_build)||active(p.latest_test)){text='A build or test needs review: queued, running or interrupted work is never resubmitted by this status view.';label='Review operation';run=compute;}
    else if(!built||p.latest_build?.status==='failed'){text=p.latest_build?.status==='failed'?'The latest build failed. Review its diagnostics before requesting another build.':'Build a release for this published source, then test the sample scenario.';label='Review build';run=compute;}
    else if(!passed||p.latest_test?.status==='failed'){text=p.latest_test?.status==='failed'?'The latest test failed. Review its assertions and result before deploying.':'Run the sample scenario on a built release to check its expected results.';label='Review tests';run=compute;}
    else if(!feature('releaseDeployments')){text='This source has a successful test receipt. Deployment is unavailable in this workspace.';label='Review tests';run=compute;}
    else if(d?.current){text='Current source has an active deployment record'+(d.earlier?'; earlier source is also active on other targets.':'.')+' A deployment record does not verify live delivery.';label='Review deployment';run=deploy;}
    else {text=d?.earlier?'Earlier source is still active. Review the target and tested release before deploying these changes.':'Review a Benchling target and the tested release before activation.';label='Review deployment';run=deploy;}
    $('progressNext').textContent=text;$('progressAction').hidden=edited&&!state.draft.archived;$('progressAction').textContent=label||'';$('progressAction').onclick=run||null;$('progressAction').disabled=state.busy;
    $('refreshProgress').disabled=state.busy;
  }
  $('refreshProgress').onclick=()=>task(loadHistory);
  window.rebecaProgress={clear,render,set(data,id){if(!state.draft||state.draft.workflow_id!==id)return;project=id;snapshot=data;render();}};
})();
