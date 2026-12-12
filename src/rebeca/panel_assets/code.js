/* File navigation is browser-local. Closing an editor never removes project source. */
(() => {
  let project=null, active='', opened=[], expanded=new Set(), positions=new Map(), treeFocus='';
  const editor=()=>$('sourceEditor');
  const dirty=path=>state.files[path]!==state.draft?.files[path];
  const basename=path=>path.split('/').pop();
  const languages={python:'Python',yaml:'YAML',toml:'TOML',json:'JSON',text:'Plain text'};

  function fileIcon(path){
    const extension=path.split('.').pop().toLowerCase();
    const [symbol,kind]=({py:['Py','python'],yaml:['Y','yaml'],yml:['Y','yaml'],json:['{}','json'],toml:['#','toml'],md:['M','markdown']})[extension]||['◇','plain'];
    const icon=node('span',symbol,'source-file-icon file-'+kind);icon.setAttribute('aria-hidden','true');return icon;
  }

  function remember(){
    if(active)positions.set(active,{start:editor().selectionStart,end:editor().selectionEnd,top:editor().scrollTop,left:editor().scrollLeft});
  }

  function position(){
    if(!active){$('editorPosition').textContent='';return;}
    const before=editor().value.slice(0,editor().selectionStart),lines=before.split('\n');
    $('editorPosition').textContent='Ln '+lines.length+', Col '+(lines[lines.length-1].length+1);
  }

  function updateSummary(){
    const files=Object.keys(state.files),count=files.filter(dirty).length;
    $('sourceFileSummary').textContent=count?count+' unsaved '+(count===1?'file':'files'):files.length+' project '+(files.length===1?'file':'files');
    $('closedFileEdits').hidden=!count;
  }

  function showFile(){
    state.filename=active;
    const hasFile=!!active;
    $('editorFileView').hidden=!hasFile;$('editorEmpty').hidden=hasFile;
    const text=hasFile?state.files[active]:'';
    if(editor().value!==text)editor().value=text;
    $('editorFilename').textContent=hasFile?active.split('/').join('  ›  '):'';
    $('editorLanguage').textContent=hasFile?(languages[window.rebecaSyntax?.language(active)]||'Plain text'):'Plain text';
    const saved=positions.get(active);
    editor().selectionStart=saved?.start??0;editor().selectionEnd=saved?.end??0;
    updateLineCount();
    editor().scrollTop=saved?.top??0;editor().scrollLeft=saved?.left??0;syncSourceScroll();
    position();updateSummary();updateActions();
  }

  function focusTree(key){
    const rows=[...$('fileList').querySelectorAll('[role="treeitem"]')];
    for(const row of rows)row.tabIndex=row.dataset.key===key?0:-1;
    const row=rows.find(row=>row.dataset.key===key);if(row){treeFocus=key;row.focus({preventScroll:true});}
  }

  function renderTree(){
    const tree=$('fileList'),hadFocus=tree.contains(document.activeElement),root={children:new Map()};
    for(const path of Object.keys(state.files).sort()){
      const parts=path.split('/');let branch=root;
      for(let i=0;i<parts.length;i++){
        const folder=i<parts.length-1,key=(folder?'folder:':'file:')+parts[i];
        if(!branch.children.has(key))branch.children.set(key,{name:parts[i],path:parts.slice(0,i+1).join('/'),folder,children:new Map()});
        branch=branch.children.get(key);
      }
    }
    const build=(branch,parent,depth)=>{
      const entries=[...branch.children.values()].sort((a,b)=>Number(b.folder)-Number(a.folder)||a.name.localeCompare(b.name));
      for(const item of entries){
        const wrap=node('div',undefined,'source-tree-entry'),row=node('button',undefined,'source-tree-item'+(!item.folder&&item.path===active?' active':''));
        row.type='button';row.setAttribute('role','treeitem');row.setAttribute('aria-level',String(depth+1));row.dataset.path=item.path;row.dataset.key=(item.folder?'folder:':'file:')+item.path;row.dataset.kind=item.folder?'folder':'file';row.style.paddingLeft=(12+depth*15)+'px';row.title=item.path;
        const arrow=node('span',item.folder?(expanded.has(item.path)?'⌄':'›'):'','source-tree-arrow');arrow.setAttribute('aria-hidden','true');row.append(arrow);
        if(item.folder){
          row.setAttribute('aria-expanded',String(expanded.has(item.path)));const folderIcon=node('span',undefined,'source-folder-icon');folderIcon.setAttribute('aria-hidden','true');const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 16 16');const outline=document.createElementNS(svg.namespaceURI,'path');outline.setAttribute('d','M1.5 4h5l1.5 2h6.5v7.5h-13z');outline.setAttribute('fill','none');outline.setAttribute('stroke','currentColor');outline.setAttribute('stroke-width','1.2');svg.append(outline);folderIcon.append(svg);row.append(folderIcon,node('span',item.name,'source-tree-name'));
          row.setAttribute('aria-label','Folder '+item.path);
          row.onclick=()=>{treeFocus=row.dataset.key;if(expanded.has(item.path))expanded.delete(item.path);else expanded.add(item.path);renderTree();focusTree(treeFocus);};
        }else{
          row.setAttribute('aria-selected',String(item.path===active));row.setAttribute('aria-label',item.path+(dirty(item.path)?', unsaved changes':''));row.append(fileIcon(item.path),node('span',item.name,'source-tree-name'));
          if(dirty(item.path))row.append(node('span','●','source-dirty-dot'));
          row.onclick=()=>{treeFocus=row.dataset.key;open(item.path);};
        }
        row.tabIndex=-1;wrap.append(row);parent.append(wrap);
        if(item.folder){const group=node('div');group.setAttribute('role','group');group.hidden=!expanded.has(item.path);wrap.append(group);build(item,group,depth+1);}
      }
    };
    tree.replaceChildren();build(root,tree,0);
    const visible=[...tree.querySelectorAll('[role="treeitem"]')].filter(row=>!row.closest('[hidden]'));
    const focus=visible.find(row=>row.dataset.key===treeFocus)||visible.find(row=>row.dataset.path===active)||visible[0];
    if(focus){treeFocus=focus.dataset.key;focus.tabIndex=0;}
    if(hadFocus)focusTree(treeFocus);
    $('explorerProjectName').textContent=state.draft?.name||'Project';
  }

  function renderTabs(){
    const tabs=$('sourceTabs');tabs.replaceChildren();
    for(const path of opened){
      const wrap=node('div',undefined,'source-tab'+(path===active?' active':'')),select=node('button',undefined,'source-tab-select');
      select.type='button';select.setAttribute('role','tab');select.setAttribute('aria-selected',String(path===active));select.setAttribute('aria-controls','editorFileView');select.setAttribute('aria-label',path+(dirty(path)?', unsaved changes':''));select.tabIndex=path===active?0:-1;select.title=path;select.dataset.path=path;select.append(fileIcon(path),node('span',basename(path)));
      if(opened.some(other=>other!==path&&basename(other)===basename(path)))select.append(node('span',path.includes('/')?path.slice(0,path.lastIndexOf('/')):'.','source-tab-directory'));
      if(dirty(path))select.append(node('span','●','source-dirty-dot'));
      select.onclick=()=>{open(path);$('sourceTabs').querySelector('[aria-selected="true"]')?.focus({preventScroll:true});};
      const close=node('button','×','source-tab-close');close.type='button';close.title='Close '+path;close.setAttribute('aria-label','Close '+path);close.tabIndex=path===active?0:-1;close.onclick=()=>closeTab(path);wrap.append(select,close);
      wrap.onauxclick=e=>{if(e.button===1){e.preventDefault();closeTab(path);}};
      tabs.append(wrap);
    }
  }

  function open(path){
    if(!Object.hasOwn(state.files,path))return;
    remember();if(!opened.includes(path))opened.push(path);active=path;
    const parts=path.split('/');for(let i=1;i<parts.length;i++)expanded.add(parts.slice(0,i).join('/'));
    renderTree();renderTabs();showFile();
    const selected=$('sourceTabs').querySelector('[aria-selected="true"]');
    if(document.body.dataset.projectView==='source')selected?.scrollIntoView({block:'nearest',inline:'nearest'});
  }

  function closeTab(path){
    remember();const index=opened.indexOf(path);if(index<0)return;
    opened.splice(index,1);if(active===path)active=opened[Math.min(index,opened.length-1)]||'';
    // Edits stay in state.files even when no editor tab remains open.
    renderTree();renderTabs();showFile();
    const selected=$('sourceTabs').querySelector('[aria-selected="true"]');
    if(selected)selected.focus({preventScroll:true});else $('editorEmpty').focus({preventScroll:true});
  }

  function render(){
    if(project!==state.draft?.workflow_id){project=state.draft?.workflow_id;active='';opened=[];expanded.clear();positions.clear();treeFocus='';}
    opened=opened.filter(path=>Object.hasOwn(state.files,path));if(!opened.includes(active))active=opened[0]||'';
    renderTree();renderTabs();showFile();
  }

  function changed(){
    setDirty(Object.keys(state.files).some(dirty));renderTree();renderTabs();position();updateSummary();
  }

  function saved(){renderTree();renderTabs();updateSummary();}

  $('fileList').onkeydown=e=>{
    const row=e.target.closest('[role="treeitem"]');if(!row)return;
    const visible=[...$('fileList').querySelectorAll('[role="treeitem"]')].filter(item=>!item.closest('[hidden]')),index=visible.indexOf(row),folder=row.dataset.kind==='folder';
    let target;
    if(e.key==='ArrowDown')target=visible[Math.min(visible.length-1,index+1)];
    else if(e.key==='ArrowUp')target=visible[Math.max(0,index-1)];
    else if(e.key==='Home')target=visible[0];else if(e.key==='End')target=visible[visible.length-1];
    else if(e.key==='ArrowRight'&&folder){if(!expanded.has(row.dataset.path)){expanded.add(row.dataset.path);renderTree();}else target=visible[index+1];}
    else if(e.key==='ArrowLeft'){if(folder&&expanded.has(row.dataset.path)){expanded.delete(row.dataset.path);renderTree();focusTree(row.dataset.key);}else{const parent=row.dataset.path.split('/').slice(0,-1).join('/');target=visible.find(item=>item.dataset.key==='folder:'+parent);}}
    else return;
    e.preventDefault();if(target)focusTree(target.dataset.key);
  };
  $('sourceTabs').onkeydown=e=>{
    const tab=e.target.closest('[role="tab"]');if(!tab)return;
    const index=opened.indexOf(tab.dataset.path);let next;
    if(e.key==='ArrowLeft')next=opened[(index+opened.length-1)%opened.length];
    else if(e.key==='ArrowRight')next=opened[(index+1)%opened.length];
    else if(e.key==='Home')next=opened[0];else if(e.key==='End')next=opened[opened.length-1];else return;
    e.preventDefault();open(next);$('sourceTabs').querySelector('[aria-selected="true"]')?.focus();
  };
  $('collapseSourceFolders').onclick=()=>{expanded.clear();renderTree();};
  $('toggleSourceExplorer').onclick=()=>{const hidden=$('sourceWorkspace').classList.toggle('explorer-hidden');$('toggleSourceExplorer').setAttribute('aria-expanded',String(!hidden));};
  $('editorEmpty').tabIndex=-1;
  for(const event of ['click','keyup','select'])editor().addEventListener(event,position);
  window.rebecaCode={render,changed,saved,position,reset(){project=null;active='';opened=[];expanded.clear();positions.clear();treeFocus='';$('fileList').replaceChildren();$('sourceTabs').replaceChildren();state.filename='';editor().value='';$('editorEmpty').hidden=false;$('editorFileView').hidden=true;updateSummary();}};
})();
