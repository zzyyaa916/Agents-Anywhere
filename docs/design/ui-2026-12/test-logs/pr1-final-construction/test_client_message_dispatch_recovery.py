"""Real PG/Redis service probes with synthetic transport/native facts; no model."""
import asyncio, os, uuid
import pytest
from unittest.mock import AsyncMock
from sqlalchemy import update
from conftest import _isolate_shared_database
from test_client_message_dispatch import (
    api, setup, Socket, FastManager, row, digest, receipts, RedisCoordinator,
    ConnectorRpcManager, SessionRunService, SessionRunConflictError,
    MessageCreateRequest, lc, ExecutionLifecycleNotificationHandler,
)

async def expire(store,sid,mid):
    async with store._engine.begin() as c:await c.execute(update(receipts).where(receipts.c.session_id==sid,receipts.c.client_message_id==mid).values(lease_expires_at='2000-01-01T00:00:00Z'))

def test_expired_claim_fences_old_attempt_and_concurrent_reclaim(api):
    svc,store,_,_,_,a,_=setup(api)
    async def run():
        old=await svc._claim_client_message(a,'lease','d');await expire(store,a,'lease')
        claims=await asyncio.gather(*[svc._claim_client_message(a,'lease','d') for _ in range(16)])
        winners=[r for r in claims if r['status']=='claimed']
        assert len(winners)==1,claims
        assert not await svc._start_client_dispatch(a,'lease',old['attemptId'])
        assert await svc._start_client_dispatch(a,'lease',winners[0]['attemptId'])
    asyncio.run(run())

def test_expired_sending_never_reclaims_or_allows_old_to_resend(api):
    svc,store,_,_,_,a,_=setup(api)
    async def run():
        old=await svc._claim_client_message(a,'lease','d');assert await svc._start_client_dispatch(a,'lease',old['attemptId'])
        await expire(store,a,'lease');assert (await svc._claim_client_message(a,'lease','d'))['status']=='unknown'
        assert (await row(store,a,'lease'))['state']=='unknown'
        assert not await svc._start_client_dispatch(a,'lease',old['attemptId'])
    asyncio.run(run())

def test_expiry_races_start_only_one_dispatch_qualification(api):
    svc,store,_,_,_,a,_=setup(api)
    async def run():
        for n in range(12):
            mid='race-'+str(n);old=await svc._claim_client_message(a,mid,'d');await expire(store,a,mid)
            started,new=await asyncio.gather(svc._start_client_dispatch(a,mid,old['attemptId']),svc._claim_client_message(a,mid,'d'))
            new_started=False
            if new['status']=='claimed':new_started=await svc._start_client_dispatch(a,mid,new['attemptId'])
            assert int(started)+int(new_started)<=1,(n,started,new,new_started)
    asyncio.run(run())

def test_late_outer_ok_runtime_unknown_not_dispatched(api):
    svc,store,mgr,dev,user,a,_=setup(api)
    async def run():
        sock=Socket(mgr,dev,ack=False);await mgr.register(dev,sock)
        try:
            with pytest.raises(SessionRunConflictError):await svc._send_message_admitted(await store.get_session(a),MessageCreateRequest(content='late runtime unknown',clientMessageId='late'),user_id=user)
            mgr.resolve_response(dev,{'id':sock.sent[-1]['id'],'ok':True,'result':{'ok':False,'code':'operation_outcome_unknown','phase':'outcome_unknown','messageAccepted':None}})
            await asyncio.sleep(.04)
            r=await row(store,a,'late');assert r['state']=='unknown',f"late runtime unknown falsely persisted {r['state']}: {r['result_json']}"
        finally:await mgr.close()
    asyncio.run(run())

async def native_finish(store,dev,sid,binding):
    for seq,event,extra in [(1,'started',{}),(2,'terminal',{'outcome':'normal','normalSource':'codex.turn.completed'}),(3,'drained',{})]:
        await ExecutionLifecycleNotificationHandler(store).apply(connector_id=dev,method='session.executionLifecycle',params={'sessionId':sid,'runtime':'codex','runtimeId':'codex','event':event,'instanceId':'audit-host','hostEpoch':'audit-host','nativeExecutionId':'audit-native','observationSeq':seq,'executionBinding':binding,**extra})

@pytest.mark.parametrize('crash',[False,True])
def test_native_finish_before_unknown_persistence_is_not_lost(api,crash):
    svc,store,mgr,dev,user,a,_=setup(api)
    async def run():
        await store.record_connector_connection(dev,instance_id='audit-host')
        if crash:
            claim=await svc._claim_client_message(a,'early','d');binding=await svc._accept_execution_work(a,source='user');await svc._bind_client_message(a,'early',claim['attemptId'],binding);await svc._start_client_dispatch(a,'early',claim['attemptId'])
            await native_finish(store,dev,a,binding)
            await expire(store,a,'early')
            await svc._claim_client_message(a,'early','d')
        else:
            class Early(Socket):
                async def send_json(self,p):
                    self.sent.append(p);await native_finish(store,dev,a,p['params']['executionBinding'])
            # This case synchronously writes three real PG facts inside the
            # synthetic transport. Keep them before ACK timeout; the separate
            # 20ms queue/write deadline test remains unchanged.
            async def early_request(*args, **kwargs):
                kwargs['timeout'] = 0.5
                return await ConnectorRpcManager.request(mgr, *args, **kwargs)
            mgr.request = early_request
            await mgr.register(dev,Early(mgr,dev,ack=False))
            try:
                with pytest.raises(SessionRunConflictError):await svc._send_message_admitted(await store.get_session(a),MessageCreateRequest(content='native before ACK timeout',clientMessageId='early'),user_id=user)
            finally:await mgr.close()
        reg,_=await store.read_execution_lifecycle(a);assert lc.execution_finished_normally(reg)
        r=await row(store,a,'early');assert r['state']=='dispatched',f"native complete precedes unknown write: durable receipt remains {r['state']}"
    asyncio.run(run())

def test_late_dispatched_cannot_regress_to_unknown_same_attempt(api):
    svc,store,_,_,_,a,_=setup(api)
    async def run():
        claim=await svc._claim_client_message(a,'regress','d')
        await svc._finish_client_message(a,'regress',claim['attemptId'],'dispatched',result={'accepted':True})
        await svc._finish_client_message(a,'regress',claim['attemptId'],'unknown',error_code='late_main_timeout')
        assert (await row(store,a,'regress'))['state']=='dispatched','same attempt outcome regressed after success'
    asyncio.run(run())

def test_real_redis_routed_late_ack_reconciles(api):
    svc,store,_,dev,user,a,_=setup(api)
    async def run():
        prefix='v76-late-'+uuid.uuid4().hex
        ca=RedisCoordinator(os.environ['AUDIT_REDIS_URL'],prefix=prefix);cb=RedisCoordinator(os.environ['AUDIT_REDIS_URL'],prefix=prefix)
        owner=ConnectorRpcManager(ca);caller=FastManager(cb);svc._manager=caller
        await owner.start();await caller.start();sock=Socket(owner,dev,ack=False);await owner.register(dev,sock)
        try:
            with pytest.raises(SessionRunConflictError):await svc._send_message_admitted(await store.get_session(a),MessageCreateRequest(content='routed late ACK',clientMessageId='routed-late'),user_id=user)
            await asyncio.sleep(.08)
            owner.resolve_response(dev,{'id':sock.sent[-1]['id'],'ok':True,'result':{'accepted':True}})
            await asyncio.sleep(.05)
            assert (await row(store,a,'routed-late'))['state']=='dispatched','routed owner timed out without forwarding late response'
        finally:
            await caller.close();await owner.close()
            keys=[k async for k in ca.client.scan_iter(prefix+':*')]
            if keys:await ca.client.delete(*keys)
            await ca.close();await cb.close()
    asyncio.run(run())

def test_superseded_claim_cannot_overwrite_winner_lifecycle(api):
    old,store,mgr,dev,user,a,_=setup(api)
    async def run():
        sock=Socket(mgr,dev);await mgr.register(dev,sock)
        winner=SessionRunService(store,mgr,None);winner._ensure_session_runtime_running=AsyncMock();winner._read_runtime_status=AsyncMock(return_value='idle');winner._require_session_capability=AsyncMock()
        reached=asyncio.Event();release=asyncio.Event();accept=old._accept_execution_work
        async def delayed(*args,**kwargs):reached.set();await release.wait();return await accept(*args,**kwargs)
        old._accept_execution_work=delayed
        p=MessageCreateRequest(content='same work retry',clientMessageId='superseded')
        task=asyncio.create_task(old._send_message_admitted(await store.get_session(a),p,user_id=user))
        try:
            await asyncio.wait_for(reached.wait(),2);await expire(store,a,'superseded')
            assert (await winner._send_message_admitted(await store.get_session(a),p,user_id=user)).ok
            before,_=await store.read_execution_lifecycle(a);winning_binding=sock.sent[0]['params']['executionBinding'];assert before['work']['workId']==winning_binding['workId']
            release.set()
            with pytest.raises(SessionRunConflictError):await task
            after,_=await store.read_execution_lifecycle(a)
            assert len(sock.sent)==1,'do not duplicate dispatch'
            assert after['work']['workId']==winning_binding['workId'],'fenced old claim still replaced dispatched winner lifecycle before transport CAS'
        finally:
            release.set();await asyncio.gather(task,return_exceptions=True);await mgr.close()
    asyncio.run(run())

def test_public_expired_sending_reaches_native_reconciliation(api):
    svc,store,_,dev,user,a,_=setup(api)
    async def run():
        await store.record_connector_connection(dev,instance_id='audit-host')
        p=MessageCreateRequest(content='crash sending public retry',clientMessageId='public-sending')
        claim=await svc._claim_client_message(a,'public-sending',digest(p));binding=await svc._accept_execution_work(a,source='user');await svc._bind_client_message(a,'public-sending',claim['attemptId'],binding);assert await svc._start_client_dispatch(a,'public-sending',claim['attemptId']);await expire(store,a,'public-sending')
        with pytest.raises(SessionRunConflictError):await svc.send_message(a,p,user_id=user)
        before=await row(store,a,'public-sending')
        await native_finish(store,dev,a,binding)
        after=await row(store,a,'public-sending')
        assert after['state']=='dispatched',f"public lookup returns unknown without transitioning expired sending: before={before['state']}, after trusted native={after['state']}"
    asyncio.run(run())
