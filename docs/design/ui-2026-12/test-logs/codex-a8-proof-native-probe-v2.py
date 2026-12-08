"""Actual native protocol probe. Local synthetic model/API-key only; no debit RPC."""
import asyncio,contextlib,json,pathlib,tempfile,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

class Model(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length','0')))
        response={'id':'resp_fixture','object':'response','created_at':int(time.time()),'status':'completed','model':'aa-proof','output':[{'id':'msg_fixture','type':'message','status':'completed','role':'assistant','content':[{'type':'output_text','text':'fixture response','annotations':[]}]}],'usage':{'input_tokens':1,'output_tokens':1,'total_tokens':2}}
        body=('event: response.completed\ndata: '+json.dumps({'type':'response.completed','response':response})+'\n\n').encode()
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)

async def main():
    server=ThreadingHTTPServer(('127.0.0.1',0),Model);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix='aa-a8-native-') as directory:
            home=pathlib.Path(directory);native=home/'native';native.mkdir();project=home/'project';project.mkdir()
            (native/'config.toml').write_text(f'model="aa-proof"\nmodel_provider="aa-proof"\n[model_providers.aa-proof]\nname="isolated proof"\nbase_url="http://127.0.0.1:{server.server_port}/v1"\nwire_api="responses"\nrequires_openai_auth=false\n')
            (native/'auth.json').write_text('{"OPENAI_API_KEY":"isolated-fixture-only"}')
            with (home/'stderr').open('wb') as error:
                process=await asyncio.create_subprocess_exec('/opt/ai-runtimes/codex','app-server',cwd=project,env={'PATH':'/usr/bin:/bin','HOME':directory,'CODEX_HOME':str(native),'TZ':'Asia/Shanghai'},stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=error)
                waiters={};events=[];counter=0
                async def read():
                    while line:=await process.stdout.readline():
                        row=json.loads(line)
                        future=waiters.pop(row.get('id'),None)
                        if future is not None:
                            if not future.done():future.set_result(row)
                        else:events.append(row)
                reader=asyncio.create_task(read())
                async def rpc(method,params):
                    nonlocal counter
                    assert method in {'initialize','account/read','thread/start','turn/start','thread/goal/set','thread/goal/get','thread/goal/clear'}
                    counter+=1;future=asyncio.get_running_loop().create_future();waiters[counter]=future
                    process.stdin.write((json.dumps({'id':counter,'method':method,'params':params})+'\n').encode());await process.stdin.drain()
                    return await asyncio.wait_for(future,8)
                try:
                    init=await rpc('initialize',{'clientInfo':{'name':'aa-isolated-a8-proof','version':'1'},'capabilities':{'experimentalApi':True}});assert 'result' in init
                    process.stdin.write(b'{"method":"initialized"}\n');await process.stdin.drain()
                    identity=await rpc('account/read',{'refreshToken':False});assert (identity.get('result',{}).get('account') or {}).get('type') in {None,'apiKey'}
                    print(json.dumps({'identity':'isolated synthetic provider, native account null/API-key permitted; not ChatGPT account proof'}),flush=True)
                    for origin in ['direct','nativeGoal']:
                        started=await rpc('thread/start',{'cwd':str(project),'approvalPolicy':'never','sandbox':'read-only','ephemeral':False});assert 'result' in started,started
                        tid=started['result']['thread']['id'];offset=len(events)
                        if origin=='direct':reply=await rpc('turn/start',{'threadId':tid,'input':[{'type':'text','text':'Return fixture text only.'}]})
                        else:reply=await rpc('thread/goal/set',{'threadId':tid,'objective':'Return fixture text then finish.','status':'active'})
                        deadline=time.monotonic()+5
                        while time.monotonic()<deadline:
                            own=[e for e in events[offset:] if e.get('params',{}).get('threadId')==tid]
                            if any(e.get('method')=='turn/completed' for e in own):break
                            await asyncio.sleep(.05)
                        own=[e for e in events[offset:] if e.get('params',{}).get('threadId')==tid]
                        observed=[{'method':e.get('method'),'paramsKeys':sorted(e.get('params',{})),'turnKeys':sorted(e.get('params',{}).get('turn',{}))} for e in own if e.get('method','').startswith('turn/')]
                        print(json.dumps({'origin':origin,'rpcSucceeded':'result' in reply,'replyKeys':sorted(reply.get('result',{})),'rpcError':reply.get('error'),'observedNativeTurns':observed,'actualNativeStartObserved':any(e.get('method')=='turn/started' for e in own)}),flush=True)
                        if origin=='direct':assert any(e.get('method')=='turn/started' for e in own)
                        else:await rpc('thread/goal/clear',{'threadId':tid})
                finally:
                    process.terminate();await asyncio.wait_for(process.wait(),8);reader.cancel()
                    with contextlib.suppress(asyncio.CancelledError):await reader
    finally:server.shutdown();server.server_close();thread.join(timeout=3)
    print('No consumption RPC permitted; temporary HOME/model/native process cleaned.',flush=True)

asyncio.run(main())
