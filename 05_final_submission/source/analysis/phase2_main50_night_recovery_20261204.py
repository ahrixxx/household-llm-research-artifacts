"""Recover twelve proven-unsent requests and two exact non-action extra fields."""
import json,sys,tempfile,subprocess,shutil
from pathlib import Path
import phase2_main50_evening_resume_20261204 as prior
base=prior.base;launch=prior.launch;LIVE=prior.LIVE;engine=prior.engine
OUT=LIVE/'night_recovery_20261204'
TARGETS={'main016_D1':(20,'plan'),'main018_D0':(22,'decide'),'main032_B':(19,'plan')}
BASE_DECODE=BASE_PUT=None;ROWS={}

def rows():
 result={}
 for name,(m,stage)in TARGETS.items():
  ns=dict(household=name.split('_')[0],condition=name.split('_')[1],repeat=0);key=f'm{m:03d}_'+('p000'if stage=='plan'else'a000')+'_schema_retry1';folder=LIVE/'records_prompt_v53_full_memory'/base.digest(ns);f=folder/'response'/(key+'.json');raw=json.loads(f.read_text())['data']['raw_text'];q=json.loads((folder/'request'/(key+'.json')).read_text())['data'];notes=[]
  text=raw
  if name=='main032_B':
   quoted=escaped=False;chars=[]
   for c in raw:
    if quoted:
     chars.append(c)
     if escaped:escaped=False
     elif c==chr(92):escaped=True
     elif c=='"':quoted=False
    else:
     if c=='"':quoted=True
     chars.append(',' if c=='，'else c)
   assert not quoted;text=''.join(chars);assert text!=raw;notes.append('fullwidth_comma_outside_strings_only')
  value,extra=prior.prior.repair.clean(text,stage,m,q);notes+=extra
  assert notes
  v,_=engine.decode_response(json.dumps(value,ensure_ascii=False),stage,m)
  if stage=='decide':v,_=prior.prior.repair.materialize_response(v,q)
  v,_=engine.normalize(stage,v,m,response_key=key.removesuffix('_schema_retry1'),namespace=ns,horizon_end=min(24,m+2));engine.validate(stage,v,m,min(24,m+2))
  result[base.digest(raw)]=dict(path=name,month=m,stage=stage,namespace=ns,key=key,notes=notes,raw_file=str(f.relative_to(LIVE)),sha=base.sha(f),clean=value)
 return result

def decode(raw,stage,month):
 row=ROWS.get(base.digest(raw))
 if row:
  assert stage==row['stage'] and month==row['month']
  value,audit=BASE_DECODE(json.dumps(row['clean'],ensure_ascii=False),stage,month)
  audit['night_exact_format_20261204']=dict(raw_digest=base.digest(raw),notes=row['notes'],original_preserved=True,action_unchanged=True)
  return value,audit
 return BASE_DECODE(raw,stage,month)

def put(self,kind,key,month,data,*args,**kwargs):
 name=self.namespace['household']+'_'+self.namespace['condition']
 if name in TARGETS and month==TARGETS[name][0] and kind in ['audit','failure'] and key.startswith(f'm{month:03d}_'+('p000'if TARGETS[name][1]=='plan'else'a000')+'_schema_retry1'):key+='_night_recovery_20261204'
 return BASE_PUT(self,kind,key,month,data,*args,**kwargs)

def install():
 global BASE_DECODE,BASE_PUT,ROWS
 prior.install();ROWS=rows();BASE_DECODE=engine.decode_response;engine.decode_response=decode;BASE_PUT=engine.RecordStore.put;engine.RecordStore.put=put

def unsent():
 all_rows=json.loads((LIVE/'held_audit_20261204/stopped_2138.json').read_text());proof=[x for x in all_rows if not x['provider_present'] and not x['budget_present']];auth=json.loads((launch.PREP/'authorization.json').read_text());budget=json.loads((LIVE/'budget_cny.json').read_text())
 assert len(proof)==4
 for row in proof:
  f=LIVE/row['request'];q=json.loads(f.read_text());ns=q['namespace'] if 'namespace'in q else dict(household=row['path'].split('_')[0],condition=row['path'].split('_')[1],repeat=0)
  key=base.digest(dict(namespace=ns,request=q['data'],authorization=base.digest(auth)));assert key==row['provider_key'] and key not in budget['requests'] and not list((LIVE/'provider_journal').glob('*/request/'+key+'.json'))
  assert not (f.parent.parent/'response'/f.name).exists()
 for row in all_rows:
  if row['provider_present']:
   assert row['budget_present'] and row['provider_key']in budget['requests'] and list((LIVE/'provider_journal').glob('*/request/'+row['provider_key']+'.json')) and not list((LIVE/'provider_journal').glob('*/response/'+row['provider_key']+'.json'))
 return proof

def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  proof=unsent();original={str(p.relative_to(LIVE)):base.sha(p)for p in (LIVE/'records_prompt_v53_full_memory').rglob('*.json')};holds=json.loads((LIVE/'isolated_path_holds.json').read_text());tested=[]
  with tempfile.TemporaryDirectory()as td:
   root=Path(td);subprocess.run(['/bin/cp','-cR',str(LIVE/'records_prompt_v53_full_memory'),str(root/'records_prompt_v53_full_memory')],check=True,capture_output=True);ids={}
   for d in (root/'records_prompt_v53_full_memory').iterdir():
    j=json.loads((d/'config/run.json').read_text());ids[base.digest(j['namespace'])]=j['data']['model']
   paths=launch.run.build_paths(root,lambda ns:base.prior.base.NoCall(ids[base.digest(ns)]));cycles=executions=0
   for name,en,env in paths:
    for rec in en.store.list('execution'):
     m=rec['month'];state=env.initial_state()if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m);ex=rec['data'];v=env.preview(env.open_month(state,m,obs),obs,ex['requested_action']);assert v['action']==ex['action'] and v['closing_state']==ex['closing_state'] and v['calculation']['liquid_asset_identity_residual_krw']==0;executions+=1
     if en.store.get('event',f'm{m:03d}_complete'):assert en.step(obs)['status']=='COMPLETE';cycles+=1
    if name in TARGETS:
     m=TARGETS[name][0];state=en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m)
     try:en.step(obs)
     except engine.UnknownCallOutcome:pass
     assert any('night_exact_format_20261204'in str(x)for x in en.store.list('audit')if x['month']==m)
     rec=en.store.get('execution',f'm{m:03d}')
     if rec:
      ex=rec['data'];v=env.preview(env.open_month(state,m,obs),obs,ex['requested_action']);assert v['action']==ex['action'] and v['closing_state']==ex['closing_state'] and v['calculation']['liquid_asset_identity_residual_krw']==0
     tested.append(name)
   p=json.loads((LIVE/'progress.json').read_text());assert cycles==sum(x['completed_cycles']for x in p['paths']) and executions==sum(x['completed_months']for x in p['paths'])
   assert launch.run.checkpoint(paths)['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
   for p,h in original.items():assert base.sha(root/p)==h
  for p,h in original.items():assert base.sha(LIVE/p)==h
  assert set(tested)==set(TARGETS)
  launch.run.atomic(OUT/'preservation.json',original);launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,unsent=proof,holds=holds,repairs=list(ROWS.values()),runtime_sha=base.sha(__file__),prior_sha=base.sha(prior.__file__),paid_calls=0))
 print('PASS',cycles,executions,'4 unsent, 3 format repairs, 2 unknown held',flush=True)

def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE' and v['runtime_sha']==base.sha(__file__) and v['prior_sha']==base.sha(prior.__file__);install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert unsent()==v['unsent']
   for p,h in json.loads((OUT/'preservation.json').read_text()).items():assert base.sha(LIVE/p)==h
   for row in v['unsent']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dest=OUT/'epoch'/f.relative_to(LIVE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dest))
   holds=json.loads((LIVE/'isolated_path_holds.json').read_text());assert holds==v['holds'];launch.run.atomic(OUT/'holds_original.json',holds)
   for name in TARGETS:del holds[name]
   for row in json.loads((LIVE/'held_audit_20261204/stopped_2138.json').read_text()):
    if row['provider_present']:holds[row['path']]=dict(month=row['month'],error_type='HELD_CONNECTION_RESET_EXPLICIT_RETRY_PENDING',automatic_retry=False,original_request=row['key'],original_reservation_preserved=True)
   launch.run.atomic(LIVE/'isolated_path_holds.json',holds);launch.run.atomic(OUT/'applied.json',dict(unsent_archived=4,lossless_repaired=list(TARGETS),remaining_holds=holds,extra_retry_authorizations=0))
 return launch.execute(24)

if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
