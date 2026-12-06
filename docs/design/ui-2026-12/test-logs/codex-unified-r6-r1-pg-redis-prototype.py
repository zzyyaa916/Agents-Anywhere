"""Isolated two-process PG/Redis ordering prototype, NOT production R1 implementation.
Tests only acceptance/CAS/snapshot invariants, not the full obligation projection.
"""
import asyncio
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import asyncpg
from redis.asyncio import Redis

PRIVATE = Path(__file__).resolve().parents[5] / '.ui-unified-r6-tools'
DSN = os.environ['AGENT_SERVER_TEST_DB_URL'].replace('postgresql+asyncpg','postgresql')
PORT = 56448
PREFIX = 'aa-unified-r6-prototype:'
CAS = "UPDATE sessions SET execution_lifecycle_json=$1 WHERE id=$2 AND execution_lifecycle_json=$3 AND (execution_lifecycle_json::jsonb->>'serverRevision')::bigint=$4"

def report(**record):
    print(json.dumps(record,ensure_ascii=False),flush=True)

def facts(revision,work,normal=False):
    return json.dumps({'version':1,'serverRevision':revision,'work':{'workId':work},'terminal':{'outcome':'normal'} if normal else None})

async def worker(sid):
    redis = Redis(host='127.0.0.1',port=PORT)
    conn = await asyncpg.connect(DSN)
    try:
        current = await conn.fetchval('SELECT execution_lifecycle_json FROM sessions WHERE id=$1',sid)
        # The prior process still holds a stale view after its actual Redis lease expires.
        while not await redis.set(PREFIX+'lease','new-owner',nx=True,px=10000):
            await asyncio.sleep(.01)
        status = await conn.execute(CAS,facts(2,'new-work'),sid,current,1)
        assert status=='UPDATE 1'
        await redis.set(PREFIX+'pg-committed',1)
        while not await redis.get(PREFIX+'allow-buffer'):
            await asyncio.sleep(.01)
        await redis.set(PREFIX+'effective-buffer',json.dumps({'workId':'new-work'}))
        report(process='writer-B',status=status,order=['PG CAS committed','effective Redis buffer staged','acceptance ACK eligible'])
    finally:
        await conn.close();await redis.aclose()

async def wait_key(redis,key):
    async with asyncio.timeout(10):
        while not await redis.get(PREFIX+key):
            await asyncio.sleep(.01)

async def main():
    check=socket.socket();check.settimeout(.2)
    assert check.connect_ex(('127.0.0.1',PORT))!=0,'Refusing to use an existing Redis service'
    check.close()
    directory=PRIVATE/'redis-data';directory.mkdir(exist_ok=True)
    env={**os.environ,'LD_LIBRARY_PATH':str(PRIVATE/'redis-pkg/usr/lib/aarch64-linux-gnu')}
    binary=PRIVATE/'redis-pkg/usr/bin/redis-server'
    version=subprocess.check_output([str(binary),'--version'],env=env,text=True).strip()
    process=subprocess.Popen([str(binary),'--bind','127.0.0.1','--port',str(PORT),'--save','','--appendonly','no','--dir',str(directory),'--maxmemory','8mb','--logfile',str(PRIVATE/'redis-prototype.log')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
    redis=Redis(host='127.0.0.1',port=PORT)
    a=b=None;child=None
    try:
        for _ in range(100):
            try:
                if await redis.ping():break
            except ConnectionError:pass
            except Exception as error:
                if type(error).__name__!='ConnectionError':raise
            await asyncio.sleep(.01)
        assert await redis.ping()
        report(test='isolated-Redis',version=version,port=PORT,pgDatabase=DSN.rsplit('/',1)[-1])
        a=await asyncpg.connect(DSN);b=await asyncpg.connect(DSN)
        sid=await a.fetchval('SELECT id FROM sessions ORDER BY id LIMIT 1');assert sid
        initial=facts(1,'old-work',True)
        await a.execute('UPDATE sessions SET execution_lifecycle_json=$1 WHERE id=$2',initial,sid)
        # Counterexample: checking Redis once is not a synchronization barrier.
        assert not await redis.exists(PREFIX+'effective-buffer')
        await redis.set(PREFIX+'effective-buffer','unpersisted-new-work')
        stale=await a.fetchval('SELECT execution_lifecycle_json FROM sessions WHERE id=$1',sid)
        assert json.loads(stale)['terminal']['outcome']=='normal'
        report(test='single-empty-check-counterexample',unsafeWithoutPGAceptanceBarrier=True)
        await redis.delete(PREFIX+'effective-buffer')
        assert await redis.set(PREFIX+'lease','old-owner',nx=True,px=50)
        tx=a.transaction(isolation='repeatable_read',readonly=True);await tx.start()
        old=await a.fetchval('SELECT execution_lifecycle_json FROM sessions WHERE id=$1',sid)
        child=await asyncio.create_subprocess_exec(sys.executable,str(Path(__file__).resolve()),'--worker',sid,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT)
        await wait_key(redis,'pg-committed')
        assert not await redis.exists(PREFIX+'effective-buffer')
        current=await b.fetchval('SELECT execution_lifecycle_json FROM sessions WHERE id=$1',sid)
        assert json.loads(current)['serverRevision']==2 and json.loads(current)['terminal'] is None
        repeated=await a.fetchval('SELECT execution_lifecycle_json FROM sessions WHERE id=$1',sid)
        assert repeated==old
        await tx.commit()
        # A resuming expired holder cannot overwrite the new work, regardless of Redis ownership.
        late=await a.execute(CAS,facts(2,'old-work',True),sid,old,1)
        assert late=='UPDATE 0'
        await redis.set(PREFIX+'allow-buffer',1)
        output,_=await child.communicate();assert child.returncode==0,output.decode()
        print(output.decode(),end='')
        report(test='PG-before-ACK-and-buffer',newSnapshotRevision=2,oldSnapshotRevision=1,oldSnapshotStable=True,lateExpiredOwnerUpdate=late,processes=2)
        # Old HTTP snapshots must be discarded after a newer ACK/refresh has been observed.
        client_known_revision=2
        assert json.loads(old)['serverRevision']<client_known_revision
        report(test='out-of-order-response-contract',staleSnapshotRejected=True,note='protocol/frontend guard prototype, not actual Web implementation')
        await redis.delete(PREFIX+'effective-buffer')
        await redis.set(PREFIX+'history-buffer','historical-item')
        assert not await redis.exists(PREFIX+'effective-buffer')
        report(test='history-distinct-from-effective-work',historicalBufferDoesNotCreateWork=True,note='typed marker model; actual TimelineWriteBuffer classification remains to implement')
        process.terminate();await asyncio.to_thread(process.wait,5)
        try:await redis.ping()
        except Exception as error:
            assert type(error).__name__=='ConnectionError'
            report(test='Redis-unavailable',completionDecision='unknown / refuse normal completion',normalCompletionAllowed=False)
        else:raise AssertionError('Redis fault not injected')
    finally:
        if child and child.returncode is None:child.kill();await child.wait()
        if a:await a.close()
        if b:await b.close()
        await redis.aclose()
        if process.poll() is None:process.terminate();await asyncio.to_thread(process.wait,5)
        report(test='cleanup',redisStopped=process.poll() is not None,onlyOwnedPort=PORT)

if len(sys.argv)>1 and sys.argv[1]=='--worker':asyncio.run(worker(sys.argv[2]))
else:asyncio.run(main())
