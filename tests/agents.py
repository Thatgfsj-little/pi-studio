"""Exercise Pi itself using an isolated profile and a loopback-only model fixture."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import json, os, subprocess, shutil

project = Path(__file__).resolve().parents[1]
temp = TemporaryDirectory(prefix='pi-studio-agents-')
root = Path(temp.name)
(root/'extensions').mkdir(exist_ok=True);shutil.copy(project/'extensions/studio-agents.ts',root/'extensions')
(root/'agents').mkdir(exist_ok=True)
(root/'agents/reader.md').write_text('---\nname: reader\ndescription: Read a test file\ntools: read, grep, ls, find\nmodel: local/child\nalternatives: [local/extra]\nthinking: low\n---\n\nROLE_MARKER')
(root/'agents/hidden.md').write_text('---\nname: hidden\ndescription: hidden\nenabled: false\n---\n\nDISABLED')
(root/'agents/blank.md').write_text('---\nname: blank\ndescription: no tools\ntools: []\n---\n\nBLANK_MARKER')
(root/'item.txt').write_text('ONLY_IN_FILE')
calls=[]
efforts=[]
class Server(BaseHTTPRequestHandler):
 def do_POST(self):
  data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
  names=[t['function']['name'] for t in data.get('tools',[])]
  model=data['model']; body=json.dumps(data['messages'],ensure_ascii=False)
  i=len(calls)
  calls.append((model,names,body))
  efforts.append(data.get('reasoning_effort'))
  text='DONE';call=None
  if i==0:call=('subagent',{})
  if i==1:call=('subagent',{'agent':'reader','task':'inspect item.txt'})
  if i==2 and model=='child':call=('read',{'path':'item.txt'})
  if i==3:text='READ_OK'
  if i==4:call=('subagent',{'agent':'blank','task':'respond with ok'})
  if i==5:text='BLANK_OK'
  if i==6:call=('subagent',{'agent':'reader','task':'check','model':'local/parent'})
  if i==7:call=('subagent',{'agent':'reader','task':'sample task','model':'local/extra'})
  if i==8:text='ALLOWED_OK'
  delta={'role':'assistant','content':text}
  if call:delta={'role':'assistant','tool_calls':[{'id':'test'+str(i),'type':'function','index':0,'function':{'name':call[0],'arguments':json.dumps(call[1])}}]}
  self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
  for d,end in [(delta,None),({},'tool_calls' if call else 'stop')]:
   chunk={'id':'c','model':model,'object':'chat.completion.chunk','choices':[{'index':0,'delta':d,'finish_reason':end}]}
   self.wfile.write(('data: '+json.dumps(chunk)+'\n\n').encode())
  self.wfile.write(b'data: [DONE]\n\n')
 def log_message(self,*args):pass
s=ThreadingHTTPServer(('127.0.0.1',0),Server);Thread(target=s.serve_forever,daemon=True).start()
(root/'models.json').write_text(json.dumps({'providers':{'local':{'api':'openai-completions','baseUrl':f'http://127.0.0.1:{s.server_port}/v1','apiKey':'test-only','models':[{'id':'parent','reasoning':True},{'id':'child','reasoning':True},{'id':'extra','reasoning':True}]}}}))
(root/'settings.json').write_text(json.dumps({'defaultModel':'parent','defaultProvider':'local','defaultThinkingLevel':'high'}))
env=dict(os.environ,PI_OFFLINE='1',PI_CODING_AGENT_DIR=str(root),NO_PROXY='localhost,127.0.0.1',no_proxy='localhost,127.0.0.1')
try:
    p = subprocess.run(['pi', '--no-session', '--no-mcp', '--no-approve', '--mode', 'json', '-p', 'PARENT_MESSAGE'],
                       env=env, cwd=root, capture_output=True, timeout=40, text=True)
finally:
    s.shutdown()
    s.server_close()
    temp.cleanup()
assert p.returncode == 0 and len(calls) == 10, (p.returncode, len(calls), p.stderr[-600:])
assert (efforts[0], efforts[2], efforts[5], efforts[8]) == ('high', 'low', 'high', 'low')
assert '未授权' in calls[7][2] and calls[7][0]=='parent'
assert calls[8][0]=='extra' and 'ALLOWED_OK' in calls[9][2]
assert 'hidden' not in calls[1][2] and 'local/child' in calls[1][2]
assert calls[2][0]=='child' and set(calls[2][1])=={'read','grep','ls','find'} and 'ROLE_MARKER' in calls[2][2] and 'PARENT_MESSAGE' not in calls[2][2]
assert 'ONLY_IN_FILE' in calls[3][2] and 'READ_OK' in calls[4][2]
assert calls[5][0]=='parent' and not calls[5][1] and 'BLANK_MARKER' in calls[5][2] and 'BLANK_OK' in calls[6][2]
print('END-TO-END OK')
