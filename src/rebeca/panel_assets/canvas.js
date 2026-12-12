'use strict';
// Inert, local approximations of the supported Canvas blocks. No HTML from source.
(() => {
  const names={text:'Text',button:'Button',text_input:'Text input',select:'Select',select_multi:'Multi-select',entity_search:'Entity search',entity_search_multi:'Multi-entity search',section:'Section',chip:'Entity chip',dropdown:'Registry dropdown',dropdown_multi:'Registry multi-select',file_upload:'File upload',table:'Data table'};
  const symbols={text:'T',button:'↗',text_input:'⌶',select:'⌄',select_multi:'☷',entity_search:'⌕',entity_search_multi:'⌕',section:'▤',chip:'◇',dropdown:'⌄',dropdown_multi:'☷',file_upload:'↥',table:'▦'};
  function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;}
  function inline(parent,text){
    const re=/(\*\*([^*]+)\*\*|`([^`]+)`|_([^_]+)_|\[([^\]]+)\]\(([^)]+)\))/g;let last=0,m;
    while((m=re.exec(text))){parent.append(document.createTextNode(text.slice(last,m.index)));let n;if(m[2])n=el('strong',m[2]);else if(m[3])n=el('code',m[3]);else if(m[4])n=el('em',m[4]);else{n=el('span',m[5],'bc-link');n.title=m[6];}parent.append(n);last=re.lastIndex;}
    parent.append(document.createTextNode(text.slice(last)));
  }
  function markdown(text){const box=el('div',undefined,'bc-markdown');for(const line of String(text||'').split('\n')){const h=line.match(/^(#{1,6})\s+(.+)$/);let n;if(h){n=el('h'+h[1].length);inline(n,h[2]);}else if(/^\s*(---+|\*\*\*+)\s*$/.test(line))n=el('hr');else{n=el('p');inline(n,line||'\u00a0');}box.append(n);}return box;}
  function render(c){
    const box=el('div',undefined,'bc-block bc-kind-'+c.type);box.dataset.renderType=c.type;
    const label=c.label||'',multi=c.type.endsWith('_multi');
    if(c.type==='text')box.append(markdown(c.text));
    else if(c.type==='section'){box.classList.add('bc-section');for(const child of c.children||[])box.append(render(child));}
    else if(c.type==='button'){const b=el('button',label,'bc-button');b.type='button';b.disabled=true;b.tabIndex=-1;box.append(b);}
    else if(c.type==='text_input'){const input=el('input');input.placeholder=label||'Enter text';input.value=c.previewValue||'';input.disabled=true;input.tabIndex=-1;box.append(input);}
    else if(c.type==='chip')box.append(el('span','◇  '+(c.value||'Entity reference'),'bc-chip'));
    else if(c.type==='file_upload'){box.append(el('span',label||'Attach a file','bc-field-label'));const upload=el('div',undefined,'bc-upload');upload.append(el('span','↥','bc-upload-icon'),el('strong','Choose files'),el('small',(c.file_types||[]).join(', ')+' · up to '+c.max_files+' files'));box.append(upload);}
    else if(c.type==='table'){box.append(el('strong',c.name||'Data table','bc-table-title'));const table=el('table');const head=el('tr');for(const name of ['Column','Column','Column'])head.append(el('th',name));table.append(head);for(let i=0;i<3;i++){const row=el('tr');for(let j=0;j<3;j++){const cell=el('td');cell.append(el('span',undefined,'bc-skeleton'));row.append(cell);}table.append(row);}box.append(table,el('small','Data frame · '+(c.data_frame_id||'Not selected')));}
    else{
      const search=c.type.startsWith('entity_search'),registry=c.type.startsWith('dropdown');
      const control=el('div',undefined,'bc-select'+(search?' bc-search':''));
      if(search)control.append(el('span','⌕','bc-search-icon'));
      if(Array.isArray(c.previewValue)&&c.previewValue.length){for(const value of c.previewValue)control.append(el('span',value+' ×','bc-token'));}
      else control.append(el('span',typeof c.previewValue==='string'?c.previewValue:search?'Search '+(c.entity_type||'entities').replaceAll('_',' ')+(multi?'…':'…'):label||'Select…','bc-placeholder'));
      control.append(el('span','⌄','bc-chevron'));box.append(control);
      if(registry)box.append(el('small','Registry options · '+c.dropdown_id));
    }
    return box;
  }
  function fromBlock(b){
    const types={MARKDOWN:'text',SECTION:'section',BUTTON:'button',CHIP:'chip',TEXT_INPUT:'text_input',SELECTOR_INPUT:'select',SELECTOR_INPUT_MULTIVALUE:'select_multi',SEARCH_INPUT:'entity_search',SEARCH_INPUT_MULTIVALUE:'entity_search_multi',DROPDOWN:'dropdown',DROPDOWN_MULTIVALUE:'dropdown_multi',FILE_UPLOAD:'file_upload',TABLE:'table'};
    return {id:b.id,type:types[b.type],text:b.value,label:b.text||b.placeholder||b.label,previewValue:b.value,value:b.value,children:b.children?.map(fromBlock),options:b.options,entity_type:b.itemType,dropdown_id:b.dropdownId,file_types:b.fileTypes,max_files:b.maxFiles,name:b.name,data_frame_id:b.source?.dataFrameId};
  }
  window.rebecaCanvas={render,markdown,fromBlock,names,symbols};
})();
