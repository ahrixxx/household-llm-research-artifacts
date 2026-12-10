"""Hold two exhausted schema requests; recover four proven-unsent requests only."""
import json,inspect,hashlib,shutil,tempfile,sys
from pathlib import Path
import phase2_main50_continue24_20261202 as base
launch=base.launch;LIVE=base.LIVE;OUT=LIVE/'continue24_recovery18_20261202'

import phase2_integrated_v53.engine as engine
TARGET_NS=dict(household='main006',condition='D1',repeat=0)
TARGET_KEY='m006_a000_schema_retry1'
RAW=json.loads((LIVE/'records_prompt_v53_full_memory'/base.digest(TARGET_NS)/'response'/(TARGET_KEY+'.json')).read_text())['data']['raw_text']
TARGET2_NS=dict(household='main005',condition='B',repeat=0)
TARGET2_KEY='m009_a000_schema_retry1'
RAW2=json.loads((LIVE/'records_prompt_v53_full_memory'/base.digest(TARGET2_NS)/'response'/(TARGET2_KEY+'.json')).read_text())['data']['raw_text']
TARGET3_NS=dict(household='main004',condition='D1',repeat=0)
TARGET3_KEY='m013_a000_schema_retry1'
RAW3=json.loads((LIVE/'records_prompt_v53_full_memory'/base.digest(TARGET3_NS)/'response'/(TARGET3_KEY+'.json')).read_text())['data']['raw_text']
TARGET4_NS=dict(household='main008',condition='D0',repeat=0)
TARGET4_KEY='m012_a000_schema_retry1'
RAW4=json.loads((LIVE/'records_prompt_v53_full_memory'/base.digest(TARGET4_NS)/'response'/(TARGET4_KEY+'.json')).read_text())['data']['raw_text']
TARGET5_NS=dict(household='main003',condition='D0',repeat=0)
TARGET5_KEY='m017_a000_schema_retry1'
RAW5=json.loads((LIVE/'records_prompt_v53_full_memory'/base.digest(TARGET5_NS)/'response'/(TARGET5_KEY+'.json')).read_text())['data']['raw_text']
TARGET6_NS=dict(household='main010',condition='B',repeat=0)
TARGET6_KEY='m011_a000_schema_retry1'
RAW6=json.loads((LIVE/'records_prompt_v53_full_memory'/base.digest(TARGET6_NS)/'response'/(TARGET6_KEY+'.json')).read_text())['data']['raw_text']
TARGET7_NS=dict(household='main013',condition='D0',repeat=0)
TARGET7_KEY='m006_a000_schema_retry1'
RAW7=json.loads((LIVE/'records_prompt_v53_full_memory'/base.digest(TARGET7_NS)/'response'/(TARGET7_KEY+'.json')).read_text())['data']['raw_text']
TARGET8_NS=dict(household='main012',condition='C',repeat=0)
TARGET8_KEY='m009_p000'
RAW8=json.loads((LIVE/'records_prompt_v53_full_memory'/base.digest(TARGET8_NS)/'response'/(TARGET8_KEY+'.json')).read_text())['data']['raw_text']
BASE_DECODE=None;BASE_PUT=None;BASE_CALL=None
def original_saved_plan(self,stage,key,month,payload):
 if self.store.namespace==TARGET8_NS and stage=='plan' and key==TARGET8_KEY and month==9:
  value=self._call_once(stage,key,month,payload)
  self.store.put('audit',key+'_response_origin_recovery18',month,dict(final_response_id='response/'+key,schema_reanswered=False,existing_retry_preserved=True,reason='Original response has complete alternative; only non-action metadata removed; monthly actions equal saved retry'))
  return value
 return BASE_CALL(self,stage,key,month,payload)
def decode_saved(raw,stage,month):
 if raw==RAW8 and stage=='plan' and month==9:
  clean=json.loads(raw);assert clean.pop('stage')=='plan'
  extras={}
  for m,a in clean['schedule'].items():
   extras[m]=dict(cons_id=a.pop('cons_id'),cons=a.pop('cons'))
   assert extras[m]==dict(cons_id=f'plan/m{int(m):03d}',cons='current')
  result,audit=BASE_DECODE(json.dumps(clean,ensure_ascii=False),stage,month);assert result==clean
  audit['exact_saved_schedule_metadata']=dict(raw_sha256=hashlib.sha256(raw.encode()).hexdigest(),stage='plan',extra_fields=extras,all_original_actions_and_alternative_unchanged=True,retry_response_preserved_but_not_used=True)
  return result,audit
 if raw==RAW7 and stage=='decide' and month==6:
  clean=json.loads(raw);assert clean.pop('stage')=='decide'
  n=clean['environment_understanding'].pop('net_cash_income_krw');assert n==1847040 and n==clean['environment_understanding']['income_krw']
  a=clean['environment_understanding']['arrears_open_krw'];assert a==dict(debt=0,health=0,pension=0)
  clean['environment_understanding']['arrears_open_krw']=sum(a.values())
  result,audit=BASE_DECODE(json.dumps(clean,ensure_ascii=False),stage,month);assert result==clean
  audit['exact_saved_duplicate_metadata']=dict(raw_sha256=hashlib.sha256(raw.encode()).hexdigest(),stage='decide',net_cash_income_krw=n,original_arrears_breakdown=a,all_other_values_unchanged=True)
  return result,audit
 if raw==RAW6 and stage=='decide' and month==11:
  v=json.loads(raw);assert set(v)=={'stage','output_contract'} and v['stage']=='decide'
  clean=json.loads(json.dumps(v['output_contract']));a=clean['environment_understanding']['arrears_open_krw'];assert a==dict(debt=0,health=0,pension=0)
  clean['environment_understanding']['arrears_open_krw']=sum(a.values())
  result,audit=BASE_DECODE(json.dumps(clean,ensure_ascii=False),stage,month);assert result==clean
  audit['exact_saved_wrapper_zero_breakdown']=dict(raw_sha256=hashlib.sha256(raw.encode()).hexdigest(),stage='decide',original_arrears_breakdown=a,all_other_values_unchanged=True)
  return result,audit
 if raw==RAW5 and stage=='decide' and month==17:
  clean=json.loads(raw);assert 'household_understanding' not in clean
  clean['household_understanding']=None
  result,audit=BASE_DECODE(json.dumps(clean,ensure_ascii=False),stage,month)
  assert result==clean
  audit['exact_post_first_month_null_placeholder']=dict(raw_sha256=hashlib.sha256(raw.encode()).hexdigest(),field='household_understanding',all_original_values_unchanged=True)
  return result,audit
 if raw==RAW4 and stage=='decide' and month==12:
  clean=json.loads(raw);assert clean.pop('stage')=='decide'
  assert clean['environment_understanding'].pop('net_cash_income_krw')==0 and clean['environment_understanding']['income_krw']==0
  a=clean['environment_understanding']['arrears_open_krw'];assert a==dict(debt=0,health=0,pension=0);clean['environment_understanding']['arrears_open_krw']=sum(a.values())
  result,audit=BASE_DECODE(json.dumps(clean,ensure_ascii=False),stage,month);assert result==clean
  audit['exact_saved_metadata_zero_breakdown']=dict(raw_sha256=hashlib.sha256(raw.encode()).hexdigest(),stage='decide',duplicate_net_cash_income_krw=0,original_arrears_breakdown=a,all_other_values_unchanged=True)
  return result,audit
 if raw==RAW3 and stage=='decide' and month==13:
  v=json.loads(raw);clean=json.loads(raw)
  assert clean['environment_understanding'].pop('net_cash_income_krw')==0 and clean['environment_understanding']['income_krw']==0
  result,audit=BASE_DECODE(json.dumps(clean,ensure_ascii=False),stage,month);assert result==clean
  audit['exact_saved_duplicate_net_income']=dict(raw_sha256=hashlib.sha256(raw.encode()).hexdigest(),removed_field='environment_understanding/net_cash_income_krw',removed_value=0,all_other_values_unchanged=True)
  return result,audit
 if raw==RAW2 and stage=='decide' and month==9:
  v=json.loads(raw);assert set(v)=={'type','stage','output_contract'} and v['type']=='json_object' and v['stage']=='decide'
  result,audit=BASE_DECODE(json.dumps(v['output_contract'],ensure_ascii=False),stage,month)
  assert result==v['output_contract']
  audit['exact_saved_wrapper_removed']=dict(raw_sha256=hashlib.sha256(raw.encode()).hexdigest(),wrapper={k:v[k]for k in ['type','stage']},all_inner_values_unchanged=True)
  return result,audit
 if raw==RAW and stage=='decide' and month==6:
  v=json.loads(raw);assert set(v)=={'type','stage','output'} and v['type']=='json_object' and v['stage']=='decide'
  clean=json.loads(json.dumps(v['output']));a=clean['environment_understanding']['arrears_open_krw'];assert a==dict(debt=0,health=0,pension=0)
  clean['environment_understanding']['arrears_open_krw']=sum(a.values())
  result,audit=BASE_DECODE(json.dumps(clean,ensure_ascii=False),stage,month)
  assert result==clean
  audit['exact_saved_wrapper_and_zero_breakdown']=dict(raw_sha256=hashlib.sha256(raw.encode()).hexdigest(),wrapper={k:v[k]for k in ['type','stage']},original_zero_breakdown=a,action_selection_unchanged=True)
  return result,audit
 return BASE_DECODE(raw,stage,month)
def put_versioned(self,kind,key,month,data,*args,**kwargs):
 if self.namespace==TARGET8_NS and kind=='audit' and key in {TARGET8_KEY+'_syntax_v37',TARGET8_KEY+'_format_adapter_v37'}:key+='_continue24_recovery18'
 if self.namespace==TARGET7_NS and kind=='audit' and key in {TARGET7_KEY+'_syntax_v37',TARGET7_KEY+'_action_patch',TARGET7_KEY+'_format_adapter_v37'}:key+='_continue24_recovery16'
 if self.namespace==TARGET6_NS and kind=='audit' and key in {TARGET6_KEY+'_syntax_v37',TARGET6_KEY+'_action_patch',TARGET6_KEY+'_format_adapter_v37'}:key+='_continue24_recovery15'
 if self.namespace==TARGET5_NS and kind=='audit' and key in {TARGET5_KEY+'_syntax_v37',TARGET5_KEY+'_action_patch',TARGET5_KEY+'_format_adapter_v37'}:key+='_continue24_recovery12'
 if self.namespace==TARGET4_NS and kind=='audit' and key in {TARGET4_KEY+'_syntax_v37',TARGET4_KEY+'_action_patch',TARGET4_KEY+'_format_adapter_v37'}:key+='_continue24_recovery10'
 if self.namespace==TARGET3_NS and kind=='audit' and key in {TARGET3_KEY+'_syntax_v37',TARGET3_KEY+'_action_patch',TARGET3_KEY+'_format_adapter_v37'}:key+='_continue24_recovery8'
 if self.namespace==TARGET2_NS and kind=='audit' and key==TARGET2_KEY+'_syntax_v37':key+='_continue24_recovery6'
 if self.namespace==TARGET_NS and kind=='audit' and key==TARGET_KEY+'_syntax_v37':key+='_continue24_recovery3'
 return BASE_PUT(self,kind,key,month,data,*args,**kwargs)

def install():
 global BASE_DECODE,BASE_PUT,BASE_CALL
 base.prior.install();launch.gate.continuation_approved=base.accepted
 BASE_CALL=engine.MonthlyEngine._call;engine.MonthlyEngine._call=original_saved_plan
 BASE_DECODE=engine.decode_response;engine.decode_response=decode_saved
 BASE_PUT=engine.RecordStore.put;engine.RecordStore.put=put_versioned
 source=inspect.getsource(launch.run.run_parallel)
 source=source.replace('     if control.stop.is_set():return',"     if (name in {'main006_B','main004_D0'} and month>=6) or (name=='main005_C' and month>=8) or (name=='main003_B' and month>=10) or (name=='main004_B' and month>=13) or (name=='main003_D1' and month>=12) or (name=='main007_C' and month>=14) or (name=='main003_D0' and month>=21) or (name=='main007_D1' and month>=23) or (name=='main009_D0' and month>=12):continue\n     if control.stop.is_set():return")
 source=source.replace('blocked=dict(errors)',"blocked=dict(errors, **({n:dict(month=m,error_type='HELD_SCHEMA_EXTRA_APPROVAL_PENDING') for n,m in [('main006_B',6),('main004_D0',6),('main005_C',8),('main003_B',10),('main004_B',13),('main003_D1',12),('main007_C',14),('main003_D0',21),('main007_D1',23),('main009_D0',12)]} if months>=6 else {}))")
 source=source.replace("status='STOPPED' if errors or control.stop.is_set() else 'FINISHED';publish(status)","status='STOPPED' if errors or control.stop.is_set() else ('PARTIAL_FINISHED_SCHEMA_HELD' if months>=6 else 'FINISHED');publish(status)")
 source=source.replace("paths=progress['paths'],blocked=errors","paths=progress['paths'],blocked=progress['blocked']")
 assert "if (name in {'main006_B','main004_D0'} and month>=6) or (name=='main005_C' and month>=8) or (name=='main003_B' and month>=10) or (name=='main004_B' and month>=13) or (name=='main003_D1' and month>=12) or (name=='main007_C' and month>=14) or (name=='main003_D0' and month>=21) or (name=='main007_D1' and month>=23) or (name=='main009_D0' and month>=12):continue" in source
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
  assert cycles==1431 and executions==1432
  en,env=next((e,v)for n,e,v in paths if n=='main012_C')
  state=en.store.get('state','m008_close')['data'];obs=env.observe(state,9)
  try:en.step(obs)
  except engine.UnknownCallOutcome:pass
  plan=en.store.get('plan','m009_p000')['data'];first=json.loads(RAW8)
  assert plan['alternative_action']==first['alternative_action']
  retry=json.loads(en.store.get('response','m009_p000_schema_retry1')['data']['raw_text'])
  assert plan['schedule']==retry['schedule']
  for m,a in first['schedule'].items():a.pop('cons_id');a.pop('cons')
  assert plan['schedule']==first['schedule']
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
  ps=[('main006_B',E('main006'),env),('main006_C',E('main006'),env),('main007_B',E('main007'),env),('main004_D0',E('main004'),env),('main005_C',E('main005'),env),('main003_B',E('main003'),env),('main004_B',E('main004'),env),('main003_D1',E('main003'),env),('main007_C',E('main007'),env),('main003_D0',E('main003'),env),('main007_D1',E('main007'),env),('main009_D0',E('main009'),env)]
  assert launch.run.run_parallel(Path(td),ps,launch.run.DispatchControl(),months=24,workers=2)=='PARTIAL_FINISHED_SCHEMA_HELD'
  assert ps[0][1].store.months==list(range(1,6))and ps[1][1].store.months==list(range(1,25))and ps[2][1].store.months==list(range(1,25))and ps[3][1].store.months==list(range(1,6))and ps[4][1].store.months==list(range(1,8))and ps[5][1].store.months==list(range(1,10))and ps[6][1].store.months==list(range(1,13))and ps[7][1].store.months==list(range(1,12))and ps[8][1].store.months==list(range(1,14))and ps[9][1].store.months==list(range(1,21))and ps[10][1].store.months==list(range(1,23))and ps[11][1].store.months==list(range(1,12))
 for p,h in original.items():assert base.sha(LIVE/p)==h
 launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,unsent=proof,scheduler_mock=True,source_hashes=original,runtime_sha256=base.sha(__file__)));print('PASS 1431 cycles,1432 ledgers,recovered original plan,four unsent,ten held',flush=True)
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
   launch.run.atomic(OUT/'applied.json',dict(unsent_archived=4,held=['main006_B from month6','main004_D0 from month6','main005_C from month8','main003_B from month10','main004_B from month13','main003_D1 from month12','main007_C from month14','main003_D0 from month21','main007_D1 from month23','main009_D0 from month12'],new_paid_retries=0))
 return launch.execute(24)
if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
