"""Replay verified exact-response format repairs; no additional retry permission."""
import json,sys,tempfile,subprocess
from pathlib import Path
import phase2_main50_held_format_20261204 as repair
base=repair.base;launch=repair.launch;LIVE=repair.LIVE
OUT=LIVE/'held_recovery_20261204'

def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();repair.install()
 with launch.run.run_lock(LIVE):
  original={str(p.relative_to(LIVE)):base.sha(p) for p in (LIVE/'records_prompt_v53_full_memory').rglob('*.json')}
  holds=json.loads((LIVE/'isolated_path_holds.json').read_text());rows=json.loads((repair.OUT/'repairs.json').read_text())['repairs'];targets={r['path']:r for r in rows};tested=[]
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);subprocess.run(['/bin/cp','-cR',str(LIVE/'records_prompt_v53_full_memory'),str(root/'records_prompt_v53_full_memory')],check=True,capture_output=True)
   ids={}
   for d in (root/'records_prompt_v53_full_memory').iterdir():
    j=json.loads((d/'config/run.json').read_text());ids[base.digest(j['namespace'])]=j['data']['model']
   paths=launch.run.build_paths(root,lambda ns:base.prior.base.NoCall(ids[base.digest(ns)]));cycles=executions=0
   for name,en,env in paths:
    for rec in en.store.list('execution'):
     m=rec['month'];state=env.initial_state() if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m);ex=rec['data'];v=env.preview(env.open_month(state,m,obs),obs,ex['requested_action']);assert v['action']==ex['action'] and v['closing_state']==ex['closing_state'] and v['calculation']['liquid_asset_identity_residual_krw']==0;executions+=1
     if en.store.get('event',f'm{m:03d}_complete'):assert en.step(obs)['status']=='COMPLETE';cycles+=1
    if name in targets:
     row=targets[name];m=row['month'];state=env.initial_state() if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m)
     try:result=en.step(obs)
     except repair.engine.UnknownCallOutcome:result={'status':'NEXT_UNSENT_CALL_OFFLINE'}
     audits=[x for x in en.store.list('audit') if x['month']==m and 'held_format_recovery_20261204' in str(x)]
     assert audits,(name,'repair not exercised')
     ex=en.store.get('execution',f'm{m:03d}')
     if ex:
      v=env.preview(env.open_month(state,m,obs),obs,ex['data']['requested_action']);assert v['action']==ex['data']['action'] and v['closing_state']==ex['data']['closing_state'] and v['calculation']['liquid_asset_identity_residual_krw']==0
     tested.append(dict(path=name,month=m,result=result['status']))
   p=json.loads((LIVE/'progress.json').read_text());assert cycles==sum(x['completed_cycles'] for x in p['paths']) and executions==sum(x['completed_months'] for x in p['paths'])
   assert launch.run.checkpoint(paths)['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
   for p,h in original.items():assert base.sha(root/p)==h
  for p,h in original.items():assert base.sha(LIVE/p)==h
  assert len(tested)==len(targets)
  launch.run.atomic(OUT/'preservation.json',original)
  launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,tested=tested,holds=holds,repair_sha=base.sha(repair.__file__),repairs_sha=base.sha(repair.OUT/'repairs.json'),runtime_sha=base.sha(__file__),paid_calls=0))
 print('PASS',cycles,executions,len(tested),flush=True)

def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE' and v['runtime_sha']==base.sha(__file__) and v['repair_sha']==base.sha(repair.__file__) and v['repairs_sha']==base.sha(repair.OUT/'repairs.json')
 repair.install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   holds=json.loads((LIVE/'isolated_path_holds.json').read_text());assert holds==v['holds']
   for p,h in json.loads((OUT/'preservation.json').read_text()).items():assert base.sha(LIVE/p)==h
   launch.run.atomic(OUT/'holds_original.json',holds)
   for row in v['tested']:del holds[row['path']]
   launch.run.atomic(LIVE/'isolated_path_holds.json',holds)
   launch.run.atomic(OUT/'applied.json',dict(released=v['tested'],remaining=len(holds),raw_choices_preserved=True,extra_paid_retries=0))
 return launch.execute(24)

if __name__=='__main__':
 if '--verify' in sys.argv:verify()
 elif '--execute' in sys.argv:print(execute(),flush=True)
