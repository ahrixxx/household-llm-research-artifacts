"""User-approved 12-household execution; exact one extra plan reanswer for 14D0."""
import json,inspect,shutil,tempfile,sys,hashlib
from pathlib import Path
import phase2_main50_continue24_recovery18_20261202 as prior
base=prior.base;launch=prior.launch;LIVE=prior.LIVE
OUT=LIVE/'isolated_retry17_dispatchfix_20261202'
engine=prior.engine
NS=dict(household='main014',condition='D0',repeat=0)
KEY='m008_p000';RETRY=KEY+'_user_schema_retry2'
BASE_CALL=None

def retry14(self,stage,key,month,payload):
 if self.store.namespace==NS and stage=='plan' and key==KEY and month==8:
  p=engine.clone(payload)
  p['format_feedback']=dict(original_response_id='response/'+KEY+'_schema_retry1',raw_response=self.store.get('response',KEY+'_schema_retry1')['data']['raw_text'],instruction='사용자가 이 계획만 추가 1회 재응답을 승인했다. 최초 응답의 housing_payment_krw 합계와 세부액이 달랐고, 재응답은 필수 alternative_action을 누락했다. 동일 정보와 상태에서 주거비 합계와 세부액이 일치하고 alternative_action을 포함하는 완전한 계획을 제출하라. 행동과 금액은 네가 판단하며 시스템은 보충하지 않는다. 추가 자동 재응답은 없다.')
  value=self._call_once(stage,RETRY,month,p)
  self.store.put('audit',KEY+'_response_origin_parallel12',month,dict(final_response_id='response/'+RETRY,schema_reanswered=True,user_authorization='이 계획만 추가 1회 재응답 승인',original_preserved=True))
  return value
 return BASE_CALL(self,stage,key,month,payload)

ALIAS_NS=dict(household='main009',condition='D1',repeat=0)
ALIAS_KEY='m017_a000_schema_retry1'
ALIAS_RAW=json.loads((LIVE/'records_prompt_v53_full_memory'/base.digest(ALIAS_NS)/'response'/(ALIAS_KEY+'.json')).read_text())['data']['raw_text']
BASE_DECODE=None
BASE_PUT=None

def decode_alias(raw,stage,month):
 if raw==ALIAS_RAW and stage=='decide' and month==17:
  v=json.loads(raw);c=v['contract_understanding'];assert 'grant_month_after_next_krw' not in c and 'grant_after_next_krw'in c
  value=c.pop('grant_after_next_krw');c['grant_month_after_next_krw']=value
  result,audit=BASE_DECODE(json.dumps(v,ensure_ascii=False),stage,month)
  audit['exact_saved_field_alias']=dict(original_raw_sha256=hashlib.sha256(raw.encode()).hexdigest(),old_name='grant_after_next_krw',new_name='grant_month_after_next_krw',original_value=value,values_unchanged=True)
  return result,audit
 return BASE_DECODE(raw,stage,month)

def put_alias(self,kind,key,month,data,*args,**kwargs):
 if self.namespace==ALIAS_NS and kind=='audit' and key in {ALIAS_KEY+'_syntax_v37',ALIAS_KEY+'_format_adapter_v37',ALIAS_KEY+'_action_patch'}:key+='_parallel12_recovery2'
 return BASE_PUT(self,kind,key,month,data,*args,**kwargs)

EXTRA_NS=dict(household='main015',condition='D1',repeat=0)
EXTRA_KEY='m007_p000'
EXTRA_RETRY=EXTRA_KEY+'_user_schema_retry2'
BEFORE_EXTRA=None

def retry15(self,stage,key,month,payload):
 if self.store.namespace==EXTRA_NS and stage=='plan' and key==EXTRA_KEY and month==7:
  p=engine.clone(payload)
  p['format_feedback']=dict(original_response_id='response/'+EXTRA_KEY+'_schema_retry1',raw_response=self.store.get('response',EXTRA_KEY+'_schema_retry1')['data']['raw_text'],instruction='사용자가 이 계획만 추가 1회 재응답을 승인했다. 앞선 두 응답 모두 필수 alternative_action을 누락했다. 동일 정보와 상태에서 alternative_action을 포함하는 완전한 계획을 제출하라. 행동과 금액은 네가 판단하며 시스템은 보충하지 않는다. 추가 자동 재응답은 없다.')
  value=self._call_once(stage,EXTRA_RETRY,month,p)
  self.store.put('audit',EXTRA_KEY+'_response_origin_isolated',month,dict(final_response_id='response/'+EXTRA_RETRY,schema_reanswered=True,user_authorization='이 계획만 추가 1회 재응답 승인',original_preserved=True))
  return value
 return BEFORE_EXTRA(self,stage,key,month,payload)

LIMIT_NS=dict(household='main017',condition='D1',repeat=0)
LIMIT_KEY='m006_p000'
LIMIT_RETRY=LIMIT_KEY+'_user_retry1'
BEFORE_LIMIT=None

def retry17(self,stage,key,month,payload):
 if self.store.namespace==LIMIT_NS and stage=='plan' and key==LIMIT_KEY and month==6:
  p=engine.clone(payload);p['authorized_retry_identity']=dict(original_request=LIMIT_KEY,attempt=1,reason='user_approved_retry_after_saved_length_response')
  value=self._call_once(stage,LIMIT_RETRY,month,p)
  self.store.put('audit',LIMIT_KEY+'_response_origin_length_retry',month,dict(final_response_id='response/'+LIMIT_RETRY,user_authorization='이 요청만 별도 1회 재시도 승인',original_provider_response_preserved=True,original_finish_reason='length',maximum_extra_attempts=1))
  return value
 return BEFORE_LIMIT(self,stage,key,month,payload)

def pending_unsent():
 rows=base.prior.prior.pending();original=[x for x in rows if x['namespace']==LIMIT_NS and Path(x['request']).stem==LIMIT_KEY]
 assert len(original)==1 and original[0]['provider_present'] and original[0]['budget_present']
 key=original[0]['provider_key'];files=list((LIVE/'provider_journal').glob('*/response/'+key+'.json'));assert len(files)==1
 response=json.loads(files[0].read_text())['data'];assert response['finish_reason']=='length' and response['output_tokens']==32768
 collided=[x for x in rows if x['namespace']==LIMIT_NS and Path(x['request']).stem==LIMIT_RETRY]
 assert len(collided)==1 and collided[0]['provider_key']==key
 old_time=json.loads((LIVE/collided[0]['request']).read_text())['created_at'];provider_time=json.loads(list((LIVE/'provider_journal').glob('*/request/'+key+'.json'))[0].read_text())['created_at'];assert provider_time<old_time
 remaining=[x for x in rows if x is not original[0] and x is not collided[0]];assert all(not x['provider_present']and not x['budget_present']for x in remaining)
 return remaining

def install():
 global BASE_CALL,BASE_DECODE,BASE_PUT,BEFORE_EXTRA,BEFORE_LIMIT
 original_scheduler=inspect.getsource(launch.run.run_parallel)
 prior.install();BASE_CALL=engine.MonthlyEngine._call;engine.MonthlyEngine._call=retry14
 BASE_DECODE=engine.decode_response;engine.decode_response=decode_alias
 BASE_PUT=engine.RecordStore.put;engine.RecordStore.put=put_alias
 holds={'main006_B':6,'main004_D0':6,'main005_C':8,'main003_B':10,'main004_B':13,'main003_D1':12,'main007_C':14,'main003_D0':21,'main007_D1':23,'main009_D0':12,'main012_D0':12}
 source=original_scheduler.replace('     if control.stop.is_set():return',f'     if name in {holds!r} and month>={holds!r}[name]:continue\n     if control.stop.is_set():return')
 source=source.replace('blocked=dict(errors)',f"blocked=dict(errors, **({{n:dict(month=m,error_type='HELD_SCHEMA_EXTRA_APPROVAL_PENDING') for n,m in {holds!r}.items()}} if months>=6 else {{}}))")
 source=source.replace("status='STOPPED' if errors or control.stop.is_set() else 'FINISHED';publish(status)","status='STOPPED' if errors or control.stop.is_set() else ('PARTIAL_FINISHED_SCHEMA_HELD' if months>=6 else 'FINISHED');publish(status)")
 source=source.replace('paths=progress[\'paths\'],blocked=errors',"paths=progress['paths'],blocked=progress['blocked']")
 exec(compile(source,__file__+':held11','exec'),launch.run.__dict__)
 source=inspect.getsource(launch.run.execute)
 assert 'not 1<=workers<=8' in source
 source=source.replace('not 1<=workers<=8','not 1<=workers<=12')
 exec(compile(source,__file__+':execute12','exec'),launch.run.__dict__)
 source=inspect.getsource(launch.execute)
 assert 'workers=8,control=control' in source
 source=source.replace('workers=8,control=control','workers=12,control=control')
 exec(compile(source,__file__+':launch12','exec'),launch.__dict__)
 BEFORE_EXTRA=engine.MonthlyEngine._call;engine.MonthlyEngine._call=retry15
 from phase2_main50_isolated_scheduler_20261202 import run_parallel
 launch.run.run_parallel=run_parallel
 BEFORE_LIMIT=engine.MonthlyEngine._call;engine.MonthlyEngine._call=retry17

def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  proof=pending_unsent();assert all(not x['provider_present'] and not x['budget_present'] for x in proof)
  original={str(p.relative_to(LIVE)):base.sha(p) for p in (LIVE/'records_prompt_v53_full_memory').rglob('*.json')}
  with tempfile.TemporaryDirectory()as td:
   root=Path(td);shutil.copytree(LIVE/'records_prompt_v53_full_memory',root/'records_prompt_v53_full_memory');ids={}
   for d in (root/'records_prompt_v53_full_memory').iterdir():
    j=json.loads((d/'config/run.json').read_text());ids[base.digest(j['namespace'])]=j['data']['model']
   paths=launch.run.build_paths(root,lambda ns:base.prior.base.NoCall(ids[base.digest(ns)]));cycles=0;executions=0
   for name,en,env in paths:
    for rec in en.store.list('execution'):
     m=rec['month'];state=env.initial_state()if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m);ex=rec['data'];v=env.preview(env.open_month(state,m,obs),obs,ex['requested_action']);assert v['action']==ex['action'] and v['closing_state']==ex['closing_state'] and v['calculation']['liquid_asset_identity_residual_krw']==0;executions+=1
     if en.store.get('event',f'm{m:03d}_complete'):assert en.step(obs)['status']=='COMPLETE';cycles+=1
   progress=json.loads((LIVE/'progress.json').read_text());assert cycles==sum(x['completed_cycles'] for x in progress['paths']) and executions==sum(x['completed_months'] for x in progress['paths'])
   assert launch.run.checkpoint(paths)['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
   for p,h in original.items():assert base.sha(root/p)==h
   en,env=next((e,v)for n,e,v in paths if n=='main009_D1');obs=env.observe(en.store.get('state','m016_close')['data'],17)
   try:en.step(obs)
   except engine.UnknownCallOutcome:pass
   ex=en.store.get('execution','m017')['data']
   from phase2_integrated_v53.action_patch import materialize_response
   original_action,_=materialize_response(json.loads(ALIAS_RAW),en.store.get('request',ALIAS_KEY)['data'])
   assert ex['requested_action']==original_action['action']
   assert ex['calculation']['liquid_asset_identity_residual_krw']==0
   for p,h in original.items():assert base.sha(root/p)==h
   en,env=next((e,v)for n,e,v in paths if n=='main017_D1');obs=env.observe(en.store.get('state','m005_close')['data'],6)
   for kind in ['request','failure']:
    f=en.store.path(kind,LIMIT_RETRY)
    if f.exists():dest=root/'collision_epoch'/kind/f.name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dest))
   try:en.step(obs)
   except engine.UnknownCallOutcome:pass
   q=engine.clone(en.store.get('request',LIMIT_RETRY)['data']);assert q['context'].pop('authorized_retry_identity')['attempt']==1
   assert q==en.store.get('request',LIMIT_KEY)['data'] and not en.store.get('response',LIMIT_RETRY)
   assert base.digest(en.store.get('request',LIMIT_RETRY)['data'])!=base.digest(en.store.get('request',LIMIT_KEY)['data'])
  for p,h in original.items():assert base.sha(LIVE/p)==h
  isolation=json.loads((launch.ROOT/'outputs/phase2_isolated_scheduler_validation_20261202/validation.json').read_text());assert isolation['status']=='PASS_OFFLINE'
  capacity=json.loads((launch.ROOT/'outputs/phase2_parallel_capacity_check_20261202/validation_held11.json').read_text())
  assert capacity['status']=='PASS_OFFLINE' and any(x['workers']==12 and x['observed_parallel']==12 and x['no_missing'] for x in capacity['scheduler'])
  launch.run.atomic(OUT/'preservation.json',original)
  launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,unsent=proof,workers=12,original_bytes_unchanged=True,independent_ledger=True,first_month_hash=True,retry_economic_input_identical=True,retry_authorization='이 계획만 추가 1회 재응답 승인',retry_namespace=NS,retry_key=RETRY,maximum_extra_attempts=1,prior_10_holds_unchanged=True,new_hold="main012_D0 from month12",exact_alias_recovery='main009_D1 m017 grant_after_next_krw',recovered_action_unchanged=True,runtime_sha256=base.sha(__file__),scheduler_sha256=base.sha(launch.ROOT/'analysis/phase2_main50_isolated_scheduler_20261202.py'),isolated_errors=['InvalidModelOutput'],extra15_authorization='이 계획만 추가 1회 재응답 승인',extra15_key=EXTRA_RETRY,limit17_authorization="이 요청만 별도 1회 재시도 승인",limit17_key=LIMIT_RETRY,limit17_original_preserved=True,collision_before_dispatch=True,distinct_retry_identity=True,paid_calls=0))
 print('PASS',cycles,executions,'12 workers; 11 holds',flush=True)

def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE' and v['runtime_sha256']==base.sha(__file__);assert v['scheduler_sha256']==base.sha(launch.ROOT/'analysis/phase2_main50_isolated_scheduler_20261202.py');install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert pending_unsent()==v['unsent']
   for p,h in json.loads((OUT/'preservation.json').read_text()).items():assert base.sha(LIVE/p)==h
   collision=LIVE/'records_prompt_v53_full_memory'/base.digest(LIMIT_NS)
   for kind in ['request','failure']:
    f=collision/kind/(LIMIT_RETRY+'.json')
    if f.exists():
     dest=OUT/'epoch'/f.relative_to(LIVE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dest))
   for row in v['unsent']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dest=OUT/'epoch'/f.relative_to(LIVE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dest))
   launch.run.atomic(OUT/'applied.json',dict(unsent_archived=len(v['unsent']),workers=12,old_10_holds_preserved=True,retry_authorization=v['retry_authorization'],retry_key=RETRY))
 return launch.execute(24)
if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
