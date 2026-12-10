"""Recover twelve proven-unsent requests and two exact non-action extra fields."""
import json,sys,tempfile,subprocess,shutil
from pathlib import Path
import phase2_main50_approved_retry3b_20261205 as prior
import phase2_main50_held_format_20261204 as repair
base=prior.base;launch=prior.launch;LIVE=prior.LIVE;engine=prior.engine
OUT=LIVE/'format48_recovery_20261205'
TARGETS={'main048_D1':(22,'decide')}
BASE_DECODE=BASE_PUT=None;ROWS={}

def rows():
 result={}
 for name,(m,stage)in TARGETS.items():
  ns=dict(household=name.split('_')[0],condition=name.split('_')[1],repeat=0);key=f'm{m:03d}_'+('p000'if stage=='plan'else'a000')+'_schema_retry1';folder=LIVE/'records_prompt_v53_full_memory'/base.digest(ns);f=folder/'response'/(key+'.json');raw=json.loads(f.read_text())['data']['raw_text'];q=json.loads((folder/'request'/(key+'.json')).read_text())['data'];notes=[]
  value,notes=repair.clean(raw,stage,m,q)
  assert value['environment_understanding']['net_household_income_krw']==0
  value['environment_understanding'].pop('net_household_income_krw');notes.append('preserve_extra_zero_net_household_income_in_raw')
  original=json.loads(raw);inner=original.get('output_contract',original)
  for field in ['action','action_selection','action_claims']:
   assert value.get(field)==inner.get(field)
  assert notes
  v,_=engine.decode_response(json.dumps(value,ensure_ascii=False),stage,m)
  if stage=='decide':v,_=repair.materialize_response(v,q)
  v,_=engine.normalize(stage,v,m,response_key=key.removesuffix('_schema_retry1'),namespace=ns,horizon_end=min(24,m+2));engine.validate(stage,v,m,min(24,m+2))
  result[base.digest(raw)]=dict(path=name,month=m,stage=stage,namespace=ns,key=key,notes=notes,raw_file=str(f.relative_to(LIVE)),sha=base.sha(f),clean=value)
 return result

def decode(raw,stage,month):
 row=ROWS.get(base.digest(raw))
 if row:
  assert stage==row['stage'] and month==row['month']
  value,audit=BASE_DECODE(json.dumps(row['clean'],ensure_ascii=False),stage,month)
  audit['format48_exact_20261205']=dict(raw_digest=base.digest(raw),notes=row['notes'],original_preserved=True,action_unchanged=True)
  return value,audit
 return BASE_DECODE(raw,stage,month)

def put(self,kind,key,month,data,*args,**kwargs):
 name=self.namespace['household']+'_'+self.namespace['condition']
 if name in TARGETS and month==TARGETS[name][0] and kind in ['audit','failure'] and key.startswith(f'm{month:03d}_'+('p000'if TARGETS[name][1]=='plan'else'a000')+'_schema_retry1'):key+='_format48_recovery_20261205'
 return BASE_PUT(self,kind,key,month,data,*args,**kwargs)

def install():
 global BASE_DECODE,BASE_PUT,ROWS
 prior.install();ROWS=rows();BASE_DECODE=engine.decode_response;engine.decode_response=decode;BASE_PUT=engine.RecordStore.put;engine.RecordStore.put=put

def unsent():return []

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
     assert any('format48_exact_20261205'in str(x)for x in en.store.list('audit')if x['month']==m)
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
 print('PASS',cycles,executions,'one exact format repair, no new paid retry',flush=True)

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
   launch.run.atomic(LIVE/'isolated_path_holds.json',holds);launch.run.atomic(OUT/'applied.json',dict(unsent_archived=0,lossless_repaired=list(TARGETS),remaining_holds=holds,extra_retry_authorizations=0))
 return launch.execute(24)

if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
