"""Actual isolated Codex app-server, production turn actions, local synthetic model.
Account fault injection delays responses after the real native RPC. No real credentials.
"""
import asyncio,contextlib,json,os,pathlib,sys,tempfile,time,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from types import SimpleNamespace
sys.path.insert(0,str(pathlib.Path.cwd()/'connector/tests'))
from test_codex_runtime import FakeCodexClient,FakeHost,_config
if os.environ.get('AA_PERF_ACTIONS_BASELINE'):
 import subprocess,types
 name='aa_baseline_actions'
 original=subprocess.check_output(['git','show',os.environ['AA_PERF_ACTIONS_BASELINE']+':connector/connector/runtimes/codex/turns/actions.py'],text=True)
 module=types.ModuleType(name);sys.modules[name]=module
 exec(compile(original,'baseline-turn-actions.py','exec'),module.__dict__)
 import connector.runtimes.codex.turns.controller as controller
 controller.CodexTurnActions=module.CodexTurnActions
from connector.runtimes.codex.runtime import CodexRuntime
from connector.runtimes.codex.sdk.runtime_client import CodexTurnResult

class Model(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_POST(self):
  self.rfile.read(int(self.headers.get('Content-Length','0')))
  response={'id':'resp_fixture','object':'response','created_at':int(time.time()),'status':'completed','model':'aa-perf','output':[{'id':'msg_fixture','type':'message','status':'completed','role':'assistant','content':[{'type':'output_text','text':'fixture complete','annotations':[]}]}],'usage':{'input_tokens':1,'output_tokens':1,'total_tokens':2}}
  body=('event: response.completed\ndata: '+json.dumps({'type':'response.completed','response':response})+'\n\n').encode()
  self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)

class Native:
 def __init__(self,process):self.p=process;self.counter=0;self.waiters={};self.events=[];self.account=[];self.mode='normal'
 async def read(self):
  while line:=await self.p.stdout.readline():
   row=json.loads(line)
   if 'id' in row and row['id'] in self.waiters:
    future=self.waiters.pop(row['id'])
    if not future.done():future.set_result(row)
   elif 'method' in row:self.events.append((time.perf_counter(),row))
 async def rpc(self,method,params):
  self.counter+=1;identifier=self.counter;future=asyncio.get_running_loop().create_future();self.waiters[identifier]=future
  self.p.stdin.write((json.dumps({'id':identifier,'method':method,'params':params})+'\n').encode());await self.p.stdin.drain()
  row=await asyncio.wait_for(future,15)
  if 'error' in row:raise RuntimeError(str(row['error']))
  return row['result']
 def thread_start(self):pass
 def turn_start(self):pass
 async def request(self,method,params,*,response_model):
  started=time.perf_counter();result=await self.rpc(method,params);native_ms=(time.perf_counter()-started)*1000
  try:
   if self.mode=='slow':await asyncio.sleep(.15)
   elif self.mode=='timeout':await asyncio.sleep(3)
   elif self.mode=='failure':raise ConnectionError('isolated native response failure')
   return response_model.model_validate(result)
  finally:self.account.append({'nativeRPCms':native_ms,'observedMs':(time.perf_counter()-started)*1000,'mode':self.mode})

class Client(FakeCodexClient):
 def __init__(self,native):super().__init__();self.native=native;self._client=SimpleNamespace(_client=native)
 async def start_turn(self,request):
  result=await self.native.rpc('turn/start',{'threadId':request.thread_id,'input':[{'type':'text','text':request.content}]})
  return CodexTurnResult(result['turn']['id'],result)

async def main():
 model=ThreadingHTTPServer(('127.0.0.1',0),Model);threading.Thread(target=model.serve_forever,daemon=True).start()
 results=[]
 with tempfile.TemporaryDirectory(prefix='aa-post-review-native-') as directory:
  home=pathlib.Path(directory);native_home=home/'codex';native_home.mkdir();project=home/'project';project.mkdir()
  (native_home/'config.toml').write_text(f'model="aa-perf"\nmodel_provider="aa-perf"\n[model_providers.aa-perf]\nname="isolated fixture"\nbase_url="http://127.0.0.1:{model.server_port}/v1"\nwire_api="responses"\nrequires_openai_auth=false\n')
  (native_home/'auth.json').write_text('{"OPENAI_API_KEY":"isolated-fixture-only"}')
  environment={'PATH':'/usr/bin:/bin','HOME':str(home),'CODEX_HOME':str(native_home),'TZ':'Asia/Shanghai'}
  with (home/'native.stderr').open('wb') as error:
   p=await asyncio.create_subprocess_exec('/opt/ai-runtimes/codex','app-server',cwd=project,env=environment,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=error)
   native=Native(p);reader=asyncio.create_task(native.read())
   try:
    await native.rpc('initialize',{'clientInfo':{'name':'aa-isolated-performance','version':'1'},'capabilities':{'experimentalApi':True}})
    p.stdin.write(b'{"method":"initialized"}\n');await p.stdin.drain()
    runtime=CodexRuntime(config=_config(),host=FakeHost(),client=Client(native))
    assert runtime._turns.actions.__class__.__module__ == ('aa_baseline_actions' if os.environ.get('AA_PERF_ACTIONS_BASELINE') else 'connector.runtimes.codex.turns.actions')
    # Avoid unrelated fake SDK startup/discovery; the production start action itself is measured.
    async def started():pass
    runtime._turns.actions.ensure_started=started
    for enabled in [False,True]:
     for mode in ['normal','slow','timeout','failure']:
      native.mode=mode
      for repeat in range(10):
       thread=await native.rpc('thread/start',{'cwd':str(project),'approvalPolicy':'never','sandbox':'read-only','ephemeral':True})
       tid=thread['thread']['id'];sid=f'bench-{enabled}-{mode}-{repeat}';before=len(native.account);since=len(native.events)
       begin=time.perf_counter()
       try:
        from connector.runtimes.codex.account_activity import account_binding_scope
       except ImportError:scope=contextlib.nullcontext()
       else:scope=account_binding_scope(enabled)
       with scope:
        result=await runtime._turns.actions.start_turn(sid,tid,'Return fixture text',client_message_id=sid)
       returned=time.perf_counter();await asyncio.sleep(.1)
       starts=[t for t,e in native.events[since:] if e.get('method')=='turn/started' and e.get('params',{}).get('threadId')==tid]
       ends=[e.get('params',{}).get('turn',{}).get('status') for _,e in native.events[since:] if e.get('method')=='turn/completed' and e.get('params',{}).get('threadId')==tid]
       assert starts,'No real native turn/started signal'
       row={'enabled':enabled,'mode':mode,'repeat':repeat,'accountRequests':len(native.account)-before,'dispatchReturnMs':(returned-begin)*1000,'nativeExecutionStartMs':(starts[0]-begin)*1000,'nativeAccount':native.account[before:],'nativeTurnOutcome':ends,'ok':result.ok}
       results.append(row);print(json.dumps(row),flush=True)
    await runtime.stop()
   finally:
    p.terminate();await p.wait();reader.cancel()
    with contextlib.suppress(asyncio.CancelledError):await reader
 model.shutdown()
 import math,statistics
 for enabled in [False,True]:
  for mode in ['normal','slow','timeout','failure']:
   sample=[r for r in results if r['enabled']==enabled and r['mode']==mode]
   summary={}
   for key in ['dispatchReturnMs','nativeExecutionStartMs']:
    values=sorted(r[key]for r in sample)
    summary[key]={'n':len(values),'median':statistics.median(values),'p95':values[math.ceil(.95*len(values))-1],'max':max(values)}
   print(json.dumps({'summary':summary,'enabled':enabled,'mode':mode,'baseline':os.environ.get('AA_PERF_ACTIONS_BASELINE')}),flush=True)
 print(json.dumps({'records':len(results),'nativeBinary':'/opt/ai-runtimes/codex','model':'isolated synthetic HTTP SSE; not provider quality/performance','nativeAccount':'isolated API-key profile; no production account'}),flush=True)
asyncio.run(main())
