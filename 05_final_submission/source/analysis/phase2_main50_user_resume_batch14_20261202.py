import json,shutil,tempfile,sys
from pathlib import Path
import phase2_main50_batch14_retry_20261202 as prior
base=prior.base;launch=prior.launch;LIVE=prior.LIVE
OUT=LIVE/'user_resume_batch14_20261202'
def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();prior.install()
 with launch.run.run_lock(LIVE):
  proof=prior.unsent()
  original={str(p.relative_to(LIVE)):base.sha(p)for p in (LIVE/'records_prompt_v53_full_memory').rglob('*.json')}
  with tempfile.TemporaryDirectory()as td:
   root=Path(td);shutil.copytree(LIVE/'records_prompt_v53_full_memory',root/'records_prompt_v53_full_memory');ids={}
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
  launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,unsent=proof,runtime_sha256=base.sha(__file__),paid_calls=0))
 print('PASS',cycles,executions, 'unsent',len(proof),flush=True)
def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE'and v['runtime_sha256']==base.sha(__file__)
 prior.install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert prior.unsent()==v['unsent']
   for p,h in json.loads((OUT/'preservation.json').read_text()).items():assert base.sha(LIVE/p)==h
   for row in v['unsent']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dest=OUT/'epoch'/f.relative_to(LIVE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dest))
   launch.run.atomic(OUT/'applied.json',dict(user_approval='다시 진행해',unsent_archived=len(v['unsent']),holds_unchanged=True))
 return launch.execute(24)
if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
