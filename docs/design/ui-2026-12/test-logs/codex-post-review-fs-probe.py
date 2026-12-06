import json,pathlib,httpx,hashlib
base=pathlib.Path(__file__).resolve().parent;a=json.loads((base/'credentials.json').read_text());c=httpx.Client(base_url='http://127.0.0.1:18774',headers={'Authorization':'Bearer '+a['accessToken']},timeout=20)
for action,path in [('list',a['root']),('list',a['root']+'/nested'),('read',a['root']+'/nested/note.txt')]:
 r=c.post('/api/v2/connectors/'+a['connectorId']+'/fs/'+action,json={'path':path,'root':a['root']},params={'root':a['root']});r.raise_for_status();data=r.json()
 if action=='read':
  d=c.get(data['result']['downloadUrl']);d.raise_for_status();actual=hashlib.sha256(d.content).hexdigest();assert actual==data['result']['sha256'];assert d.text=='isolated real file RPC content\n'
  for k in ['token','downloadUrl']:data['result'].pop(k,None)
  data['downloadedBytes']=len(d.content);data['actualSHA256']=actual
 print(json.dumps({'operation':action,'httpStatus':r.status_code,'data':data},ensure_ascii=False))
