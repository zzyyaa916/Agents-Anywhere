"""Candidate contract probes: real PostgreSQL/Redis + synthetic runtime/socket facts.
NOT real model acceptance. Failed assertions are retained, not xfailed.
"""
import asyncio,hashlib,json,os,subprocess,sys,uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from sqlalchemy import select,update
from conftest import _isolate_shared_database  # noqa: F401
from test_connector_deletion import api,create_device,create_project,add_session  # noqa: F401
from agent_server.services.session_run import SessionRunService,SessionRunConflictError
from agent_server.core.models import MessageCreateRequest
from agent_server.infra.db.schema import client_message_receipts as receipts
from agent_server.infra.connector_rpc import ConnectorRpcManager,ConnectorDispatchUnknownError,ConnectorDispatchNotStartedError
from agent_server.infra.redis_coordinator import RedisCoordinator
from agent_server.services.connector_notifications import ExecutionLifecycleNotificationHandler
from agent_server.core import execution_lifecycle as lc

class Socket:
    def __init__(self,manager,device,ack=True):self.manager=manager;self.device=device;self.ack=ack;self.sent=[]
    async def send_json(self,p):
        self.sent.append(p)
        if self.ack:self.manager.resolve_response(self.device,{'id':p['id'],'ok':True,'result':{'accepted':True,'nativeTurn':'synthetic-turn'}})
    async def close(self,**kwargs):pass

class FastManager(ConnectorRpcManager):
    async def request(self,*args,**kwargs):
        kwargs['timeout']=.03
        return await super().request(*args,**kwargs)

def setup(api):
    client,headers=api;dev=create_device(client,headers);proj=create_project(client,headers,dev,'final28dd');a=add_session(client,dev,proj,'native-a');b=add_session(client,dev,proj,'native-b')
    store=client.app.state.store;manager=FastManager();svc=SessionRunService(store,manager,None)
    svc._ensure_session_runtime_running=AsyncMock();svc._read_runtime_status=AsyncMock(return_value='idle');svc._require_session_capability=AsyncMock()
    owner=asyncio.run(store.get_connector(dev)).userId
    return svc,store,manager,dev,owner,a,b

async def row(store,sid,mid):
    async with store._engine.connect() as c:return (await c.execute(select(receipts).where(receipts.c.session_id==sid,receipts.c.client_message_id==mid))).mappings().one_or_none()

def digest(p):return hashlib.sha256(json.dumps(p.model_dump(mode='json',exclude={'clientMessageId'}),sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def test_concurrent_two_services_one_claim(api):
    svc,store,_,_,_,a,_=setup(api)
    async def run():
        other=SessionRunService(store,None,None)
        rs=await asyncio.gather(*[(svc if i%2 else other)._claim_client_message(a,'same','d') for i in range(16)])
        assert sum(x['status']=='claimed' for x in rs)==1
        assert sum(x['status']=='in_progress' for x in rs)==15
    asyncio.run(run())

def test_failed_retry_new_attempt_fences_old_result(api):
    svc,store,_,_,_,a,_=setup(api)
    async def run():
        old=await svc._claim_client_message(a,'m','d');await svc._finish_client_message(a,'m',old['attemptId'],'failed')
        new=await svc._claim_client_message(a,'m','d');assert new['status']=='claimed';assert old['attemptId']!=new['attemptId']
        await svc._finish_client_message(a,'m',old['attemptId'],'dispatched',result={'stale':True})
        r=await row(store,a,'m');assert r['state']=='claimed';assert r['attempt_id']==new['attemptId']
    asyncio.run(run())

def test_conflict_and_cross_session_isolation(api):
    svc,_,_,_,_,a,b=setup(api)
    async def run():
        assert (await svc._claim_client_message(a,'m','d1'))['status']=='claimed'
        assert (await svc._claim_client_message(a,'m','d2'))['status']=='conflict'
        assert (await svc._claim_client_message(b,'m','d2'))['status']=='claimed'
    asyncio.run(run())

def test_dispatched_replays_original_and_unknown_not_success(api):
    svc,_,_,_,_,a,_=setup(api)
    async def run():
        x=await svc._claim_client_message(a,'m','d');await svc._finish_client_message(a,'m',x['attemptId'],'dispatched',result={'original':{'v':1}})
        assert await svc._claim_client_message(a,'m','d')=={'status':'duplicate','result':{'original':{'v':1}}}
        x=await svc._claim_client_message(a,'u','d');await svc._finish_client_message(a,'u',x['attemptId'],'unknown')
        assert (await svc._claim_client_message(a,'u','d'))['status']=='unknown'
    asyncio.run(run())

@pytest.mark.parametrize('kind',['busy','stopped'])
def test_precheck_failure_then_same_id_retry(api,kind):
    svc,store,mgr,dev,user,a,_=setup(api)
    async def run():
        sock=Socket(mgr,dev);await mgr.register(dev,sock)
        try:
            p=MessageCreateRequest(content='protocol probe',clientMessageId='retry')
            session=await store.get_session(a)
            if kind=='busy':svc._read_runtime_status.return_value='running'
            else:svc._ensure_session_runtime_running.side_effect=SessionRunConflictError('runtime_not_started')
            with pytest.raises(SessionRunConflictError):await svc._send_message_admitted(session,p,user_id=user)
            assert await row(store,a,'retry') is None
            svc._read_runtime_status.return_value='idle';svc._ensure_session_runtime_running.side_effect=None
            assert (await svc._send_message_admitted(session,p,user_id=user)).ok
            assert (await row(store,a,'retry'))['state']=='dispatched';assert len(sock.sent)==1
        finally:await mgr.close()
    asyncio.run(run())

def test_original_result_replay_not_blocked_by_current_busy(api):
    svc,store,_,_,user,a,_=setup(api)
    async def run():
        p=MessageCreateRequest(content='original',clientMessageId='replay');x=await svc._claim_client_message(a,'replay',digest(p));await svc._finish_client_message(a,'replay',x['attemptId'],'dispatched',result={'original':'result'})
        svc._read_runtime_status.return_value='running'
        result=await svc._send_message_admitted(await store.get_session(a),p,user_id=user)
        assert result.ok and result.result=={'original':'result'}
    asyncio.run(run())

def test_real_process_crash_claim_is_recovered_not_permanent_in_progress(api):
    svc,store,_,_,_,a,_=setup(api)
    # Independent process really commits claim, then exits abnormally before dispatch.
    code="""import asyncio,os,json
from types import SimpleNamespace
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from agent_server.services.session_run import SessionRunService
async def run():
 e=create_async_engine(os.environ['AGENT_SERVER_TEST_DB_URL'],poolclass=NullPool)
 r=await SessionRunService(SimpleNamespace(_engine=e),None,None)._claim_client_message(os.environ['AUDIT_SID'],'crashed','d')
 print(json.dumps(r),flush=True)
asyncio.run(run());os._exit(73)
"""
    child=subprocess.run([sys.executable,'-c',code],env=dict(os.environ,AUDIT_SID=a),capture_output=True,text=True)
    assert child.returncode==73,child.stderr
    assert json.loads(child.stdout)['status']=='claimed'
    async def run():
        async with store._engine.begin() as c:await c.execute(update(receipts).where(receipts.c.session_id==a).values(updated_at='2000-01-01T00:00:00Z',lease_expires_at='2000-01-01T00:00:00Z'))
        result=await svc._claim_client_message(a,'crashed','d')
        assert result['status']=='claimed',f'expired pre-send claim not safely reclaimed: {result}'
    asyncio.run(run())

@pytest.mark.parametrize('with_id',[True,False])
def test_trusted_late_native_result_reconciles_unknown(api,with_id):
    svc,store,mgr,dev,user,a,_=setup(api)
    async def run():
        await store.record_connector_connection(dev,instance_id='audit-host')
        sock=Socket(mgr,dev,ack=False);await mgr.register(dev,sock)
        try:
            p=MessageCreateRequest(content='accepted but ACK lost',clientMessageId='late' if with_id else None)
            with pytest.raises(SessionRunConflictError):await svc._send_message_admitted(await store.get_session(a),p,user_id=user)
            params=sock.sent[-1]['params'];binding=params['executionBinding']
            # Real manager drops a late ACK after timeout; no callback is invented.
            mgr.resolve_response(dev,{'id':sock.sent[-1]['id'],'ok':True,'result':{'accepted':True,'nativeTurn':'audit-native'}})
            for seq,event,extra in [(1,'started',{}),(2,'terminal',{'outcome':'normal','normalSource':'codex.turn.completed'}),(3,'drained',{})]:
                await ExecutionLifecycleNotificationHandler(store).apply(connector_id=dev,method='session.executionLifecycle',params={'sessionId':a,'runtime':'codex','runtimeId':'codex','event':event,'instanceId':'audit-host','hostEpoch':'audit-host','nativeExecutionId':'audit-native','observationSeq':seq,'executionBinding':binding,**extra})
            reg,_=await store.read_execution_lifecycle(a)
            assert lc.execution_finished_normally(reg),'trusted same-attempt terminal/drain cannot reconcile unknown control'
            if with_id:assert (await row(store,a,'late'))['state']=='dispatched','late result never reconciles receipt'
        finally:await mgr.close()
    asyncio.run(run())

def test_rpc_timeout_includes_send_queue_and_write():
    async def run():
        mgr=ConnectorRpcManager();gate=asyncio.Event()
        class Blocked(Socket):
            async def send_json(self,p):await gate.wait()
        await mgr.register('d',Blocked(mgr,'d'))
        task=asyncio.create_task(mgr.request('d','session.send_message',{},timeout=.02))
        try:
            await asyncio.sleep(.12)
            assert task.done(),'timeout applies only after send_json, write remains unbounded'
        finally:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
            await mgr.close()
    asyncio.run(run())

def test_real_redis_routed_presend_failure_keeps_not_started():
    async def run():
        prefix='final28dd-'+uuid.uuid4().hex
        a=RedisCoordinator(os.environ['AUDIT_REDIS_URL'],prefix=prefix);b=RedisCoordinator(os.environ['AUDIT_REDIS_URL'],prefix=prefix)
        owner=ConnectorRpcManager(a);caller=ConnectorRpcManager(b)
        await owner.start();await caller.start()
        try:
            conn=await owner.register('d',Socket(owner,'d'))
            lease=await caller._get_lease('d')
            conn.draining=True  # owner starts drain after caller's lease snapshot
            with pytest.raises(ConnectorDispatchNotStartedError):
                await caller._route(lease,{'type':'request','connectorId':'d','method':'session.send_message','params':{}},timeout=1)
        finally:
            await caller.close();await owner.close()
            keys=[k async for k in a.client.scan_iter(prefix+':*')]
            if keys:await a.client.delete(*keys)
            await a.close();await b.close()
    asyncio.run(run())


def test_late_ack_reconciles_persisted_unknown_receipt(api):
    svc,store,mgr,dev,user,a,_=setup(api)
    async def run():
        sock=Socket(mgr,dev,ack=False);await mgr.register(dev,sock)
        try:
            p=MessageCreateRequest(content='late ACK only',clientMessageId='late-ack')
            with pytest.raises(SessionRunConflictError):await svc._send_message_admitted(await store.get_session(a),p,user_id=user)
            assert (await row(store,a,'late-ack'))['state']=='unknown'
            mgr.resolve_response(dev,{'id':sock.sent[-1]['id'],'ok':True,'result':{'accepted':True}})
            await asyncio.sleep(.01)
            assert (await row(store,a,'late-ack'))['state']=='dispatched','late ACK is discarded, receipt stays unknown'
        finally:await mgr.close()
    asyncio.run(run())


def test_stale_attempt_control_cannot_mark_continued_work_unknown(api):
    svc,store,_,_,_,a,_=setup(api)
    async def run():
        old=await svc._accept_execution_work(a,source='user')
        await store.transition_execution_lifecycle(a,lambda cur:lc.continue_work(cur,work_id=old['workId'],attempt_id=lc.new_id()))
        before,_=await store.read_execution_lifecycle(a)
        assert before['work']['attemptId']!=old['attemptId']
        await svc._control_execution_work(a,old,'unknown')
        after,_=await store.read_execution_lifecycle(a)
        assert after['control'] is None,'old attempt callback marks the newer attempt unknown because only workId is fenced'
    asyncio.run(run())


def test_existing_runtime_unknown_payload_is_not_definite_failure(api):
    from connector.runtime_protocol import RuntimeOperationResult
    from connector.server.runtime_rpc_payloads import operation_result_payload
    svc,store,mgr,dev,user,a,_=setup(api)
    async def run():
        # Existing ACP runtime emits this exact acceptance-unknown shape.
        payload=operation_result_payload(RuntimeOperationResult(ok=False,code='operation_outcome_unknown',result={'ok':False,'messageAccepted':None,'phase':'outcome_unknown'}))
        class UnknownSocket(Socket):
            async def send_json(self,p):
                self.sent.append(p);self.manager.resolve_response(self.device,{'id':p['id'],'ok':True,'result':payload})
        await mgr.register(dev,UnknownSocket(mgr,dev))
        try:
            with pytest.raises(SessionRunConflictError):await svc._send_message_admitted(await store.get_session(a),MessageCreateRequest(content='runtime acceptance unknown',clientMessageId='runtime-unknown'),user_id=user)
            state=(await row(store,a,'runtime-unknown'))['state']
            assert state=='unknown',f'explicit operation_outcome_unknown classified {state}; retry may duplicate native work'
        finally:await mgr.close()
    asyncio.run(run())
