"""Run the WebKit form checks against disposable settings on the current desktop."""
import sys, shutil, json, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from tempfile import TemporaryDirectory
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from app import Gtk, Gio, GLib, Window

temp = TemporaryDirectory(prefix='pi-studio-window-')
base = Path(temp.name)
(base/'agents').mkdir();(base/'extensions').mkdir()
shutil.copy(PROJECT/'extensions/studio-agents.ts',base/'extensions')
(base/'models.json').write_text(json.dumps({'providers':{'dummy':{'name':'dummy','baseUrl':'http://127.0.0.1:9/v1','api':'openai-completions','apiKey':'dummy-test-only','compat':{'supportsStore':False},'models':[{'id':'a','reasoning':True,'thinkingLevelMap':{'xhigh':'xhigh'}},{'id':'b','name':'second'}]}}}))
(base/'settings.json').write_text(json.dumps({'defaultProvider':'dummy','defaultModel':'a','other':{'v':True},'defaultThinkingLevel':'xhigh'}))
(base/'mcp.json').write_text(json.dumps({'mcpServers':{'test':{'command':'echo','args':['arg1'],'env':{'KEY':'TEST'},'exposure':'deferred','enabled':False}}}))
class ModelServer(BaseHTTPRequestHandler):
 def do_GET(self):
  assert self.path == '/v1/models'
  assert self.headers.get('Authorization') == 'Bearer discovery-test'
  body=json.dumps({'data':[{'id':'bridge-discovered','name':'Bridge Model','context_length':200000,
                            'top_provider':{'max_completion_tokens':12000}}]}).encode()
  self.send_response(200);self.send_header('Content-Type','application/json')
  self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
 def log_message(self,*args):pass
model_server=ThreadingHTTPServer(('127.0.0.1',0),ModelServer)
Thread(target=model_server.serve_forever,daemon=True).start()
app=Gtk.Application(application_id='io.pi.Studio.Test',flags=Gio.ApplicationFlags.NON_UNIQUE);app.register()
w=Window(app,base);w.set_default_size(854,615);w.show_all();v=w.view
ok=False
steps=[
 "state.models.length===2 && !JSON.stringify(state).includes('dummy-test-only')",
 "edit('providers');put({name:'secured',url:'https://models.example/v1?token=top-secret&tenant=private',api:'openai-completions',key:'$WINDOW_TEST_KEY'});true",
 "saved()&&state.providers.some(p=>p.name==='secured')&&!JSON.stringify(state).includes('top-secret')&&!JSON.stringify(state).includes('private')&&!JSON.stringify(state).includes('WINDOW_TEST_KEY')",
 f"edit('providers');fill({{name:'fetcher',url:'http://127.0.0.1:{model_server.server_port}/v1',api:'openai-completions',key:'discovery-test'}});document.querySelector('[data-act=\\\"discover-provider\\\"]').click();true",
 "dialog.open&&dialog.className==='discovery'&&document.querySelector('.model-option')&&document.querySelector('.model-meta b').textContent==='Bridge Model'&&(document.querySelector('[name=importModel]').click(),$('#import-selected').click(),true)",
 "saved()&&state.models.some(m=>m.key==='fetcher/bridge-discovered'&&m.context===200000)",
 "edit('providers',1);true",
 "dialog.open&&$('form').elements.url.value.includes('••••');dialog.close();true",
 "edit('models');put({provider:'dummy',id:'unit-test',name:'Unit model',context:'1.5M',tokens:'16K'});true",
 "saved()&&state.models.some(m=>m.id==='unit-test'&&m.context===1500000&&m.tokens===16000)",
 "renderDiscovery('dummy',[{id:'discovered-model',name:'Discovered',context:128000,tokens:16000,reasoning:true,image:false}]);dialog.querySelector('[name=importModel]').click();$('#import-selected').click();true",
 "saved()&&state.models.some(m=>m.id==='discovered-model'&&m.context===128000)",
 "edit('models',2);put({context:'1.0001K',tokens:'1K'});true",
 "dialog.open&&$('#error').textContent.includes('整数')",
 "edit('agents');document.querySelector('[name=extra][value=\\\"dummy/b\\\"]').click();put({name:'qa', description:'Test: one #1',model:'dummy/a',thinking:'high',body:'I am a helper'});true",
 "saved()&&state.agents[0].model==='dummy/a' && state.agents[0].thinking==='high' && state.agents[0].tools.length===4 && state.agents[0].alternatives[0]==='dummy/b'",
 "edit('agents',0);put({name:'qa',model:'dummy/b',thinking:'off',enabled:false,read:false,grep:false,ls:false,find:false});true",
 "saved()&&!state.agents[0].enabled&&state.agents[0].thinking==='off'&&state.agents[0].tools.length===0",
 "edit('agents',0); document.querySelector('[name=extra]').click();put({enabled:true});true",
 "saved()&&state.agents[0].enabled&&state.agents[0].alternatives[0]==='dummy/a'",
 "edit('default');put({model:'dummy/b'});true",
 "saved() && state.default==='dummy/b'&&state.thinking==='off'",
 "edit('models',1);put({name:'B2',tokens:'1024',context:'4096',image:true});true",
 "saved()&&state.models[1].image&&state.models[1].tokens===1024&&state.models[1].name==='B2'",
 "edit('servers',0);put({timeout:'123',exposure:'hidden',args:'[\"newarg\"]',description:'<script>alert(3)</script>'});true",
 "saved()&&state.servers[0].timeout===123&&state.servers[0].exposure==='hidden'",
 "edit('servers');put({name:'httptest',transport:'HTTP',enabled:false,address:'https://example.invalid/mcp'});true",
 "saved()&&state.servers[1].http",
 "edit('providers',0);put({url:'http://localhost:9/v1'});true",
 "saved()&&state.providers[0].hasKey",
 "edit('providers');put({name:'mock',url:'http://localhost:9/v1',key:'$TEST_KEY'});true",
 "saved()&&state.providers.some(p=>p.name==='mock'&&p.hasKey)",
 "edit('models');put({provider:'mock',name:'localtest',id:'model-0',reasoning:true});true",
 "saved()&&state.models.some(m=>m.key==='mock/model-0')",
 "edit('skills');put({name:'review-test',description:'请检查代码',body:'你好\\n\\nMany lines',manual:true});true",
 "saved()&&state.skills[0].manual",
 "edit('memory');put({body:'just a test'});true",
 "saved()&&state.memory.trim()==='just a test'",
 "edit('models',1);save(true);true",
 "dialog.open&&$('#error').textContent.includes('仍在使用')",
 "dialog.close();true",
 "saved()&&state.models.length===6",
 "edit('agents');put({name:'bad/../name',description:'nope',body:'fail'});true",
 "dialog.open&&$('#error').textContent.length>0",
 "dialog.close();edit('memory');put({body:'conflict'});true",
 "dialog.open&&$('#error').textContent.includes('外部修改')",
]
setup="""window.fill=(data)=>{const form=$('form');for(const [k,v] of Object.entries(data)){const el=form.elements.namedItem(k);if(typeof v==='boolean')el.checked=v;else el.value=v;el.dispatchEvent(new Event('change'))}};window.put=(data)=>{fill(data);$('form').requestSubmit()};window.saved=()=>!dialog.open&&!busy;"""
idx=0
def fail(*args):print('FAILED',args,flush=True);Gtk.main_quit();return False
def done(view,result,data):
 global idx,ok
 try:
  x=view.evaluate_javascript_finish(result);print(idx, x.to_string()[:300],flush=True)
  if x.to_string()!='OK':
   if idx in (3,4):GLib.timeout_add(120,next_step);return
   print(steps[idx]);fail();return
  idx+=1
  if idx==len(steps):ok=True;Gtk.main_quit();return
  GLib.timeout_add(130,next_step)
 except:traceback.print_exc();fail()
def next_step():
 if idx==len(steps)-2:(base/'AGENTS.md').write_text('externally modified')
 action, _, assertion = steps[idx].rpartition(';')
 script = (setup if idx == 0 else '') + f'''(()=>{{
   {action};
   return ({assertion}) ? 'OK' : dialog.innerText+' '+$('#toast').innerText;
 }})()'''
 v.evaluate_javascript(script,-1,None,None,None,done,idx);return False
GLib.timeout_add(1450,next_step);GLib.timeout_add_seconds(25,fail)
Gtk.main();w.destroy();model_server.shutdown();model_server.server_close();assert ok
saved_config=json.loads((base/'models.json').read_text())['providers']
assert saved_config['dummy']['apiKey']=='dummy-test-only'
assert saved_config['secured']['baseUrl']=='https://models.example/v1?token=top-secret&tenant=private'
assert saved_config['secured']['apiKey']=='$WINDOW_TEST_KEY'
assert len(saved_config['fetcher']['models'])==1
assert next(m for m in saved_config['dummy']['models'] if m['id']=='unit-test')['contextWindow']==1500000
assert next(m for m in saved_config['dummy']['models'] if m['id']=='discovered-model')['maxTokens']==16000
assert json.loads((base/'settings.json').read_text())['other']=={'v':True}
assert json.loads((base/'mcp.json').read_text())['mcpServers']['test']['env']=={'KEY':'TEST'}
assert (base/'studio-backup/settings.json.bak').stat().st_mode&0o777==0o600
assert (base/'AGENTS.md').read_text()=='externally modified'
temp.cleanup()
print('UI integration OK')
