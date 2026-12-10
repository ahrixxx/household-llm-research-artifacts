import json,shutil,tempfile,sys,subprocess
from pathlib import Path
import phase2_main50_retry42_offpeak_20261203 as prior
base=prior.base;launch=prior.launch;LIVE=prior.LIVE
OUT=LIVE/'resume_20261204'

engine=prior.engine
TARGETS={'main039_B':(6,'m006_p000'),'main049_D1':(7,'m007_p000')}
def install():
 prior.install()

def pending():
 rows=base.prior.prior.pending();unsent=[];unknown=[]
 for x in rows:
  ns=x['namespace'];name=ns['household']+'_'+ns['condition'];key=Path(x['request']).stem
  if not x['provider_present'] and not x['budget_present']:
   unsent.append(x);continue
  assert x['provider_present'] and x['budget_present']
  folder=(LIVE/x['request']).parent.parent
  if name=='main042_D1' and key=='m019_p000':
   assert (folder/'response'/(key+'_user_429_retry1.json')).exists();continue
  if name in ['main023_D1','main024_C']:
   assert (folder/'response'/ (key+'_user_402_retry1.json')).exists();continue
  if name in ['main015_D0','main023_D0']:
   assert (folder/'response'/ (key+'_user_pause_retry1.json')).exists();continue
  if name in ['main017_D1','main039_B','main049_D1']:
   f=list((LIVE/'provider_journal').glob('*/response/'+x['provider_key']+'.json'))
   assert len(f)==1 and json.loads(f[0].read_text())['data']['finish_reason']=='length'
   if name=='main017_D1':
    assert (folder/'response'/ (key+'_user_retry1.json')).exists();continue
   unknown.append(x);continue
  assert name=='main020_C' and key=='m019_p000'
  assert not list((LIVE/'provider_journal').glob('*/response/'+x['provider_key']+'.json'))
  unknown.append(x)
 assert len(unknown)==3 and len(unsent)==9
 return unsent,unknown

def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  proof,unknown=pending()
  original={str(p.relative_to(LIVE)):base.sha(p)for p in (LIVE/'records_prompt_v53_full_memory').rglob('*.json')}
  with tempfile.TemporaryDirectory()as td:
   root=Path(td);subprocess.run(['/bin/cp','-cR',str(LIVE/'records_prompt_v53_full_memory'),str(root/'records_prompt_v53_full_memory')],check=True,capture_output=True);ids={}
   for d in (root/'records_prompt_v53_full_memory').iterdir():
    j=json.loads((d/'config/run.json').read_text());ids[base.digest(j['namespace'])]=j['data']['model']
   paths=launch.run.build_paths(root,lambda ns:base.prior.base.NoCall(ids[base.digest(ns)]));cycles=0;executions=0
   for name,en,env in paths:
    for rec in en.store.list('execution'):
     m=rec['month'];state=env.initial_state()if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m);ex=rec['data'];v=env.preview(env.open_month(state,m,obs),obs,ex['requested_action']);assert v['action']==ex['action']and v['closing_state']==ex['closing_state']and v['calculation']['liquid_asset_identity_residual_krw']==0;executions+=1
     if en.store.get('event',f'm{m:03d}_complete'):assert en.step(obs)['status']=='COMPLETE';cycles+=1
   progress=json.loads((LIVE/'progress.json').read_text());assert cycles==sum(x['completed_cycles']for x in progress['paths'])and executions==sum(x['completed_months']for x in progress['paths'])
   assert launch.run.checkpoint(paths)['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
   for p,h in original.items():assert base.sha(root/p)==h
  for p,h in original.items():assert base.sha(LIVE/p)==h
  launch.run.atomic(OUT/'preservation.json',original)
  launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,unsent=proof,unknown=unknown,held_without_retry=list(TARGETS),prior_sha256=base.sha(prior.__file__),runtime_sha256=base.sha(__file__),paid_calls=0))
 print('PASS',cycles,executions, 'unsent',len(proof),flush=True)
def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE'and v['runtime_sha256']==base.sha(__file__)
 assert v['prior_sha256']==base.sha(prior.__file__)
 install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert pending()==(v['unsent'],v['unknown'])
   for p,h in json.loads((OUT/'preservation.json').read_text()).items():assert base.sha(LIVE/p)==h
   for row in v['unsent']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dest=OUT/'epoch'/f.relative_to(LIVE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dest))
   holds=json.loads((LIVE/'isolated_path_holds.json').read_text())
   for name,(month,key)in TARGETS.items():
    holds.setdefault(name,dict(month=month,error_type='HELD_LENGTH_RESPONSE_EXPLICIT_RETRY_APPROVAL_PENDING',automatic_retry=False,reason='Preserve original provider record and reservation; no retransmission without explicit approval'))
   launch.run.atomic(LIVE/'isolated_path_holds.json',holds)
   launch.run.atomic(OUT/'applied.json',dict(user_approval='진행 재개',unsent_archived=len(v['unsent']),existing_holds_preserved=True,held_requests=list(TARGETS),approved_retries=0))
 return launch.execute(24)
if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
