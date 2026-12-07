import hashlib,json,pathlib,subprocess,tarfile
repo=pathlib.Path.cwd();base='c4acdbcc35816b6a9304724a6f6a6a006910e85e'
p=subprocess.Popen(['git','archive','--format=tar',base,'docs/design'],stdout=subprocess.PIPE)
rows=[]
with tarfile.open(fileobj=p.stdout,mode='r|')as archive:
 for member in archive:
  if not member.isfile():continue
  handle=archive.extractfile(member)
  original=hashlib.file_digest(handle,'sha256').hexdigest()
  actual=repo/member.name
  with actual.open('rb')as current:now=hashlib.file_digest(current,'sha256').hexdigest()
  rows.append({'path':member.name,'historicalSHA256':original,'currentSHA256':now,'identical':original==now})
assert p.wait()==0
output=pathlib.Path(__file__).with_name('history-inventory.json');output.write_text(json.dumps({'baseline':base,'checked':len(rows),'allIdentical':all(r['identical']for r in rows),'files':rows},indent=2)+'\n')
print(json.dumps({'baseline':base,'checked':len(rows),'allIdentical':all(r['identical']for r in rows),'inventorySHA256':hashlib.sha256(output.read_bytes()).hexdigest()}))
assert len(rows)==1348 and all(r['identical']for r in rows)
