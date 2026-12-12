"""Run the WebKit form checks against disposable settings on the current desktop."""
import sys, shutil, json, traceback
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
app=Gtk.Application(application_id='io.pi.Studio.Test',flags=Gio.ApplicationFlags.NON_UNIQUE);app.register()
w=Window(app,base);w.set_default_size(854,615);w.show_all();v=w.view
ok=False
steps=[
 "state.models.length===2 && !JSON.stringify(state).includes('dummy-test-only')",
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
 "saved()&&state.providers[1].hasKey",
 "edit('models');put({provider:'mock',name:'localtest',id:'model-0',reasoning:true});true",
 "saved()&&state.models[2].key==='mock/model-0'",
 "edit('skills');put({name:'review-test',description:'请检查代码',body:'你好\\n\\nMany lines',manual:true});true",
 "saved()&&state.skills[0].manual",
 "edit('memory');put({body:'just a test'});true",
 "saved()&&state.memory.trim()==='just a test'",
 "edit('models',1);save(true);true",
 "dialog.open&&$('#error').textContent.includes('仍在使用')",
 "dialog.close();edit('models',2);save(true);true",
 "saved()&&state.models.length===2",
 "edit('agents');put({name:'bad/../name',description:'nope',body:'fail'});true",
 "dialog.open&&$('#error').textContent.length>0",
 "dialog.close();edit('memory');put({body:'conflict'});true",
 "dialog.open&&$('#error').textContent.includes('外部修改')",
]
setup="""window.put=(data)=>{const form=$('form');for(const [k,v] of Object.entries(data)){const el=form.elements.namedItem(k);if(typeof v==='boolean')el.checked=v;else el.value=v;el.dispatchEvent(new Event('change'))}form.requestSubmit()};window.saved=()=>!dialog.open&&!busy;"""
idx=0
def fail(*args):print('FAILED',args,flush=True);Gtk.main_quit();return False
def done(view,result,data):
 global idx,ok
 try:
  x=view.evaluate_javascript_finish(result);print(idx, x.to_string()[:300],flush=True)
  if x.to_string()!='OK':print(steps[idx]);fail();return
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
Gtk.main();w.destroy();assert ok
assert json.loads((base/'models.json').read_text())['providers']['dummy']['apiKey']=='dummy-test-only'
assert json.loads((base/'settings.json').read_text())['other']=={'v':True}
assert json.loads((base/'mcp.json').read_text())['mcpServers']['test']['env']=={'KEY':'TEST'}
assert (base/'studio-backup/settings.json.bak').stat().st_mode&0o777==0o600
assert (base/'AGENTS.md').read_text()=='externally modified'
temp.cleanup()
print('UI integration OK')
