"""Seed disposable aa_s1_arch_test with one user/connector/project/session via real repositories (then SQL fan-out)."""
import asyncio,os,tempfile
os.environ['AGENT_SERVER_DB_URL']='postgresql+asyncpg://s1_test@127.0.0.1:56457/aa_s1_arch_test'; os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
from agent_server.infra.repositories.facade import Store
async def main():
  s=Store()
  try:
    await s.create_user(user_id='usr_arch',password_hash='x')
    c,_,_=await s.create_connector(name='arch',user_id='usr_arch')
    d=tempfile.mkdtemp(prefix='r1-arch-',dir='/var/tmp')
    p=await s.create_project(user_id='usr_arch',connector_id=c.id,name='arch',workspace_path=d,manually_created=True)
    x=await s.create_session(connector_id=c.id,project_id=p.id,user_id='usr_arch',runtime='codex',external_session_id='arch-0',title='arch',cwd=d)
    print(c.id,p.id,x.id)
  finally: await s._engine.dispose()
asyncio.run(main())
