'use strict';
(() => {
  const design={definition:null,layout:{},version:0,kind:'flow',owner:null,id:null,selected:null,dirty:false,connecting:null,zoom:1};
  let gitPreview=null;
  let viewportEvents=null;
  const clone=value=>JSON.parse(JSON.stringify(value));
  function button(text,fn,cls='secondary'){const b=node('button',text,cls);b.type='button';b.onclick=fn;return b;}
  function field(parent,label,value='',options){const wrapper=node('label',label);const input=node(options?'select':'input');if(options)for(const option of options){const o=node('option',typeof option==='string'?option:option.label);o.value=typeof option==='string'?option:option.value;input.append(o);}input.value=value??'';wrapper.append(input);parent.append(wrapper);return input;}
  function area(parent,label,value){const wrapper=node('label',label);const input=node('textarea');input.rows=4;input.spellcheck=false;input.value=typeof value==='string'?value:JSON.stringify(value,null,2);wrapper.append(input);parent.append(wrapper);return input;}
  function changed(){notice('');design.dirty=true;state.designDirty=true;$('dirtyBadge').hidden=false;updateActions();}
  function closeInspector(){design.selected=null;$('designInspector').hidden=true;$('designPane').classList.remove('inspector-open');$('designSurface').querySelectorAll('.selected').forEach(el=>el.classList.remove('selected'));}
  function clear(){viewportEvents?.abort();closeInspector();design.layout={};design.definition=null;design.dirty=false;state.designDirty=false;design.connecting=null;}
  function popover(label,cls=''){
    const menu=node('details',undefined,'workbench-menu '+cls),summary=node('summary',label),panel=node('div',undefined,'menu-panel');menu.append(summary,panel);return {menu,panel};
  }
  function graphs(){return {...design.definition.workflows,...design.definition.subflows};}
  function isWorkflow(id=design.id){return Object.hasOwn(design.definition.workflows,id);}
  function owner(){return design.kind==='flow'&&isWorkflow()?design.id:design.owner;}
  function screenNodes(){return Object.fromEntries(Object.entries(design.definition.workflows[owner()]?.nodes||{}).filter(([,n])=>n.type==='screen'));}
  function nodePorts(n){return n.type==='screen'?screenButtons(n).map(c=>'button:'+c.id):n.type==='branch'?['then','else']:('next' in n?['next']:[]);}
  function screenButtons(n){const result=[];walk(n.components,c=>{if(c.type==='button')result.push(c);});return result;}
  function portTarget(n,port){return port.startsWith('button:')?screenButtons(n).find(c=>c.id===port.slice(7))?.next:n[port];}
  function portName(n,port){return port.startsWith('button:')?screenButtons(n).find(c=>c.id===port.slice(7))?.label||'button':port;}
  function setPort(n,port,target){if(port.startsWith('button:'))screenButtons(n).find(c=>c.id===port.slice(7)).next=target;else n[port]=target;}
  function createFlow(reusable=false){const id=unique(reusable?'subflow':'workflow',flowNames().concat(Object.keys(design.definition.actions)));if(reusable){design.definition.subflows??={};design.definition.subflows[id]={inputs:[],outputs:[],start:'return',nodes:{return:{type:'end',outputs:{}}}};}else design.definition.workflows[id]={name:'New workflow',start:'configure',nodes:{configure:{type:'screen',name:'Configure',components:[{id:unique(id+'-title',allIds()),type:'text',text:'New workflow'}]}}};changed();select('flow',id);editFlow();}
  function select(kind,id,workflow){if(kind==='page')design.owner=workflow||owner();else if(isWorkflow(id))design.owner=id;design.zoom=kind==='flow'?'width':1;design.kind=kind;design.id=id;design.selected=null;design.connecting=null;render();}
  function flowNames(){return Object.keys(graphs());}
  function componentList(){return screenNodes()[design.id].components;}
  function renderNav(){
    const nav=$('designNav');nav.replaceChildren();
    const wrapper=node('label',undefined,'design-object-picker');wrapper.append(node('span','Workflow','object-kind'));
    const picker=node('select');picker.id='designObject';picker.setAttribute('aria-label','Workflow');
    for(const [id,flow] of Object.entries(design.definition.workflows)){const option=node('option',(flow.name||id)+(id===design.definition.initial_workflow?' · Start':''));option.value=id;picker.append(option);}
    if(Object.keys(design.definition.subflows||{}).length){const group=node('optgroup');group.label='Reusable computation';for(const id of Object.keys(design.definition.subflows)){const option=node('option',id);option.value=id;group.append(option);}picker.append(group);}
    picker.value=design.kind==='page'?design.owner:design.id;picker.onchange=()=>select('flow',picker.value);wrapper.append(picker);if(design.kind!=='page')nav.append(wrapper);
    if(design.kind==='page'){const crumb=node('div',undefined,'design-breadcrumb');crumb.append(button(design.definition.workflows[design.owner].name||design.owner,()=>select('flow',design.owner),'breadcrumb-link'),node('span','›'),node('strong',screenNodes()[design.id].name||design.id));crumb.setAttribute('aria-label','Screen breadcrumb');nav.append(crumb);}
    const add=popover('+','new-object-menu');add.menu.firstChild.setAttribute('aria-label','Create workflow');add.menu.firstChild.title='Create workflow';add.panel.append(button('New workflow',()=>createFlow()),button('New reusable subflow',()=>createFlow(true)));if(design.kind!=='page')nav.append(add.menu);
    $('designContext').nextElementSibling.textContent=design.kind==='page'?'Select a block to edit · buttons connect to workflow steps':'Pinch or Ctrl/Cmd + scroll to zoom · scroll to pan';$('designContext').textContent=design.kind==='page'?componentList().length+' '+(componentList().length===1?'block':'blocks')+' · '+design.id:Object.keys(graphs()[design.id].nodes).length+' '+(Object.keys(graphs()[design.id].nodes).length===1?'step':'steps')+' · '+design.id;
  }
  function render(){
    renderNav();$('designInspector').replaceChildren();$('designInspector').hidden=true;$('designPane').classList.remove('inspector-open');
    if(design.kind==='page')renderPage();else renderGraph();
    updateDesignerActions();
  }
  function insertBlocks(toolbar){
    const add=popover('+ Insert block','insert-menu');add.panel.append(node('p','ADD TO THIS SCREEN','menu-label'));
    const library=node('div',undefined,'component-library');
    for(const [kind,label] of Object.entries(window.rebecaCanvas.names)){
      const b=button('',()=>{const selected=findComponent(design.selected);addComponent(selected?.c.type==='section'?selected.c.children:componentList(),kind);},'library-item');b.append(node('span',window.rebecaCanvas.symbols[kind],'library-symbol'),node('span',label));b.title='Add '+label;b.setAttribute('aria-label','Add '+label);b.onpointerdown=e=>startComponentDrag(e,{kind},b);library.append(b);
    }add.panel.append(library);toolbar.append(add.menu);
  }
  function editPage(){
    design.selected=null;const page=screenNodes()[design.id],box=$('designInspector');box.replaceChildren(node('span','SCREEN SETTINGS','inspector-kicker'),node('h3',page.name||design.id));
    const form=node('form'),name=field(form,'Screen name',page.name||design.id);const apply=node('button','Apply changes','primary');apply.type='submit';form.append(apply);form.onsubmit=e=>{e.preventDefault();page.name=name.value.trim()||design.id;changed();render();};box.append(form,node('p','Owned by '+(design.definition.workflows[design.owner].name||design.owner)+'. Connect its buttons in the workflow graph.','muted'));lockInspector();
  }
  function unique(prefix,existing){let id=prefix,n=2;while(existing.includes(id))id=prefix+'-'+n++;return id;}
  function walk(items,fn){items.forEach((c,i)=>{fn(c,items,i);if(c.type==='section')walk(c.children,fn);});}
  function allIds(){const ids=[];for(const f of Object.values(design.definition.workflows))for(const n of Object.values(f.nodes))if(n.type==='screen')walk(n.components,c=>ids.push(c.id));return ids;}
  function renderPage(){
    viewportEvents?.abort();
    const page=screenNodes()[design.id],toolbar=$('designToolbar'),surface=$('designSurface');
    renderNav();$('designViewTools').hidden=true;$('designViewTools').replaceChildren();
    surface.onpointerdown=surface.onpointermove=surface.onpointerup=surface.onpointercancel=null;
    toolbar.replaceChildren();insertBlocks(toolbar);toolbar.append(button('Screen settings',editPage,'quiet-button'));
    surface.className='design-surface page-builder';surface.replaceChildren();
    const stage=node('div',undefined,'page-stage'),frame=node('div',undefined,'designer-canvas');frame.setAttribute('aria-label','Editable workflow screen');
    const root=node('div',undefined,'component-list component-root');renderComponents(root,page.components);frame.append(root);stage.append(frame);surface.append(stage);
    if(design.selected){const found=findComponent(design.selected);if(found){surface.querySelectorAll('[data-component-id]').forEach(el=>el.classList.toggle('selected',el.dataset.componentId===design.selected));editComponent(found.c,found.items,found.index);}}updateDesignerActions();
  }
  function findComponent(id){let result;walk(componentList(),(c,items,index)=>{if(c.id===id)result={c,items,index};});return result;}
  function renderComponents(parent,items){
    const slot=index=>{const s=node('div',undefined,'component-drop-slot');s.dataset.dropIndex=index;s._items=items;s.setAttribute('aria-hidden','true');parent.append(s);};slot(0);
    for(const [index,c] of items.entries()){
      const wrap=node('div',undefined,'editable-component'+(design.selected===c.id?' selected':'')+(c.type==='section'?' editable-section':''));wrap.dataset.componentId=c.id;
      const pick=()=>{design.selected=c.id;renderPage();};
      const handle=button('⠿',()=>{},'component-drag-handle');handle.title='Drag '+c.id;handle.setAttribute('aria-label','Drag '+c.id);handle.onpointerdown=e=>startComponentDrag(e,{id:c.id},handle);wrap.append(handle);
      const hit=node('div',undefined,'component-hit');hit.tabIndex=0;hit.setAttribute('role','button');hit.setAttribute('aria-label','Edit '+window.rebecaCanvas.names[c.type]+' '+c.id);hit.onclick=e=>{e.stopPropagation();pick();};hit.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();pick();}};
      if(c.type==='section'){
        hit.classList.add('section-heading');hit.append(node('span','▤  Section'),node('span',c.children.length+' blocks','section-count'));wrap.append(hit);
        const children=node('div',undefined,'component-list section-children');renderComponents(children,c.children);wrap.append(children);
      }else{const preview=window.rebecaCanvas.render(c);preview.inert=true;hit.append(preview);wrap.append(hit);}
      const meta=node('div',undefined,'component-meta');meta.append(node('code',c.id));if(c.type==='button'){const target=button('→ '+c.next,()=>{const workflow=design.owner;select('flow',workflow);design.selected=c.next;renderGraph();},'component-flow-link');meta.append(target);}else meta.append(node('span',window.rebecaCanvas.names[c.type]));wrap.append(meta);parent.append(wrap);slot(index+1);
    }
  }
  function moveComponent(id,target,index){
    const found=findComponent(id);if(!found)return false;
    if(found.c.type==='section'){let descendant=false;walk(found.c.children,(c,items)=>{if(items===target)descendant=true;});if(target===found.c.children||descendant){notice('A section cannot be moved inside itself.',true);return false;}}
    if(found.items!==target&&found.items.length===1){notice('A page or section needs at least one block. Move another block in first.',true);return false;}
    const depthOf=(items,level=0)=>{if(items===target)return level;for(const c of items)if(c.type==='section'){const d=depthOf(c.children,level+1);if(d!==undefined)return d;}};
    const height=c=>c.type==='section'?1+Math.max(0,...c.children.map(height)):0;
    if((depthOf(componentList())||0)+height(found.c)>4){notice('Sections can be nested at most four levels.',true);return false;}
    if(target!==found.items&&target.length>=100){notice('This container already has 100 components.',true);return false;}
    const at=found.items===target&&found.index<index?index-1:index;if(found.items===target&&found.index===at)return false;
    found.items.splice(found.index,1);target.splice(at,0,found.c);changed();design.selected=id;renderPage();return true;
  }
  function startComponentDrag(e,payload,handle){
    if(state.draft.archived||e.button!==0)return;e.preventDefault();e.stopPropagation();
    const ghost=node('div',window.rebecaCanvas.names[payload.kind]||findComponent(payload.id)?.c.label||payload.id,'designer-drag-ghost');document.body.append(ghost);let target=null,moved=false;
    handle.setPointerCapture(e.pointerId);document.body.classList.add('component-dragging');
    const move=event=>{moved=true;ghost.style.left=event.clientX+16+'px';ghost.style.top=event.clientY+12+'px';target?.classList.remove('drop-active');const under=document.elementFromPoint(event.clientX,event.clientY);target=under?.closest('.component-drop-slot');if(!target){const list=under?.closest('.component-list');const slots=[...(list?.children||[])].filter(el=>el.classList.contains('component-drop-slot'));let distance=Infinity;for(const slot of slots){const r=slot.getBoundingClientRect(),d=Math.hypot(event.clientX-r.x-r.width/2,event.clientY-r.y-r.height/2);if(d<distance){target=slot;distance=d;}}}target?.classList.add('drop-active');};
    const finish=event=>{handle.removeEventListener('pointermove',move);handle.removeEventListener('pointerup',finish);handle.removeEventListener('pointercancel',cancel);ghost.remove();document.body.classList.remove('component-dragging');target?.classList.remove('drop-active');if(!moved)return;const suppress=click=>{click.preventDefault();click.stopImmediatePropagation();};handle.addEventListener('click',suppress,{once:true,capture:true});setTimeout(()=>handle.removeEventListener('click',suppress,true),300);if(target){const items=target._items,index=Number(target.dataset.dropIndex);if(payload.id)moveComponent(payload.id,items,index);else addComponent(items,payload.kind,index);}else notice('Drop between blocks or inside a section.');};
    const cancel=()=>{target=null;finish({});};handle.addEventListener('pointermove',move);handle.addEventListener('pointerup',finish);handle.addEventListener('pointercancel',cancel);
  }
  function addComponent(items,kind,index=items.length){
    if(items.length>=100){notice('A container supports at most 100 components.',true);return;}
    const id=unique(kind.replaceAll('_','-'),allIds());let c={id,type:kind};
    if(kind==='text')c.text='New text';
    else if(kind==='section')c.children=[{id:unique(id+'-text',allIds()),type:'text',text:'Section text'}];
    else if(kind==='chip')c.value='ent_example';
    else if(kind==='table'){c.name='Results';c.data_frame_id='dset_example';}
    else {c.label='New '+kind.replaceAll('_',' ');if(kind==='button'){
      c.next=design.definition.workflows[design.owner].start;
    }else if(kind.startsWith('select'))c.options=['Option 1','Option 2'];else if(kind.startsWith('entity_search'))c.entity_type='plate';else if(kind.startsWith('dropdown'))c.dropdown_id='sfs_example';else if(kind==='file_upload'){c.file_types=['.csv'];c.max_files=1;}}
    items.splice(index,0,c);design.selected=c.id;changed();renderPage();
  }
  function editComponent(c,items,index){
    const box=$('designInspector');box.replaceChildren(node('span',window.rebecaCanvas.names[c.type],'inspector-kicker'),node('h3',c.id));const form=node('form');
    const advanced=node('details',undefined,'property-advanced');advanced.append(node('summary','Advanced'));const id=field(advanced,'Component ID',c.id);const label=c.type==='section'?null:c.type==='text'?area(form,'Text / Markdown',c.text):field(form,c.type==='chip'?'Entity ID':'Label',c.value??c.label??c.name??'');
    let options,entity,bind,binding,reference,fileTypes,maxFiles;
    if(c.type.startsWith('select'))options=area(form,'Options · one per line',c.options.join('\n'));
    if(c.type.startsWith('entity_search'))entity=field(form,'Entity type',c.entity_type,state.reference.definition.entity_types);
    if(['text','chip'].includes(c.type))bind=field(advanced,'Bind to state key (optional)',c.bind||'');
    if(c.type.startsWith('dropdown'))reference=field(form,'Benchling dropdown ID',c.dropdown_id);
    if(c.type==='table')reference=field(form,'Existing data frame ID',c.data_frame_id);
    if(c.type==='file_upload'){fileTypes=area(form,'File extensions · one per line',c.file_types.join('\n'));maxFiles=field(form,'Maximum files (1–10)',c.max_files);}
    if(c.type==='button')binding=field(form,'Next workflow step',c.next,Object.keys(design.definition.workflows[design.owner].nodes));
    const apply=node('button','Apply properties','primary');apply.type='submit';form.append(apply);
    form.onsubmit=e=>{e.preventDefault();try{if(!id.value.trim())throw new Error('Supply a component ID.');if(id.value!==c.id&&allIds().includes(id.value))throw new Error('Component ID already exists.');const oldId=c.id;c.id=id.value.trim();for(const f of Object.values(graphs()))for(const n of Object.values(f.nodes))for(const key of ['inputs','outputs'])if(n[key])for(const v of Object.values(n[key]))if(v&&typeof v==='object'&&v.input===oldId)v.input=c.id;design.selected=c.id;if(c.type==='text')c.text=label.value;else if(c.type==='chip')c.value=label.value;else if(c.type==='table')c.name=label.value;else if(c.type!=='section')c.label=label.value;if(reference)c[c.type==='table'?'data_frame_id':'dropdown_id']=reference.value;if(fileTypes){c.file_types=fileTypes.value.split('\n').filter(Boolean);c.max_files=Number(maxFiles.value);}if(options)c.options=options.value.split('\n').filter(Boolean);if(entity)c.entity_type=entity.value;if(bind){if(bind.value)c.bind=bind.value;else delete c.bind;}if(binding)c.next=binding.value;changed();render();}catch(e){notice(e.message,true);}};
    const moves=node('div',undefined,'component-moves');moves.append(node('h4','Position'));
    const target=field(moves,'Container', 'root', [{value:'root',label:'Page'}]);
    let parentId='root';walk(componentList(),other=>{if(other.type==='section'&&other!==c){const o=node('option',other.id);o.value=other.id;target.append(o);}if(other.type==='section'&&other.children===items)parentId=other.id;});target.value=parentId;
    moves.append(button('Move into container',()=>{const list=target.value==='root'?componentList():findComponent(target.value)?.c.children;if(list)moveComponent(c.id,list,list.length);}),button('Move earlier',()=>moveComponent(c.id,items,Math.max(0,index-1))),button('Move later',()=>moveComponent(c.id,items,Math.min(items.length,index+2))));
    advanced.append(moves);form.insertBefore(advanced,apply);box.append(form,button('Remove component',()=>{if(items.length===1){notice('Pages and sections need at least one component.',true);return;}items.splice(index,1);design.selected=null;changed();render();},'text-button danger'));lockInspector();
  }
  function lockInspector(){const box=$('designInspector');box.hidden=false;$('designPane').classList.add('inspector-open');const head=node('div',undefined,'inspector-top');head.append(node('span','Properties'),button('×',closeInspector,'inspector-close'));head.lastChild.setAttribute('aria-label','Close properties');box.prepend(head);if(state.draft.archived)box.querySelectorAll('button,input,select,textarea').forEach(el=>{el.disabled=!el.matches('.inspector-close,.flow-open');});}
  function updateDesignerActions(){const archived=!!state.draft?.archived;$('designPane').querySelectorAll('button,input,select,textarea').forEach(el=>{const inspect=el.id==='designObject'||el.matches('.inspector-close,.flow-open,.breadcrumb-link,.quiet-button')||el.closest('#designViewTools');el.disabled=state.busy||(archived&&!inspect);});$('designPane').querySelectorAll('.workbench-menu summary').forEach(el=>{el.inert=state.busy||archived;});$('designNav').querySelectorAll('.new-object-menu').forEach(el=>el.hidden=archived);}

  function svg(tag,attrs={},text){const el=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))el.setAttribute(k,String(v));if(text!==undefined)el.textContent=text;return el;}
  function layoutKey(){
    const flow=graphs()[design.id];
    const shape=Object.entries(flow.nodes).map(([id,n])=>[id,n.type,nodePorts(n).map(p=>[p,portTarget(n,p)])]);
    return 'rebeca:graph-layout:'+JSON.stringify([$('workspaceName').textContent,state.draft.workflow_id,design.id,flow.start,shape]);
  }
  function browserPositions(){
    try{
      if(document.body.hasAttribute('data-external-session'))return {};
      const saved=JSON.parse(sessionStorage.getItem(layoutKey())||'{}'),nodes=graphs()[design.id].nodes;
      if(!saved||typeof saved!=='object'||Array.isArray(saved))return {};
      return Object.fromEntries(Object.entries(saved).filter(([id,p])=>Object.hasOwn(nodes,id)&&p&&typeof p==='object'&&['x','y'].every(k=>Number.isFinite(p[k])&&p[k]>=0&&p[k]<=10000)));
    }catch{return {};}
  }
  function rememberPositions(){
    try{if(!document.body.hasAttribute('data-external-session'))sessionStorage.setItem(layoutKey(),JSON.stringify(design.layout[design.id]||{}));}catch{}
  }
  function automaticPositions(flow){
    const ids=Object.keys(flow.nodes),incoming=new Map(ids.map(id=>[id,0])),ranks=new Map(ids.map(id=>[id,0]));
    const targets=n=>nodePorts(n).map(p=>portTarget(n,p)).filter(id=>incoming.has(id));
    for(const n of Object.values(flow.nodes))for(const id of targets(n))incoming.set(id,incoming.get(id)+1);
    const queue=[flow.start],seen=new Set(queue);ranks.set(flow.start,0);
    for(let i=0;i<queue.length;i++){const id=queue[i];for(const target of targets(flow.nodes[id]))if(!seen.has(target)){seen.add(target);ranks.set(target,ranks.get(id)+1);queue.push(target);}}
    const rows=new Map(),points={};
    for(const id of [...queue,...ids.filter(id=>!seen.has(id))]){const rank=ranks.get(id),row=rows.get(rank)||0;points[id]={x:55+rank*350,y:45+row*470};rows.set(rank,row+1);}
    return points;
  }
  function connectNodes(source,port,target){
    const flow=graphs()[design.id],old=portTarget(flow.nodes[source],port);setPort(flow.nodes[source],port,target);
    const visited=new Set(),active=new Set();function cyclic(id){const n=flow.nodes[id];if(!n||n.type==='screen'||visited.has(id))return false;if(active.has(id))return true;active.add(id);for(const p of nodePorts(n))if(cyclic(portTarget(n,p)))return true;active.delete(id);visited.add(id);return false;}
    if(Object.keys(flow.nodes).some(cyclic)){setPort(flow.nodes[source],port,old);notice('A loop must pass through a screen that waits for user input.',true);design.connecting=null;renderGraph();return;}
    design.connecting=null;changed();renderGraph();
  }
  function addNode(kind){
    const flow=graphs()[design.id],id=unique(kind,Object.keys(flow.nodes)),next=flow.start;let value={type:kind};
    if(kind==='action'){if(!Object.keys(design.definition.actions).length){notice('Declare a Python action in Code first.',true);return;}value={...value,action:Object.keys(design.definition.actions)[0],next};}
    if(kind==='branch')value={...value,value:{state:'valid'},equals:true,then:next,else:next};
    if(kind==='subflow'){const target=Object.keys(design.definition.subflows||{}).find(n=>n!==design.id);if(!target){notice('Create a reusable subflow first.',true);return;}const contract=graphs()[target];value={...value,flow:target,inputs:Object.fromEntries((contract.inputs||[]).map(k=>[k,{literal:null}])),outputs:Object.fromEntries((contract.outputs||[]).map(k=>[k,k])),next};}
    if(kind==='screen')value={...value,name:'New screen',components:[{id:unique(design.id+'-'+id+'-title',allIds()),type:'text',text:'New screen'}]};
    if(kind==='workflow')value.workflow=Object.keys(design.definition.workflows).find(n=>n!==design.id)||design.id;
    if(kind==='end')value.outputs=Object.fromEntries((flow.outputs||[]).map(k=>[k,{state:k}]));flow.nodes[id]=value;changed();design.selected=id;renderGraph();editNode(id);
  }
  function renderGraph(){
    viewportEvents?.abort();viewportEvents=new AbortController();
    renderNav();const flow=graphs()[design.id],toolbar=$('designToolbar'),surface=$('designSurface');toolbar.replaceChildren();
    const oldViewport=surface.querySelector('.flow-viewport'),oldStage=surface.querySelector('.flow-stage');
    const scroll=oldViewport?.dataset.graphId===design.id&&typeof design.zoom==='number'?{left:surface.scrollLeft-oldStage.offsetLeft,top:surface.scrollTop-oldViewport.offsetTop-oldStage.offsetTop}:null;
    const add=popover('+ Add step','insert-menu node-menu');for(const [kind,label] of [...(isWorkflow()?[['screen','Screen']]:[]),['action','Python action'],['branch','Condition'],['subflow','Reusable subflow'],...(isWorkflow()?[['workflow','Switch workflow']]:[['end','Return values']])])add.panel.append(button(label,()=>addNode(kind)));toolbar.append(add.menu,button(isWorkflow()?'Workflow settings':'Subflow settings',editFlow,'quiet-button'));
    const zoom=node('div',undefined,'graph-zoom');zoom.append(button('−',()=>setZoom(design.zoom-.15)),button('',()=>setZoom(1)),button('+',()=>setZoom(design.zoom+.15)));
    ['Zoom out','Reset zoom to 100%','Zoom in'].forEach((label,i)=>{zoom.children[i].title=label;zoom.children[i].setAttribute('aria-label',label);});
    const tools=$('designViewTools');tools.hidden=false;tools.replaceChildren(zoom,button('Fit',()=>{design.zoom=null;renderGraph();}),button('Auto layout',()=>{delete design.layout[design.id];try{sessionStorage.removeItem(layoutKey());}catch{}renderGraph();}));
    surface.className='design-surface graph-surface';surface.replaceChildren();
    const help=node('div',undefined,'graph-guide');help.append(node('span',design.connecting?'Choose the destination for '+portName(flow.nodes[design.connecting.node],design.connecting.port):'Drag cards to arrange · drag a port to connect'));
    if(design.connecting)help.append(button('Cancel',()=>{design.connecting=null;renderGraph();}));surface.append(help);
    design.layout[design.id]??=browserPositions();const positions=design.layout[design.id],entries=Object.entries(flow.nodes),points=automaticPositions(flow);for(const [id,p] of Object.entries(positions))if(Object.hasOwn(points,id))points[id]={...p};
    let width=Math.max(850,...Object.values(points).map(p=>p.x+350)),height=Math.max(580,...Object.values(points).map(p=>p.y+470));
    if(design.zoom==='width')design.zoom=Math.max(.25,Math.min(1,(surface.clientWidth-60)/width));
    if(design.zoom===null)design.zoom=Math.max(.25,Math.min(1,(surface.clientWidth-60)/width,(surface.clientHeight-60)/height));zoom.children[1].textContent=Math.round(design.zoom*100)+'%';
    const viewport=node('div',undefined,'flow-viewport'),stage=node('div',undefined,'flow-stage');viewport.dataset.graphId=design.id;
    // Space around the graph keeps the point under the cursor fixed even when zooming out.
    const paddingX=surface.clientWidth,paddingY=surface.clientHeight;
    stage.style.left=paddingX+'px';stage.style.top=paddingY+'px';stage.style.width=width+'px';stage.style.height=height+'px';
    function sizeViewport(){viewport.style.width=width*design.zoom+2*paddingX+'px';viewport.style.height=height*design.zoom+2*paddingY+'px';stage.style.transform='scale('+design.zoom+')';zoom.children[1].textContent=Math.round(design.zoom*100)+'%';}
    sizeViewport();viewport.append(stage);surface.append(viewport);
    surface.scrollLeft=paddingX+(scroll?.left||0);surface.scrollTop=viewport.offsetTop+paddingY+(scroll?.top||0);
    function setZoom(value,clientX,clientY){
      const next=Math.max(.25,Math.min(1.6,value));if(!Number.isFinite(next)||next===design.zoom)return;
      const bounds=surface.getBoundingClientRect(),rect=stage.getBoundingClientRect();
      clientX??=bounds.left+surface.clientLeft+surface.clientWidth/2;clientY??=bounds.top+surface.clientTop+surface.clientHeight/2;
      const x=(clientX-rect.left)/design.zoom,y=(clientY-rect.top)/design.zoom;
      design.zoom=next;sizeViewport();
      const updated=stage.getBoundingClientRect();surface.scrollLeft+=updated.left+x*next-clientX;surface.scrollTop+=updated.top+y*next-clientY;
    }
    const eventOptions={passive:false,signal:viewportEvents.signal};let gestureScale=null;
    surface.addEventListener('wheel',e=>{
      if(!e.ctrlKey&&!e.metaKey)return;
      e.preventDefault();if(gestureScale!==null)return;
      const unit=e.deltaMode===1?16:e.deltaMode===2?surface.clientHeight:1;
      setZoom(design.zoom*Math.exp(-e.deltaY*unit*.002),e.clientX,e.clientY);
    },eventOptions);
    // Safari delivers trackpad pinches as gesture events rather than Ctrl+wheel.
    surface.addEventListener('gesturestart',e=>{e.preventDefault();gestureScale=e.scale;},eventOptions);
    surface.addEventListener('gesturechange',e=>{e.preventDefault();if(gestureScale>0&&e.scale>0)setZoom(design.zoom*e.scale/gestureScale,e.clientX,e.clientY);gestureScale=e.scale;},eventOptions);
    surface.addEventListener('gestureend',e=>{e.preventDefault();gestureScale=null;},eventOptions);
    const graph=svg('svg',{width,height,class:'flow-edges','aria-hidden':true});const defs=svg('defs');for(const color of ['default','then','else']){const marker=svg('marker',{id:'flowArrow-'+color,markerWidth:8,markerHeight:8,refX:7,refY:4,orient:'auto'});marker.append(svg('path',{d:'M0 0 L8 4 L0 8',class:'flow-arrow-'+color}));defs.append(marker);}graph.append(defs);const edges=svg('g');graph.append(edges);stage.append(graph);
    const cards=new Map();
    const portsFor=nodePorts;
    function anchor(id,port){const card=cards.get(id),p=points[id],h=card?.offsetHeight||140;return {x:p.x+(port?card.offsetWidth:0),y:p.y+(port==='then'?65:port==='else'?105:port?.startsWith('button:')?h-22-(nodePorts(graphs()[design.id].nodes[id]).length-1-nodePorts(graphs()[design.id].nodes[id]).indexOf(port))*28:h/2)};}
    function curve(a,b){if(b.x<=a.x){const lane=Math.max(a.y,b.y)+70;return `M ${a.x} ${a.y} C ${a.x+55} ${a.y}, ${a.x+55} ${lane}, ${a.x} ${lane} L ${b.x-35} ${lane} C ${b.x-70} ${lane}, ${b.x-70} ${b.y}, ${b.x} ${b.y}`;}return `M ${a.x} ${a.y} C ${a.x+Math.max(65,Math.abs(b.x-a.x)*.45)} ${a.y}, ${b.x-Math.max(65,Math.abs(b.x-a.x)*.45)} ${b.y}, ${b.x} ${b.y}`;}
    function drawEdges(){edges.replaceChildren();for(const [id,n] of entries)for(const port of portsFor(n)){const target=portTarget(n,port);if(!points[target])continue;const a=anchor(id,port),b=anchor(target),color=['then','else'].includes(port)?port:'default';edges.append(svg('path',{d:curve(a,b),class:'flow-wire wire-'+color,'marker-end':'url(#flowArrow-'+color+')'}));if(['then','else'].includes(port)){edges.append(svg('text',{x:a.x+18,y:a.y-10,class:'wire-label wire-label-'+port},port==='then'?'Yes':'No'));}}}
    function portDrag(e,id,port,handle){
      if(state.draft.archived||e.button!==0)return;e.stopPropagation();e.preventDefault();let moved=false;handle.setPointerCapture(e.pointerId);const ghost=svg('path',{class:'flow-wire flow-wire-draft'});graph.append(ghost);let highlighted;
      const move=event=>{moved=true;const rect=stage.getBoundingClientRect(),a=anchor(id,port),b={x:(event.clientX-rect.left)/design.zoom,y:(event.clientY-rect.top)/design.zoom};ghost.setAttribute('d',curve(a,b));highlighted?.classList.remove('connect-target');highlighted=document.elementFromPoint(event.clientX,event.clientY)?.closest('.flow-card');highlighted?.classList.add('connect-target');};
      const done=event=>{handle.removeEventListener('pointermove',move);handle.removeEventListener('pointerup',done);handle.removeEventListener('pointercancel',cancel);ghost.remove();highlighted?.classList.remove('connect-target');const target=document.elementFromPoint(event.clientX,event.clientY)?.closest('.flow-card')?.dataset.nodeId;if(moved&&target)connectNodes(id,port,target);else if(!moved){design.connecting={node:id,port};renderGraph();}};
      const cancel=()=>{ghost.remove();highlighted?.classList.remove('connect-target');handle.removeEventListener('pointermove',move);handle.removeEventListener('pointerup',done);handle.removeEventListener('pointercancel',cancel);};handle.addEventListener('pointermove',move);handle.addEventListener('pointerup',done);handle.addEventListener('pointercancel',cancel);
    }
    const info={action:['ƒ','Python action'],branch:['⑂','Condition'],subflow:['⌘','Reusable computation'],screen:['▤','Screen · waits for input'],workflow:['↗','Switch workflow'],end:['↩','Return']};
    for(const [id,n] of entries){
      const p=points[id],card=node('article',undefined,'flow-card flow-'+n.type+(design.selected===id?' selected':''));card.dataset.nodeId=id;card.style.left=p.x+'px';card.style.top=p.y+'px';card.tabIndex=0;card.setAttribute('role','button');card.setAttribute('aria-label','Edit node '+id+' '+n.type);cards.set(id,card);
      const head=node('div',undefined,'flow-card-heading');head.append(node('span',info[n.type][0],'flow-node-icon'),node('span',info[n.type][1]),node('span',flow.start===id?'START':'⠿','flow-start'));card.append(head);
      const body=node('div',undefined,'flow-card-body');body.append(node('strong',id,'flow-node-title'));
      if(n.type==='screen'){
        body.append(node('span',n.name||id,'flow-node-description'));const preview=node('div',undefined,'flow-page-preview');preview.inert=true;for(const c of n.components.slice(0,3))preview.append(window.rebecaCanvas.render(c));body.append(preview,button('Edit screen ↗',()=>select('page',id,design.id),'flow-open'));
        for(const c of screenButtons(n))body.append(node('div',c.label+' → '+c.next,'screen-event-label'));
      }else if(n.type==='workflow'){body.append(button((design.definition.workflows[n.workflow]?.name||n.workflow)+' ↗',()=>select('flow',n.workflow),'flow-open'));
      }else if(n.type==='branch'){body.append(node('code',Object.entries(n.value).map(([k,v])=>k+'.'+JSON.stringify(v)).join('')+' = '+JSON.stringify(n.equals),'flow-condition'));body.append(node('span','Yes → '+n.then+'\nNo → '+n.else,'flow-node-description'));}
      else if(n.type==='action'){body.append(node('code',n.action+'(ctx)','flow-code'),node('span',design.definition.actions[n.action]||'Python source','flow-node-description'));}
      else if(n.type==='subflow'){body.append(button(n.flow+' ↗',()=>select('flow',n.flow),'flow-open'));const inputs=Object.keys(n.inputs||{}),outputs=Object.keys(n.outputs||{});body.append(node('span',inputs.length+' inputs · '+outputs.length+' outputs','flow-node-description'));}
      else body.append(node('span',Object.keys(n.outputs||{}).length+' returned values','flow-node-description'));
      card.append(body);const inlet=node('span',undefined,'flow-port flow-inlet');inlet.title='Incoming connection';card.append(inlet);
      for(const port of portsFor(n)){const handle=button('',()=>{},'flow-port flow-output port-'+port);handle.title='Connect '+port+' from '+id;handle.setAttribute('aria-label','Connect '+(port.startsWith('button:')?screenButtons(n).find(c=>c.id===port.slice(7)).label:port)+' from '+id);if(port.startsWith('button:')){handle.style.top='auto';handle.style.transform='none';handle.style.bottom=(16+(portsFor(n).length-1-portsFor(n).indexOf(port))*28)+'px';}handle.onpointerdown=e=>portDrag(e,id,port,handle);handle.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();design.connecting={node:id,port};renderGraph();}};card.append(handle);}
      function activate(){if(design.connecting)connectNodes(design.connecting.node,design.connecting.port,id);else{design.selected=id;cards.forEach((c,key)=>c.classList.toggle('selected',key===id));editNode(id);}}
      card.onclick=e=>{if(moved){moved=false;return;}if(e.target.closest('button'))return;activate();};card.onkeydown=e=>{if(e.target!==card)return;if(e.key==='Enter'||e.key===' '){e.preventDefault();activate();}};
      let drag,moved=false;head.onpointerdown=e=>{if(state.draft.archived||e.button!==0)return;e.preventDefault();e.stopPropagation();moved=false;drag={x:e.clientX,y:e.clientY,start:{...p}};head.setPointerCapture(e.pointerId);};
      head.onpointermove=e=>{if(!drag)return;const dx=(e.clientX-drag.x)/design.zoom,dy=(e.clientY-drag.y)/design.zoom;if(Math.abs(dx)+Math.abs(dy)>4)moved=true;if(!moved)return;card.classList.add('dragging');p.x=Math.max(15,Math.min(width-card.offsetWidth-20,drag.start.x+dx));p.y=Math.max(15,Math.min(height-card.offsetHeight-20,drag.start.y+dy));card.style.left=p.x+'px';card.style.top=p.y+'px';drawEdges();};
      head.onpointerup=e=>{if(!drag)return;e.stopPropagation();drag=null;card.classList.remove('dragging');if(moved){design.layout[design.id]??={};design.layout[design.id][id]={x:Math.round(p.x),y:Math.round(p.y)};rememberPositions();}else activate();};head.onpointercancel=()=>{drag=null;card.classList.remove('dragging');};stage.append(card);
    }
    drawEdges();requestAnimationFrame(()=>{if(surface.contains(stage))drawEdges();});if(design.selected&&flow.nodes[design.selected])editNode(design.selected);
    let pan;surface.onpointerdown=e=>{if(e.button!==0||e.target.closest('.flow-card,.graph-guide'))return;pan={x:e.clientX,y:e.clientY,left:surface.scrollLeft,top:surface.scrollTop};surface.setPointerCapture(e.pointerId);};surface.onpointermove=e=>{if(pan){surface.scrollLeft=pan.left+pan.x-e.clientX;surface.scrollTop=pan.top+pan.y-e.clientY;}};surface.onpointerup=surface.onpointercancel=()=>{pan=null;};updateDesignerActions();
  }
  function editFlow(){
    design.selected=null;const workflow=isWorkflow(),flow=graphs()[design.id],box=$('designInspector');box.replaceChildren(node('h3',workflow?'Workflow settings':'Reusable subflow contract'));const form=node('form');
    const name=workflow?field(form,'Workflow name',flow.name||design.id):null,start=field(form,workflow?'Start screen':'Entry node',flow.start,Object.keys(flow.nodes).filter(id=>!workflow||flow.nodes[id].type==='screen'));
    const inputs=workflow?null:area(form,'Input names · one per line',(flow.inputs||[]).join('\n')),outputs=workflow?null:area(form,'Output names · one per line',(flow.outputs||[]).join('\n'));const save=node('button','Apply settings','primary');form.append(save);form.onsubmit=e=>{e.preventDefault();flow.start=start.value;if(name)flow.name=name.value.trim()||design.id;if(inputs){flow.inputs=inputs.value.split('\n').filter(Boolean);flow.outputs=outputs.value.split('\n').filter(Boolean);}changed();render();};box.append(form);
    if(workflow&&design.id!==design.definition.initial_workflow)box.append(button('Set as start workflow',()=>{design.definition.initial_workflow=design.id;changed();render();}));
    box.append(button(workflow?'Remove workflow':'Remove subflow',()=>{const id=design.id;if(id===design.definition.initial_workflow||Object.values(graphs()).some(f=>Object.values(f.nodes).some(n=>n.flow===id||n.workflow===id))){notice('Choose another start workflow and remove references first.',true);return;}delete (workflow?design.definition.workflows:design.definition.subflows)[id];delete design.layout[id];changed();select('flow',design.definition.initial_workflow);},'text-button danger'),node('p',workflow?'Screens belong to this workflow. Buttons resume at their connected steps.':'Subflows return explicit outputs and cannot contain screens.','muted'));lockInspector();
  }
  function editNode(id){
    const flow=graphs()[design.id],value=flow.nodes[id],box=$('designInspector');box.replaceChildren(node('h3',id),badge(value.type));const form=node('form');const controls={};
    if(value.type==='action')controls.action=field(form,'Python action',value.action,Object.keys(design.definition.actions));
    if(value.type==='screen'){box.append(button('Edit screen',()=>select('page',id,design.id),'flow-open'));}if(value.type==='workflow')controls.workflow=field(form,'Destination workflow',value.workflow,Object.keys(design.definition.workflows));
    if(value.type==='branch'){controls.source=field(form,'Condition source',Object.keys(value.value)[0],['state','input','param','literal']);controls.value=field(form,'Key or JSON literal','literal' in value.value?JSON.stringify(value.value.literal):Object.values(value.value)[0]);controls.equals=field(form,'Equals · JSON value',JSON.stringify(value.equals));}
    if(value.type==='subflow'){controls.flow=field(form,'Reusable subflow',value.flow,Object.keys(design.definition.subflows||{}).filter(n=>n!==design.id));controls.inputs=area(form,'Input bindings · JSON',value.inputs);controls.outputs=area(form,'Output name → state key · JSON',value.outputs);}
    if(value.type==='end')controls.outputs=area(form,'Returned bindings · JSON',value.outputs);
    for(const port of nodePorts(value)){controls[port]=field(form,port.startsWith('button:')?screenButtons(value).find(c=>c.id===port.slice(7)).label+' → next step':port,portTarget(value,port),Object.keys(flow.nodes));form.append(button('Connect '+port+' on graph',()=>{design.connecting={node:id,port};renderGraph();}));}
    const save=node('button','Apply node','primary');save.type='submit';form.append(save);form.onsubmit=e=>{e.preventDefault();try{const edited=clone(value);for(const [key,control] of Object.entries(controls)){if(['source','value'].includes(key))continue;if(key.startsWith('button:'))setPort(edited,key,control.value);else edited[key]=['inputs','outputs','equals'].includes(key)?JSON.parse(control.value):control.value;}if(controls.source)edited.value={[controls.source.value]:controls.source.value==='literal'?JSON.parse(controls.value.value):controls.value.value};flow.nodes[id]=edited;changed();renderGraph();editNode(id);}catch(e){notice('Invalid node properties: '+e.message,true);}};
    box.append(form,button('Remove node',()=>{if(flow.start===id||Object.values(flow.nodes).some(n=>nodePorts(n).some(p=>portTarget(n,p)===id))){notice('Reconnect incoming edges and change the start node before removing this node.',true);return;}delete flow.nodes[id];if(design.layout[design.id])delete design.layout[design.id][id];changed();render();},'text-button danger'));lockInspector();
  }
  async function load(){
    if(state.dirty){notice('Save or discard source changes before opening the designer.',true);return false;}
    if(design.dirty)return true;
    const result=await api(path(state.draft.workflow_id,'/design'));
    if(result.version!==state.draft.version)throw new Error('Draft changed in another client. Reload before designing.');
    if(result.definition.schema_version!==3){$('designSurface').replaceChildren(node('p','Create a workflow project to use this designer. This draft uses the retired page/flow authoring model.','callout'));$('designNav').replaceChildren();$('designToolbar').replaceChildren();$('designInspector').replaceChildren();closeInspector();$('designViewTools').hidden=true;return false;}
    selectTab('design');design.zoom='width';design.definition=result.definition;design.layout={};design.version=result.version;design.id=result.definition.initial_workflow;design.owner=design.id;design.kind='flow';design.selected=null;$('saveState').textContent='Saved';render();return true;
  }
  async function save(){if(!design.dirty||state.draft.archived)return;const {kind,id,owner:workflow}=design;const result=await api(path(state.draft.workflow_id,'/design'),'PUT',{expected_version:design.version,definition:design.definition});clear();await openWorkflow(result.workflow_id);if(design.definition&&(kind==='page'?design.definition.workflows[workflow]?.nodes[id]:graphs()[id]))select(kind,id,workflow);await loadOverview();notice('Changes saved.');}
  async function loadProjects(){
    const external=document.body.hasAttribute('data-external-session'),features=window.rebecaTransport?.features||{};
    state.projectsEnabled=!external||features.projectTags===true;
    const designerAvailable=!external||features.applicationDesigner===true,gitAvailable=!external||features.gitSync===true;
    $('designTab').hidden=!designerAvailable;$('gitTab').hidden=!state.projectsEnabled&&!gitAvailable;$('previewPage').hidden=!designerAvailable;$('createTagsLabel').hidden=!state.projectsEnabled;$('tagsForm').hidden=!state.projectsEnabled;
  }
  $('projectTags').oninput=()=>{state.tagsDirty=true;updateActions();$('dirtyBadge').hidden=false;$('saveTags').disabled=state.draft.archived;};
  $('tagsForm').onsubmit=e=>{e.preventDefault();task(async()=>{
    if(state.dirty||design.dirty)throw new Error('Save source and design changes before saving tags.');
    const result=await api(path(state.draft.workflow_id,'/draft'),'PUT',{expected_version:state.draft.version,tags:readTags($('projectTags').value)});
    await openWorkflow(result.workflow_id);await loadOverview();await loadGit();selectTab('git');notice('Project tags saved.');
  });};
  async function loadGit(){
    if(!state.tagsDirty)$('projectTags').value=(state.draft.tags||[]).join(', ');$('projectTags').disabled=!!state.draft?.archived;$('saveTags').disabled=!state.tagsDirty||state.draft.archived;const box=$('gitContent');box.replaceChildren();gitPreview=null;
    try{gitPreview=await api(path(state.draft.workflow_id,'/git'));}catch(e){if(['not_found','unsupported'].includes(e.code)){box.append(node('h3','Link a Git source'),node('p','Use the project CLI to import an application or link an existing checkout. Then review and sync exact commits here.','muted'),node('pre','rebeca project --state-dir <workspace> link '+state.draft.workflow_id+' --version '+state.draft.version+' --repository <checkout> --ref main --subdirectory <app-directory>'));return;}throw e;}
    const p=gitPreview;box.append(node('h3',p.ref+(p.subdirectory?' / '+p.subdirectory:'')),node('p','Imported commit: '+p.base_commit,'git-meta'),node('p','Incoming commit: '+p.incoming_commit,'git-meta'));
    if(p.local_changes)box.append(node('p','This draft contains local edits. Changes to different files can merge; competing changes to the same file require resolution.','callout'));
    if(p.conflicts.length)box.append(node('p','Conflicts: '+p.conflicts.join(', '),'error'));
    box.append(node('pre',p.diff||'No incoming source changes.','git-diff'));
    const actions=node('div',undefined,'heading-actions'),sync=button('Sync reviewed commit',()=>task(async()=>{if(state.dirty||design.dirty)throw new Error('Save or export your browser edits before syncing.');const result=await api(path(state.draft.workflow_id,'/git/sync'),'POST',{expected_version:p.version,expected_commit:p.incoming_commit});await openWorkflow(result.workflow_id);await loadGit();selectTab('git');notice('Source synchronized from Git. Publication and deployment remain separate.');}),'primary');sync.disabled=!!p.conflicts.length||state.draft.archived||state.draft.version!==p.version;
    actions.append(sync,button('Refresh diff',()=>task(loadGit)),button('Export patch',()=>task(async()=>{const result=await api(path(state.draft.workflow_id,'/git/patch'));const blob=new Blob([result.patch],{type:'text/plain'}),url=URL.createObjectURL(blob),a=node('a');a.href=url;a.download=state.draft.workflow_id+'.patch';a.click();URL.revokeObjectURL(url);notice('Patch exported against '+result.base_commit+'.');})));box.append(actions);
  }
  document.addEventListener('click',e=>{const own=e.target.closest('.workbench-menu');document.querySelectorAll('.workbench-menu[open]').forEach(menu=>{if(menu!==own||e.target.closest('.menu-panel button'))menu.open=false;});});
  document.addEventListener('keydown',e=>{if(e.key!=='Escape'||document.body.dataset.view!=='detail')return;const opened=[...document.querySelectorAll('.workbench-menu[open]')];if(opened.length){opened.forEach(menu=>menu.open=false);opened[0].firstChild.focus();}else if(design.connecting){design.connecting=null;renderGraph();}else if(!$('designInspector').hidden)closeInspector();});
  $('designTab').onclick=()=>task(async()=>{if(await load())selectTab('design');else notice('This project uses the single-page schema. Edit it in Code or create a Lab tools project to use Design.');});$('gitTab').onclick=()=>task(async()=>{await loadGit();selectTab('git');});
  window.rebecaDesigner={load,save,clear,updateActions(){
    $('projectTags').disabled=!!state.draft?.archived;$('saveTags').disabled=!state.tagsDirty||!!state.draft?.archived||state.dirty||design.dirty;
    updateDesignerActions();
  },export(){const blob=new Blob([JSON.stringify({workflow_id:state.draft.workflow_id,expected_version:design.version,definition:design.definition},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=node('a');a.href=url;a.download=state.draft.workflow_id+'-unsaved-design.json';a.click();URL.revokeObjectURL(url);notice('Unsaved application definition exported.');},dirty:()=>design.dirty,loadProjects,loadGit,reset(){clear();}};
})();
