"""Recover unsent requests; hold new unknown outcome unless explicitly authorized."""
import json,hashlib,shutil,tempfile,inspect,argparse
from pathlib import Path
import phase2_main50_recovery7_20261201 as prior
base=prior.base
recovery=base.recovery;launch=base.launch;LIVE=base.LIVE;OUT=LIVE/'recovery8_20261201'


import phase2_integrated_v53.engine as engine
from phase2_integrated_v53.store import digest,clone,RecordStore
from phase2_integrated_v53.response_format import decode_response
NS=dict(household='main022',condition='D1',repeat=0);KEY='m002_p000_schema_retry1'
REC=LIVE/'records_prompt_v53_full_memory'/digest(NS)
RAW=json.loads((REC/'response'/f'{KEY}.json').read_text())['data']['raw_text']
PARSED,_=decode_response(RAW,'plan',2);EXPECTED=digest(PARSED)
ORIGINAL_NORMALIZE=None
ORIGINAL_PUT=RecordStore.put

def audit_put(self,kind,key,month,data):
 if self.namespace==NS and kind=='audit' and key==KEY+'_format_adapter_v37' and 'exact_duplicate_housing_separated' in data:
  key=key+'_recovery8'
 return ORIGINAL_PUT(self,kind,key,month,data)

def normalize(stage,value,month,**kw):
 if stage=='plan' and month==2 and kw.get('namespace')==NS and digest(value)==EXPECTED:
  clean=clone(value);removed=[]
  for label,action in list(clean['schedule'].items())+[('alternative',clean['alternative_action'])]:
   assert action['consumption_krw']['other_housing']==action['consumption_krw']['housing']==action['housing_payment_krw']['other_housing']==60000
   assert action['housing_payment_krw']['current_rent']==action['housing_payment_krw']['old_rent_arrears']==0
   assert action['cbdc_use_krw']['other_housing']==action['cbdc_use_krw']['housing']==0
   removed.append(dict(entry=label,consumption_other_housing=action['consumption_krw'].pop('other_housing'),cbdc_other_housing=action['cbdc_use_krw'].pop('other_housing')))
  result,audit=ORIGINAL_NORMALIZE(stage,clean,month,**kw)
  assert result['schedule']==clean['schedule'] and result['alternative_action']==clean['alternative_action'] and result['reason']==value['reason']
  audit['exact_duplicate_housing_separated']=dict(original_sha256=EXPECTED,removed=removed)
  return result,audit
 return ORIGINAL_NORMALIZE(stage,value,month,**kw)

def install():
 global ORIGINAL_NORMALIZE
 prior.install();ORIGINAL_NORMALIZE=engine.normalize;engine.normalize=normalize;RecordStore.put=audit_put

def pending():
 b=json.loads((LIVE/'budget_cny.json').read_text());a=json.loads((launch.PREP/'authorization.json').read_text());rows=[]
 for d in (LIVE/'records_prompt_v53_full_memory').iterdir():
  ns=json.loads((d/'config/run.json').read_text())['namespace']
  for q in (d/'request').glob('*.json'):
   if (d/'response'/q.name).exists() or str(q.relative_to(LIVE)) in {r['request'] for r in recovery.UNKNOWN}:continue
   j=json.loads(q.read_text());key=recovery.digest(dict(namespace=ns,request=j['data'],authorization=recovery.digest(a)))
   sent=bool(list((LIVE/'provider_journal').glob('*/request/'+key+'.json')));assert sent==(key in b['requests'])
   rows.append(dict(namespace=ns,request=str(q.relative_to(LIVE)),sha256=hashlib.sha256(q.read_bytes()).hexdigest(),provider_key=key,provider_present=sent,budget_present=key in b['requests']))
 return sorted(rows,key=lambda x:x['request'])

def install_hold():
 source=inspect.getsource(launch.run.run_parallel)
 old='     if control.stop.is_set():return'
 assert source.count(old)==1
 source=source.replace(old,"     if name=='main015_D1' and month>=2:continue\n"+old)
 source=source.replace('blocked=dict(errors)',"blocked=dict(errors, **({'main015_D1':dict(month=2,error_type='HELD_UNKNOWN_PROVIDER_OUTCOME',message='Original request and reservation preserved; explicit retry approval pending')} if months>=2 else {}))")
 source=source.replace("status='STOPPED' if errors or control.stop.is_set() else 'FINISHED';publish(status)","status='STOPPED' if errors or control.stop.is_set() else ('PARTIAL_FINISHED_UNKNOWN_HELD' if months>=2 else 'FINISHED');publish(status)")
 source=source.replace('paths=progress[\'paths\'],blocked=errors',"paths=progress['paths'],blocked=progress['blocked']")
 exec(compile(source,str(Path(__file__))+':held_scheduler','exec'),launch.run.__dict__)
 return source

def verify():
 launch.verify_preparation();install();proof=pending();assert len(proof)==6 and sum(x['provider_present']for x in proof)==1
 unknown=[x for x in proof if x['provider_present']][0];assert unknown['namespace']==dict(household='main015',condition='D1',repeat=0)
 original={str(p.relative_to(LIVE)):hashlib.sha256(p.read_bytes()).hexdigest() for kind in ['execution','response'] for p in (LIVE/'records_prompt_v53_full_memory').glob('*/'+kind+'/*.json')}
 with tempfile.TemporaryDirectory()as td:
  root=Path(td);shutil.copytree(LIVE/'records_prompt_v53_full_memory',root/'records_prompt_v53_full_memory');ids={}
  for d in (root/'records_prompt_v53_full_memory').iterdir():
   j=json.loads((d/'config/run.json').read_text());ids[recovery.digest(j['namespace'])]=j['data']['model']
  paths=launch.run.build_paths(root,lambda ns:base.NoCall(ids[recovery.digest(ns)]));count=0
  for name,en,env in paths:
   for rec in en.store.list('execution'):
    m=rec['month'];state=env.initial_state()if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m);ex=rec['data'];z=env.preview(env.open_month(state,m,obs),obs,ex['requested_action'])
    assert z['action']==ex['action']and z['closing_state']==ex['closing_state']and z['calculation']['liquid_asset_identity_residual_krw']==0
    if en.store.get('event',f'm{m:03d}_complete') is not None:
     assert en.step(obs)['status']=='COMPLETE';count+=1
  for name,en,env in paths:
   if name=='main022_D1':
    try:en.step(env.observe(en.store.get('state','m001_close')['data'],2))
    except Exception as exc:assert type(exc).__name__=='UnknownCallOutcome' and 'm002_a000' in str(exc)
    assert en.store.get('plan','m002_p000') is not None
  cp=launch.run.checkpoint(paths);assert cp['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
  for p,h in original.items():assert hashlib.sha256((root/p).read_bytes()).hexdigest()==h
 # Scheduler test uses mock paths, never a provider.
 from types import SimpleNamespace
 class S:
  def __init__(self,h):self.namespace={'household':h};self.months=[]
  def list(self,k):return [{'id':f'm{m:03d}_complete'}for m in self.months]if k=='event'else list(self.months)
  def get(self,*args):return {'data':{}}
 class E:
  def __init__(self,h):self.store=S(h)
  def step(self,o):self.store.months.append(o);return {'status':'COMPLETE'}
 env=SimpleNamespace(initial_state=lambda:{},observe=lambda state,m:m)
 original_scheduler=launch.run.run_parallel;install_hold()
 with tempfile.TemporaryDirectory()as td:
  paths=[('main015_D1',E('main015'),env),('main001_B',E('main001'),env)]
  assert launch.run.run_parallel(Path(td),paths,launch.run.DispatchControl(),months=4,workers=2)=='PARTIAL_FINISHED_UNKNOWN_HELD'
  assert paths[0][1].store.months==[1]and paths[1][1].store.months==[1,2,3,4]
 launch.run.run_parallel=original_scheduler
 launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles_replayed=count,preserved_execution_and_response_files=len(original),pending=proof,held_scheduler_mock_pass=True,first_month_hash_unchanged=True,paid_calls=0,runtime_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
 print('PASS',count,'replayed, 5 unsent, 1 held unknown; mock hold scheduler PASS')

def execute():
 report=json.loads((OUT/'validation.json').read_text());assert report['status']=='PASS_OFFLINE';assert report['runtime_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
 launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert pending()==report['pending']
   for row in report['pending']:
    if row['provider_present']:continue
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dst=OUT/'epoch'/f.relative_to(LIVE);dst.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dst))
   for n in ['progress.json','summary.json','stopped.json']:shutil.copy2(LIVE/n,OUT/('before_'+n))
   launch.run.atomic(OUT/'applied.json',dict(unsent_archived=5,unknown_preserved=1))
 ap=OUT/'retry_authorization.json'
 if ap.exists():
  auth=json.loads(ap.read_text());row=[x for x in report['pending']if x['provider_present']][0]
  assert auth['provider_key']==row['provider_key']and auth['attempts']==1 and auth['approval_reference']
  recovery.UNKNOWN.append(row)
 else:install_hold()
 return launch.execute(4)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');p.add_argument('--execute',action='store_true');a=p.parse_args()
 if a.verify:verify()
 elif a.execute:print(execute(),flush=True)
