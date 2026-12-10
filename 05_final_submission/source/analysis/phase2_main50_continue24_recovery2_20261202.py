"""Hold two exhausted schema requests; recover four proven-unsent requests only."""
import json,inspect,hashlib,shutil,tempfile,sys
from pathlib import Path
import phase2_main50_continue24_20261202 as base
launch=base.launch;LIVE=base.LIVE;OUT=LIVE/'continue24_recovery2_20261202'
def install():
 base.prior.install();launch.gate.continuation_approved=base.accepted
 source=inspect.getsource(launch.run.run_parallel)
 source=source.replace('     if control.stop.is_set():return',"     if name in {'main006_B','main004_D0'} and month>=6:continue\n     if control.stop.is_set():return")
 source=source.replace('blocked=dict(errors)',"blocked=dict(errors, **({n:dict(month=6,error_type='HELD_SCHEMA_EXTRA_APPROVAL_PENDING') for n in ['main006_B','main004_D0']} if months>=6 else {}))")
 source=source.replace("status='STOPPED' if errors or control.stop.is_set() else 'FINISHED';publish(status)","status='STOPPED' if errors or control.stop.is_set() else ('PARTIAL_FINISHED_SCHEMA_HELD' if months>=6 else 'FINISHED');publish(status)")
 source=source.replace("paths=progress['paths'],blocked=errors","paths=progress['paths'],blocked=progress['blocked']")
 assert "if name in {'main006_B','main004_D0'} and month>=6:continue" in source
 exec(compile(source,__file__+':held', 'exec'),launch.run.__dict__)
def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();install();proof=base.prior.prior.pending();assert len(proof)==4 and all(not x['provider_present']and not x['budget_present']for x in proof)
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
  assert cycles==850 and executions==852
  assert launch.run.checkpoint(paths)['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
  for p,h in original.items():assert base.sha(root/p)==h
 # Exercise actual modified scheduler with tiny non-provider mocks.
 from types import SimpleNamespace
 class S:
  def __init__(self,h):self.namespace={'household':h};self.months=[]
  def list(self,k):return [{'id':f'm{m:03d}_complete'}for m in self.months]if k=='event'else self.months
  def get(self,*args):return {'data':{}}
 class E:
  def __init__(self,h):self.store=S(h)
  def step(self,m):self.store.months.append(m);return {'status':'COMPLETE'}
 env=SimpleNamespace(initial_state=lambda:{},observe=lambda s,m:m)
 with tempfile.TemporaryDirectory()as td:
  ps=[('main006_B',E('main006'),env),('main006_C',E('main006'),env),('main007_B',E('main007'),env),('main004_D0',E('main004'),env)]
  assert launch.run.run_parallel(Path(td),ps,launch.run.DispatchControl(),months=24,workers=2)=='PARTIAL_FINISHED_SCHEMA_HELD'
  assert ps[0][1].store.months==list(range(1,6))and ps[1][1].store.months==list(range(1,25))and ps[2][1].store.months==list(range(1,25))and ps[3][1].store.months==list(range(1,6))
 for p,h in original.items():assert base.sha(LIVE/p)==h
 launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,unsent=proof,scheduler_mock=True,source_hashes=original,runtime_sha256=base.sha(__file__)));print('PASS 850 cycles,852 ledgers,four unsent,two held scheduler',flush=True)
def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['runtime_sha256']==base.sha(__file__);install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert base.prior.prior.pending()==v['unsent']
   for row in v['unsent']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dest=OUT/'epoch'/f.relative_to(LIVE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dest))
   launch.run.atomic(OUT/'applied.json',dict(unsent_archived=4,held=['main006_B from month6','main004_D0 from month6'],new_paid_retries=0))
 return launch.execute(24)
if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
