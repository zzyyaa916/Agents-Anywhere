"""Supplemental acceptance checks: actual PG and service, deterministic upstream RPC only."""
import asyncio,sys
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path.cwd()/'server/tests'))
from test_ui_backend import api,device
from conftest import _isolate_shared_database
from agent_server.services.codex_credits import CodexCreditsService

@pytest.mark.parametrize('scenario', ['off','weekly-not-exhausted','short-reset','no-card','expired-card',
    'unavailable','consume-failure','consume-unknown','legacy','invalid-age','old-cache','slow-response','spoofed-receipt'])
def test_safety_gates_and_failure_receipts(device,scenario):
 async def run():
  d=device;now=1796464984.1246083;calls=[];ticks=iter([0,130] if scenario=='slow-response' else [0,0]*5)
  reading={'status':'available','fetchedAt':now*1000,'ageSeconds':0,
   'windows':[{'kind':'weekly','remainingPercent':0,'resetsAt':(now+4*86400)*1000}],
   'resetCredits':{'available':1,'credits':[{'id':'gate-card','expiresAt':(now+86400)*1000}]}}
  if scenario=='weekly-not-exhausted':reading['windows'][0]['remainingPercent']=1
  if scenario=='short-reset':reading['windows'][0]['resetsAt']=(now+2*86400)*1000
  if scenario=='no-card':reading['resetCredits']={'available':0,'credits':[]}
  if scenario=='expired-card':reading['resetCredits']['credits'][0]['expiresAt']=(now-1)*1000
  if scenario=='unavailable':reading['status']='unavailable'
  if scenario in {'legacy','spoofed-receipt'}:del reading['ageSeconds']
  if scenario=='spoofed-receipt':
   reading['freshness']={'receivedAt':now,'sampleAgeSeconds':0}
   reading['resetCredits']['freshness']=reading['freshness']
  if scenario=='invalid-age':reading['ageSeconds']=float('nan')
  if scenario=='old-cache':reading['ageSeconds']=121
  async def sources(user):return {'a'*64:{'connector_id':d.connector,'runtime_id':'codex'}}
  async def request(connector,method,params,**kwargs):
   calls.append(method)
   if method=='codexUsage.read':return reading
   if scenario=='consume-failure':raise TimeoutError('ambiguous debit')
   return {'outcome':'unavailable' if scenario=='consume-unknown' else 'reset'}
  service=CodexCreditsService(d.store,SimpleNamespace(request=request),clock=lambda:now,monotonic=lambda:next(ticks))
  service.sources=sources
  await d.store.set_ai_preferences(d.user,{'autoConsumeResetCredit':scenario!='off'})
  await service.automatic(d.user)
  if scenario in {'consume-failure','consume-unknown'}:
   await service.automatic(d.user)
   assert calls.count('codexUsage.consume')==1
  else:assert calls.count('codexUsage.consume')==0
  assert not await d.store.notifications(d.user)
 asyncio.run(run())
