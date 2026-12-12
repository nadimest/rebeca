"""Loopback-only preview for explicitly selected, trusted local Python projects."""

import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .runtime import ActionError, LocalRuntime

PAGE = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>REBeCA local preview</title>
<style>
body{margin:0;background:#f3f5f4;color:#18352d;font:16px system-ui,sans-serif}header{padding:24px 5vw;border-bottom:1px solid #d6e0da;background:white}
main{max-width:1100px;margin:32px auto;padding:0 24px;display:grid;grid-template-columns:1fr 1fr;gap:24px}
section{background:white;border:1px solid #d6e0da;border-radius:12px;padding:24px}h1{font-size:26px;margin:0 0 8px}h2{font-size:18px;margin-top:0}
label{display:block;margin:20px 0 6px}input,select{box-sizing:border-box;width:100%;font:inherit;padding:12px;border:1px solid #aabeb4;border-radius:6px}
button{padding:12px 18px;border:0;border-radius:6px;background:#185c46;color:white;font:inherit;margin:16px 8px 0 0;cursor:pointer}button:disabled{opacity:.5;cursor:wait}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;background:#f3f5f4;padding:12px;border-radius:6px;max-height:320px;overflow:auto}.text{white-space:pre-wrap;margin:16px 0}
#error{color:#9b2424;white-space:pre-wrap}.note{color:#587165;font-size:14px}details{margin-top:16px}@media(max-width:760px){main{grid-template-columns:1fr}}
</style>
<header><h1>REBeCA <span class="note">Local preview</span></h1><div class="note">Simulated Canvas • __STATE_MODE__ • entity IDs are entered manually</div></header>
<main><section><h2 id="name">Loading…</h2><div id="canvas"></div><p id="error" role="alert"></p></section>
<section><h2>Interaction inspector</h2><p class="note">Events run your local actions.py. Text is shown as plain text in this preview.</p>
<button id="replay" disabled>Replay last event</button><h3>Jobs</h3><pre id="jobs">[]</pre><h3>State</h3><pre id="state">{}</pre><h3>Action logs</h3><pre id="logs">No interactions yet.</pre>
<details><summary>Simulated event</summary><pre id="event"></pre></details><details><summary>Rendered Benchling payload</summary><pre id="payload"></pre></details></section></main>
<script>
const token=__TOKEN__; const canvasId=new URLSearchParams(location.search).get('canvas')||'local'; let components=[], lastEvent=null, busy=false;
const show=(id,value)=>document.getElementById(id).textContent=typeof value==='string'?value:JSON.stringify(value,null,2);
async function api(path,body){const r=await fetch(path,{method:body?'POST':'GET',headers:{'X-Rebeca-Token':token,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});const data=await r.json();if(!r.ok)throw Error(data.error);return data;}
function flat(items){return items.flatMap(c=>c.type==='section'?[c,...flat(c.children)]:[c]);}
function display(data){if(data.components&&JSON.stringify(data.components)!==JSON.stringify(components))mount(data);if(!data.components&&data.canvas){components=[];mount({...data,components:[],name:document.getElementById('name').textContent});for(const block of data.canvas.blocks)renderBlock(block,document.getElementById('canvas'));}if(data.storage_error)show('error',data.storage_error);if(data.jobs)show('jobs',data.jobs);show('state',data.state);show('payload',data.canvas);function update(blocks){for(const block of blocks){const el=document.getElementById('block-'+block.id);if(el&&block.type==='MARKDOWN')el.textContent=block.value;if(block.children)update(block.children);}}update(data.canvas.blocks);}
async function send(event){busy=true;show('error','');document.querySelectorAll('button').forEach(b=>b.disabled=true);try{const result=await api('/api/event',event);lastEvent=event;show('event',event);show('logs',(result.duplicate?'Duplicate: cached result\n':'')+result.logs);display(await api('/api/snapshot?canvas='+encodeURIComponent(canvasId)));}catch(e){show('error',e.message);}finally{busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false);document.getElementById('replay').disabled=!lastEvent;}}
function click(id){const inputs={};for(const c of flat(components)){const el=document.getElementById('block-'+c.id);if(['select_multi','entity_search_multi','dropdown_multi','file_upload'].includes(c.type))inputs[c.id]=c.type==='select_multi'?Array.from(el.selectedOptions,o=>o.value):el.value.split(',').map(v=>v.trim()).filter(Boolean);else if(['text_input','select','entity_search','dropdown'].includes(c.type))inputs[c.id]=el.value||null;}send({event_id:crypto.randomUUID(),canvas_id:canvasId,button_id:id,inputs});}
document.getElementById('replay').onclick=()=>send(lastEvent);
function renderBlock(block,target){const el=document.createElement(block.type==='BUTTON'?'button':'div');el.id='block-'+block.id;el.textContent=block.value??block.text??block.type;if(block.type==='BUTTON')el.onclick=()=>click(block.id);if(block.children){el.replaceChildren();for(const child of block.children)renderBlock(child,el);}target.append(el);}
function mount(data){components=data.components;show('name',data.name);const target=document.getElementById('canvas');target.replaceChildren();function mountItems(items,target){for(const c of items){let el;if(c.type==='section'){el=document.createElement('div');mountItems(c.children,el);}else if(c.type==='text'){el=document.createElement('div');el.className='text';el.textContent=data.state?.[c.bind]??c.text;}else if(c.type==='button'){el=document.createElement('button');el.textContent=c.label;el.onclick=()=>click(c.id);}else if(['chip','table'].includes(c.type)){el=document.createElement('p');el.textContent=c.value||('Data frame: '+c.data_frame_id);}else{const label=document.createElement('label');label.textContent=c.label+' (synthetic input)';label.htmlFor='block-'+c.id;target.append(label);el=document.createElement(c.options?'select':'input');if(c.options){el.multiple=c.type==='select_multi';for(const value of el.multiple?c.options:['',...c.options]){const option=document.createElement('option');option.value=value;option.textContent=value||'Choose…';option.selected=Array.isArray(data.inputs[c.id])?data.inputs[c.id].includes(value):data.inputs[c.id]===value;el.append(option);}}else{el.type='text';el.value=Array.isArray(data.inputs[c.id])?data.inputs[c.id].join(', '):data.inputs[c.id]||'';}}el.id='block-'+c.id;target.append(el);}}mountItems(components,target);}
async function start(){try{display(await api('/api/snapshot?canvas='+encodeURIComponent(canvasId)));}catch(e){show('error',e.message);}}start();setInterval(async()=>{if(busy)return;try{display(await api('/api/snapshot?canvas='+encodeURIComponent(canvasId)));}catch(e){show('error',e.message);}},500);
</script></html>"""


def create_server(path=None, port=8000, state_db=None, *, runtime=None):
    runtime = runtime or LocalRuntime(path, state_db=state_db)
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def respond(self, status, value, content_type="application/json"):
            body = value.encode() if isinstance(value, str) else json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def authorized(self, require_token=True):
            host = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get("Host") != host:
                self.respond(403, {"error": "Use the printed loopback URL"})
                return False
            if self.headers.get("Origin") not in (None, f"http://{host}"):
                self.respond(403, {"error": "Cross-origin requests are not allowed"})
                return False
            if require_token and not secrets.compare_digest(
                self.headers.get("X-Rebeca-Token", ""), token
            ):
                self.respond(403, {"error": "Missing preview token"})
                return False
            return True

        def do_GET(self):
            path = urlsplit(self.path).path
            if not self.authorized(require_token=path != "/"):
                return
            if path == "/":
                self.respond(
                    200,
                    PAGE.replace("__TOKEN__", json.dumps(token)).replace(
                        "__STATE_MODE__", "state saved locally" if state_db else "ephemeral state"
                    ),
                    "text/html; charset=utf-8",
                )
            elif path == "/api/snapshot":
                canvas = parse_qs(urlsplit(self.path).query).get("canvas", ["local"])[0]
                try:
                    self.respond(200, runtime.snapshot(canvas))
                except (ValueError, OSError) as exc:
                    self.respond(400, {"error": str(exc)})
            else:
                self.respond(404, {"error": "Not found"})

        def do_POST(self):
            if not self.authorized():
                return
            if self.path != "/api/event":
                self.respond(404, {"error": "Not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    raise ActionError("Event body must be between 1 and 65536 bytes")
                self.connection.settimeout(5)
                event = json.loads(self.rfile.read(length))
                self.respond(200, runtime.dispatch(event))
            except (ValueError, OSError) as exc:
                self.respond(400, {"error": str(exc)})

    class PreviewServer(ThreadingHTTPServer):
        daemon_threads = False

        def server_close(self):
            super().server_close()
            runtime.close()

    try:
        return PreviewServer(("127.0.0.1", port), Handler)
    except Exception:
        runtime.close()
        raise


def serve(path, port, state_db=None, *, runtime=None):
    with create_server(path, port, state_db=state_db, runtime=runtime) as server:
        print(f"Preview: http://127.0.0.1:{server.server_port}", flush=True)
        print("Runs trusted local actions only. Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
