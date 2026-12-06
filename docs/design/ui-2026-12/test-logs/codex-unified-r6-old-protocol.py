"""Source-level compatibility probe, NOT a real 2.8.0 desktop/mobile connection."""
import asyncio
import hashlib
import json
import subprocess
import sys
import types

from connector.runtime_protocol import RuntimeOperationResult
from connector.runtimes.codex.account_activity import account_binding_enabled
from connector.server.runtime_turn_rpc import dispatch_session_send_message

path='connector/connector/server/runtime_rpc_params.py'
source=subprocess.check_output(['git','show','v2.8.0-fork:'+path])
module=types.ModuleType('aa_old_runtime_rpc_params');sys.modules[module.__name__]=module
exec(compile(source,'v2.8.0-fork/'+path,'exec'),module.__dict__)
base={'runtime':'codex','runtimeId':'codex','sessionId':'isolated-session','externalSessionId':'isolated-thread','content':'ordinary message','clientMessageId':'isolated-message'}
for enabled in (False,True):
    parsed=module.TurnStartParams.parse({**base,'autoResetAccountBinding':enabled})
    assert parsed.content==base['content']
    created=module.SessionCreateParams.parse({**base,'autoResetAccountBinding':enabled})
    assert created.session_id==base['sessionId']
observed=[]
class Runtime:
    async def start_turn(self,*args,**kwargs):
        observed.append(account_binding_enabled())
        return RuntimeOperationResult(ok=True,result={'accepted':True})
async def probe():
    for fields in ({},{'autoResetAccountBinding':True},{'autoResetAccountBinding':False},{'autoResetAccountBinding':'true'}):
        await dispatch_session_send_message(Runtime(),{**base,**fields})
asyncio.run(probe())
assert observed==[False,True,False,False]
assert not account_binding_enabled()
print(json.dumps({'oldTag':'v2.8.0-fork','oldCommit':subprocess.check_output(['git','rev-parse','v2.8.0-fork^{commit}'],text=True).strip(),'oldParserSHA256':hashlib.sha256(source).hexdigest(),'oldCreateAndSendAcceptOptionalField':True,'newConnectorOldMessageDefaultsToNoBinding':True,'perRequestScopeAndStrictBoolean':observed,'realOldDesktopMobileConnection':'NOT TESTED'},indent=2))
