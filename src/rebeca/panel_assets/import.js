'use strict';
// Files are read only in the browser until the existing create-project request is submitted.
(() => {
  let candidate=null,loading=false,generation=0;
  const limits=()=>state.reference?.limits||{files:100,file_bytes:262144,project_bytes:1048576};
  const bytes=text=>new TextEncoder().encode(text).length;
  const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
  const bundleLimit=()=>6*limits().project_bytes+65536;
  function validate(files){
    const cap=limits();
    if(!object(files)||!Object.keys(files).length||Object.keys(files).length>cap.files)throw new Error('Choose between 1 and '+cap.files+' source files.');
    let total=0;
    for(const [name,text] of Object.entries(files)){
      const parts=name.split('/');
      if(!name||name.length>240||/[\\:\x00-\x1f]/.test(name)||parts.some(p=>!p||p==='.'||p==='..'||p==='__pycache__'||p.startsWith('.')))throw new Error('Unsupported source path: '+name);
      if(parts.some((_,i)=>i>0&&Object.hasOwn(files,parts.slice(0,i).join('/'))))throw new Error('A source file cannot also be a directory: '+name);
      if(typeof text!=='string'||text.includes('\0')||Array.from(text).some(c=>{const n=c.codePointAt(0);return n>=0xd800&&n<=0xdfff;}))throw new Error('Source must be UTF-8 text: '+name);
      const size=bytes(text);if(size>cap.file_bytes)throw new Error(name+' exceeds the '+cap.file_bytes+' byte file limit.');total+=size;
    }
    if(total>cap.project_bytes)throw new Error('Project exceeds the '+cap.project_bytes+' byte source limit.');
    if(!Object.hasOwn(files,'rebeca.yaml'))throw new Error('Include rebeca.yaml at the project root. Choose project files together, or use a Rebeca export to preserve subfolders.');
    return {files:Object.fromEntries(Object.entries(files)),total};
  }
  function parseExport(text){
    if(bytes(text)>bundleLimit())throw new Error('The export is too large for a source project.');
    let value;try{value=JSON.parse(text);}catch{throw new Error('Cannot read this export. Choose a Rebeca JSON export or fix the pasted JSON.');}
    const wrapped=object(value)&&object(value.files);
    return {...validate(wrapped?value.files:value),name:wrapped&&typeof value.name==='string'?value.name.slice(0,200):'',tags:wrapped&&Array.isArray(value.tags)?value.tags:[]};
  }
  async function readText(file){
    try{return new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());}
    catch{throw new Error('Cannot read UTF-8 source: '+file.name);}
  }
  async function readFiles(selection,kind){
    const cap=limits(),files=Array.from(selection);
    if(kind==='export'){
      if(files.length!==1)throw new Error('Choose one Rebeca JSON export.');
      if(files[0].size>bundleLimit())throw new Error('The export is too large for a source project.');
      return parseExport(await readText(files[0]));
    }
    if(!files.length||files.length>cap.files)throw new Error('Choose between 1 and '+cap.files+' source files.');
    const names=new Set();let size=0;
    for(const file of files){
      if(names.has(file.name))throw new Error('Repeated filename: '+file.name+'. Use a Rebeca export for projects with subfolders.');
      names.add(file.name);if(file.size>cap.file_bytes)throw new Error(file.name+' exceeds the '+cap.file_bytes+' byte file limit.');size+=file.size;
    }
    if(size>cap.project_bytes)throw new Error('Project exceeds the '+cap.project_bytes+' byte source limit.');
    // Validate paths before reading any contents, including hidden files such as .env.
    validate(Object.fromEntries(files.map(file=>[file.name,''])));
    const contents=[];for(const file of files)contents.push([file.name,await readText(file)]);
    return validate(Object.fromEntries(contents));
  }
  function updateActions(){$('submitCreate').disabled=state.busy||(state.importMode&&(loading||!candidate));}
  function render(){
    const box=$('importReview');box.replaceChildren();
    if(candidate){
      box.append(node('p',Object.keys(candidate.files).length+' files · '+candidate.total.toLocaleString()+' bytes. Review the files before importing.','muted'));
      const list=node('ul');for(const [name,text] of Object.entries(candidate.files).sort(([a],[b])=>a.localeCompare(b)))list.append(node('li',name+' · '+bytes(text).toLocaleString()+' bytes'));box.append(list);
    }else box.append(node('p',loading?'Reading selected source…':'No source selected yet.','muted'));
    updateActions();
  }
  function reset(){generation++;candidate=null;loading=false;$('importPicker').value='';$('importSource').value='';$('importKind').value='files';configure();render();}
  function configure(){
    const kind=$('importKind').value;$('importPickerLabel').hidden=kind==='paste';$('importLabel').hidden=kind!=='paste';$('importPicker').multiple=kind==='files';$('importPicker').accept=kind==='export'?'.json':'';
    $('importPickerTitle').textContent=kind==='export'?'Rebeca export (.json)':'Project source files';
    $('importHelp').textContent=kind==='files'?'Select rebeca.yaml and the project’s Python, dependency and sample files together. This picker imports files at the project root. Use an export for subfolders.':'Exports preserve relative paths and optional project name and tags. A new project is created; deployments and credentials are not imported.';
    $('importDestination').textContent=document.body.hasAttribute('data-external-session')?'Selected source is read in this browser. Import project sends the reviewed files to the current workspace.':'Selected source is read in this browser. Import project saves the reviewed files in this local workspace.';
  }
  async function prepare(read){
    const request=++generation;candidate=null;loading=true;$('createError').textContent='';render();
    try{const value=await read();if(request!==generation)return;candidate=value;
      if(!$('newName').value.trim()&&value.name){$('newName').value=value.name;$('newName').dispatchEvent(new Event('input'));}
      if(!$('createTags').value.trim()&&value.tags?.length)$('createTags').value=value.tags.join(', ');
    }catch(error){if(request===generation)$('createError').textContent=error.message;}
    finally{if(request===generation){loading=false;render();}}
  }
  $('importKind').onchange=()=>{generation++;candidate=null;loading=false;$('importPicker').value='';$('importSource').value='';$('createError').textContent='';configure();render();};
  $('importPicker').onchange=()=>prepare(()=>readFiles($('importPicker').files,$('importKind').value));
  $('importSource').addEventListener('input',()=>prepare(()=>parseExport($('importSource').value)));
  $('createDialog').addEventListener('close',reset);
  window.rebecaImport={reset,updateActions,value(){if(loading||!candidate)throw new Error('Select and review source before importing.');return candidate;}};
})();
