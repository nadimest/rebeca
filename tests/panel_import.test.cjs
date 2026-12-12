// Run with: node --test tests/panel_import.test.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
class Element {
  constructor(text='') { this.textContent=text;this.value='';this.children=[]; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children=children; }
  addEventListener(name,fn) { this[name]=fn; }
  dispatchEvent() {}
}
function harness() {
  const elements=new Map(),$=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
  const state={importMode:true,busy:false};
  const context={$,state,window:{},document:{body:{hasAttribute:()=>false}},node:(_tag,text)=>new Element(text),TextEncoder,TextDecoder,Event:class{}};
  vm.runInNewContext(fs.readFileSync('src/rebeca/panel_assets/import.js','utf8'),context);
  const importer=context.window.rebecaImport;importer.reset();
  return {$,state,importer,async select(files,kind='files'){
    $('importKind').value=kind;$('importKind').onchange();$('importPicker').files=files;await $('importPicker').onchange();
  }};
}
function file(name,text) { const data=new TextEncoder().encode(text);return {name,size:data.length,arrayBuffer:async()=>data.buffer}; }
const declaration=file('rebeca.yaml','schema_version: 3\n');

test('source files are reviewed literally and are never executed',async()=>{
  const h=harness();assert.equal(h.$('submitCreate').disabled,true);
  const python='raise RuntimeError("must never execute")\n# µL 🧪';
  await h.select([declaration,file('actions.py',python),file('<img onerror=bad>.txt','literal')]);
  assert.equal(h.$('createError').textContent,'');
  assert.equal(h.importer.value().files['actions.py'],python);
  assert.equal(h.$('submitCreate').disabled,false);
  assert.match(h.$('importReview').children[1].children[0].textContent,/<img onerror=bad>/);
});

test('exports preserve nested paths and only copy source metadata',async()=>{
  const h=harness();
  const exported={files:{'rebeca.yaml':'name: example','pkg/actions.py':'# \uFEFFµL'},name:'Imported tool',tags:['lab'],deployments:['must-ignore']};
  await h.select([file('export.json',JSON.stringify(exported))],'export');
  assert.equal(h.importer.value().files['pkg/actions.py'],exported.files['pkg/actions.py']);
  assert.equal(h.$('newName').value,'Imported tool');
  assert.equal(h.$('createTags').value,'lab');
  assert.equal(h.importer.value().deployments,undefined);
  assert.equal(h.$('submitCreate').disabled,false);
});

test('path, size and duplicate errors reject selection before reading contents',async()=>{
  const h=harness();let reads=0;
  for(const candidate of [
    {name:'.env',size:4}, {name:'../actions.py',size:4},
    {name:'actions.py',size:262145}, {name:'rebeca.yaml',size:1},
  ]) {
    await h.select([declaration,{...candidate,arrayBuffer:async()=>{reads++;throw new Error('must not read');}}]);
    assert.equal(h.$('submitCreate').disabled,true);
    assert.throws(()=>h.importer.value());
    assert.ok(h.$('createError').textContent);
  }
  assert.equal(reads,0);
});

test('invalid UTF-8, binary and missing declaration never leave old source selected',async()=>{
  const h=harness();await h.select([declaration]);assert.equal(h.$('submitCreate').disabled,false);
  const binary={name:'binary.py',size:1,arrayBuffer:async()=>new Uint8Array([255]).buffer};
  await h.select([declaration,binary]);assert.match(h.$('createError').textContent,/UTF-8/);
  await h.select([declaration,file('actions.py','\0')]);assert.match(h.$('createError').textContent,/UTF-8/);
  await h.select([file('actions.py','# missing definition')]);assert.match(h.$('createError').textContent,/Include rebeca.yaml/);
  assert.throws(()=>h.importer.value());
  assert.equal(h.$('submitCreate').disabled,true);
});

test('closing or changing mode discards late reads and restores normal project creation',async()=>{
  const h=harness();let finish;
  const late={name:'rebeca.yaml',size:1,arrayBuffer:()=>new Promise(resolve=>{finish=resolve;})};
  const pending=h.select([late]);
  h.$('createDialog').close();
  finish(new TextEncoder().encode('x').buffer);await pending;
  assert.throws(()=>h.importer.value());
  h.state.importMode=false;h.importer.reset();assert.equal(h.$('submitCreate').disabled,false);
});

test('advanced JSON rejects traversal and recovers with a plain source map',async()=>{
  const h=harness();h.$('importKind').value='paste';h.$('importKind').onchange();
  h.$('importSource').value=JSON.stringify({'rebeca.yaml':'name: Test','pkg/../bad.py':'bad'});
  await h.$('importSource').input();assert.match(h.$('createError').textContent,/Unsupported source path/);
  h.$('importSource').value='[';await h.$('importSource').input();assert.equal(h.$('submitCreate').disabled,true);
  h.$('importSource').value=JSON.stringify({'rebeca.yaml':'name: Test'});
  await h.$('importSource').input();assert.equal(h.$('submitCreate').disabled,false);
});
