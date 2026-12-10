"""Continue unaffected paths without inventing a missing alternative action."""
import json,hashlib,shutil,tempfile,inspect,argparse
from pathlib import Path
import phase2_main50_recovery2_20261201 as prior
base=prior.base;launch=prior.launch;recovery=prior.recovery;LIVE=prior.LIVE;OUT=LIVE/'recovery3_20261201'

def pending():
 b=json.loads((LIVE/'budget_cny.json').read_text());a=json.loads((launch.PREP/'authorization.json').read_text());rows=[]
 for d in (LIVE/'records_prompt_v53_full_memory').iterdir():
  ns=json.loads((d/'config/run.json').read_text())['namespace']
  for q in (d/'request').glob('m004*.json'):
   if (d/'response'/q.name).exists():continue
   j=json.loads(q.read_text());k=recovery.digest(dict(namespace=ns,request=j['data'],authorization=recovery.digest(a)))
   assert k not in b['requests'] and not list((LIVE/'provider_journal').glob('*/request/'+k+'.json'))
   rows.append(dict(request=str(q.relative_to(LIVE)),sha256=hashlib.sha256(q.read_bytes()).hexdigest(),provider_key=k))
 return sorted(rows,key=lambda x:x['request'])

def install_hold():
 source=inspect.getsource(launch.run.run_parallel)
 old='     if control.stop.is_set():return';assert source.count(old)==1
 source=source.replace(old,"     if (name=='main004_C' and month>=2) or (name=='main002_B' and month>=4):continue\n"+old)
 source=source.replace('blocked=dict(errors)',"blocked=dict(errors, **({'main004_C':dict(month=2,error_type='HELD_UNKNOWN_PROVIDER_OUTCOME',message='Explicit retry approval pending')} if months>=2 else {}), **({'main002_B':dict(month=4,error_type='HELD_MISSING_ALTERNATIVE_ACTION',message='Two saved plan responses omit required alternative; no value inferred')} if months>=4 else {}))")
 source=source.replace("status='STOPPED' if errors or control.stop.is_set() else 'FINISHED';publish(status)","status='STOPPED' if errors or control.stop.is_set() else ('PARTIAL_FINISHED_HELD' if months>=2 else 'FINISHED');publish(status)")
 source=source.replace("paths=progress['paths'],blocked=errors","paths=progress['paths'],blocked=progress['blocked']")
 exec(compile(source,str(Path(__file__))+':held_scheduler','exec'),launch.run.__dict__)

def verify():
 launch.verify_preparation();base.install();proof=pending();assert len(proof)==2
 original={str(p.relative_to(LIVE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in (LIVE/'records_prompt_v53_full_memory').glob('*/execution/*.json')}
 preserved={str(p.relative_to(LIVE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in (LIVE/'records_prompt_v53_full_memory').glob('*/response/*.json')}
 with tempfile.TemporaryDirectory()as td:
  root=Path(td);shutil.copytree(LIVE/'records_prompt_v53_full_memory',root/'records_prompt_v53_full_memory');ids={}
  for d in (root/'records_prompt_v53_full_memory').iterdir():
   j=json.loads((d/'config/run.json').read_text());ids[recovery.digest(j['namespace'])]=j['data']['model']
  paths=launch.run.build_paths(root,lambda ns:base.NoCall(ids[recovery.digest(ns)]));count=0
  for name,en,env in paths:
   for rec in en.store.list('execution'):
    m=rec['month'];state=env.initial_state()if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m);ex=rec['data'];z=env.preview(env.open_month(state,m,obs),obs,ex['requested_action']);assert z['action']==ex['action']and z['closing_state']==ex['closing_state']and z['calculation']['liquid_asset_identity_residual_krw']==0
    assert en.step(obs)['status']=='COMPLETE';count+=1
  cp=launch.run.checkpoint(paths);assert cp['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
  for p,h in original.items():assert hashlib.sha256((root/p).read_bytes()).hexdigest()==h
 from types import SimpleNamespace
 class S:
  def __init__(self,h):self.namespace={'household':h};self.months=[]
  def list(self,k):return [{'id':f'm{m:03d}_complete'}for m in self.months]if k=='event'else list(self.months)
  def get(self,*args):return {'data':{}}
 class E:
  def __init__(self,h):self.store=S(h)
  def step(self,o):self.store.months.append(o);return {'status':'COMPLETE'}
 env=SimpleNamespace(initial_state=lambda:{},observe=lambda state,m:m)
 saved=launch.run.run_parallel;install_hold()
 with tempfile.TemporaryDirectory()as td:
  ps=[(n,E(n.split('_')[0]),env)for n in ['main004_C','main002_B','main001_B']]
  assert launch.run.run_parallel(Path(td),ps,launch.run.DispatchControl(),months=4,workers=3)=='PARTIAL_FINISHED_HELD'
  assert [x[1].store.months for x in ps]==[[1],[1,2,3],[1,2,3,4]]
 launch.run.run_parallel=saved
 launch.run.atomic(OUT/'preservation.json',preserved)
 launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles_replayed=count,executions_identical=len(original),pending=proof,held_scheduler_mock_pass=True,paid_calls=0,runtime_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
 print('PASS',count,'cycles; 2 proven unsent; held scheduler pass')

def execute():
 report=json.loads((OUT/'validation.json').read_text());assert report['status']=='PASS_OFFLINE'and report['runtime_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest();launch.verify_preparation();base.install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert pending()==report['pending']
   for row in report['pending']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dst=OUT/'epoch'/f.relative_to(LIVE);dst.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dst))
   for n in ['progress.json','summary.json','stopped.json']:shutil.copy2(LIVE/n,OUT/('before_'+n))
   launch.run.atomic(OUT/'applied.json',dict(unsent_archived=2,held=['main004_C:month2','main002_B:month4']))
 install_hold();return launch.execute(4)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');p.add_argument('--execute',action='store_true');a=p.parse_args()
 if a.verify:verify()
 elif a.execute:print(execute(),flush=True)
