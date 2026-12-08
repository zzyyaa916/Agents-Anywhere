from pathlib import Path
import datetime,hashlib,json,os,subprocess
w=Path(__file__).resolve().parents[2];repo=w/'ui-pr1-independent-codex';out=repo/'docs/design/ui-2026-12/test-logs/pr1-direct-rereview-20261208'
p=Path('/home/aa-fork/.agents-anywhere-fork/native/codex/sessions/2026/12/07/rollout-2026-12-07T11-13-50-01a25035-c21a-75a1-9e57-13aef5b899b7.jsonl')
lines=p.read_bytes().splitlines(keepends=True); selected=[]
for n,line in enumerate(lines[:1208],1):
 d=json.loads(line);payload=d.get('payload',{})
 if n==1:
  meta={k:payload.get(k) for k in ['id','originator','source','cwd','cli_version']};meta['timestamp']=d.get('timestamp')
 if n in [1191,1195,1199,1202]:
  s={'line':n,'timestamp':d.get('timestamp'),'recordSHA256':hashlib.sha256(line).hexdigest(),'type':payload.get('type'),'call_id':payload.get('call_id')}
  if payload.get('type')=='custom_tool_call':
   s['tool']=payload.get('name');s['input']=payload.get('input');s['turn_id']=payload.get('internal_chat_message_metadata_passthrough',{}).get('turn_id')
  else:
   raw=str(payload.get('output',''));s['summary']='matching call output records successful commit/push' if n==1195 else 'local HEAD and remote HEAD both 64ad6903201ce4b4d14f97e97a43f90284be9af4'
   s['hasExpectedCommit']='64ad6903' in raw
  selected.append(s)
git=lambda *args:subprocess.check_output(['git',*args],cwd=repo,text=True).strip()
d={'recordedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'actualReviewer':'Codex, current independent-review session; not DSH','currentSessionId':os.getenv('CODEX_SESSION_ID'),'currentThreadId':os.getenv('CODEX_THREAD_ID'),'currentOSIdentity':subprocess.check_output(['id'],text=True).strip(),'historicalSessionMeta':meta,'sessionSource':str(p),'historicalPrefixLines':1208,'historicalPrefixSHA256':hashlib.sha256(b''.join(lines[:1208])).hexdigest(),'selectedCommitAndPushRecords':selected,'commit64ad6903':git('show','-s','--format=fuller','64ad6903'),'reflog':git('reflog','-3','--date=iso'),'sharedGitIdentityConfig':git('config','--show-origin','--get-regexp',r'user\.(name|email)'),'establishedCodexGitIdentity':git('show','-s','--format=%an <%ae>','02aa234e'),'finding':'64ad6903 used inherited DSH name/email in the shared repository config. This is a Git metadata attribution defect; tool-call/session records show Codex executed review and commit. Git author does not prove the actual operator. No DSH agent was invoked; no historical rewrite. Current report commit uses the already established Codex identity via per-command options, without changing shared config.','identityLimits':'Local execution/session records support attribution to this Codex session; they are not an independently signed human or OAuth identity proof. Historical full session not published to avoid unrelated user data.'}
(out/'reviewer-identity.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'historicalSession':meta['id'],'matchedCommitRecords':len(selected),'sharedGitAuthor':'DSH','actualReviewer':'Codex','historyRewritten':False}))
