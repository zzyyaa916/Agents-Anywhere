import asyncio,json,datetime
from pathlib import Path
import asyncpg
base=Path(__file__).resolve().parent;dest=Path((base/'latest-takeover-snapshot.path').read_text().strip());sid='sess_5O07Lhbvu1lvCA'
async def main():
 c=await asyncpg.connect(user='codex_takeover_test',host='/var/lib/ai-agents/codex/pr1-winlink-sockets',port=56621,database='aa_pr1_windows_link_test',timeout=5,command_timeout=5)
 try:
  await c.execute('SET default_transaction_read_only = on')
  rows=await c.fetch('select * from timeline_items where session_id=$1 order by order_seq,updated_seq',sid)
  (dest/'target-timeline.private.json').write_text(json.dumps([dict(r) for r in rows],default=str,indent=2)+'\n')
  print('timeline rows',len(rows));print('columns',list(rows[0].keys()) if rows else [])
  for r in list(rows)[:1]+list(rows)[-3:]:
   b=json.loads(r['payload_json']);print(json.dumps({'id':r['id'],'type':r['type'],'status':r['status'],'role':r['role'],'time':r['item_time'],'contentPreview':str(b.get('content'))[:800],'source':b.get('source')},default=str,ensure_ascii=False))
 finally:await c.close()
asyncio.run(main())
