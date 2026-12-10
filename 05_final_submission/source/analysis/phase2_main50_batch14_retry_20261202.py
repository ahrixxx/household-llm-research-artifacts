"""Exactly one user-approved additional response for the fourteen named held paths."""
import json,shutil,tempfile,sys
from pathlib import Path
import phase2_main50_isolated_retry17_dispatchfix_20261202 as prior
base=prior.base;launch=prior.launch;engine=prior.engine;LIVE=prior.LIVE
OUT=LIVE/'batch14_retry_20261202'
TARGETS={'main003_B':(10,'plan'),'main003_D0':(21,'plan'),'main003_D1':(12,'plan'),'main004_B':(13,'plan'),'main004_D0':(6,'plan'),'main005_C':(8,'plan'),'main006_B':(6,'plan'),'main007_C':(14,'plan'),'main007_D1':(23,'plan'),'main009_D0':(12,'plan'),'main012_B':(17,'plan'),'main012_D0':(12,'plan'),'main012_D1':(13,'decide'),'main017_D0':(5,'decide')}
BASE_CALL=None

def keys(m,stage):
 key=f'm{m:03d}_'+('p000'if stage=='plan'else'a000')
 return key,key+'_user_batch14_retry1'

def batch_call(self,stage,key,month,payload):
 name=self.store.namespace['household']+'_'+self.store.namespace['condition']
 if name in TARGETS and TARGETS[name]==(month,stage) and key==keys(month,stage)[0]:
  original,retry=keys(month,stage);old=original+'_schema_retry1';p=engine.clone(payload)
  p['format_feedback']=dict(original_response_id='response/'+old,raw_response=self.store.get('response',old)['data']['raw_text'],user_authorization='14개 저것도 다시해',batch_id='batch14_20261202',maximum_extra_attempts=1,instruction='사용자가 이 보류 요청에 한해 추가 1회 재응답을 승인했다. 동일 정보와 상태에서 출력 계약을 정확히 준수한 완전한 응답을 제출하라. 계획은 alternative_action 등 모든 필수 항목을 포함하고, 선택은 계약에 명시된 필드와 구조를 준수한다. 기존 판단을 유지하거나 수정할지는 네가 결정한다. 금액은 시스템이 채우지 않는다. 추가 자동 재응답은 없다.')
  value=self._call_once(stage,retry,month,p)
  self.store.put('audit',original+'_response_origin_batch14',month,dict(final_response_id='response/'+retry,user_authorization='14개 저것도 다시해',maximum_extra_attempts=1,original_responses_preserved=True))
  return value
 return BASE_CALL(self,stage,key,month,payload)

def install():
 global BASE_CALL
 prior.install();BASE_CALL=engine.MonthlyEngine._call;engine.MonthlyEngine._call=batch_call
 import phase2_main50_isolated_scheduler_20261202 as scheduler
 scheduler.LEGACY_HOLDS={n:m for n,m in scheduler.LEGACY_HOLDS.items()if n not in TARGETS}

def unsent():
 rows=base.prior.prior.pending();remaining=[]
 for x in rows:
  if x['namespace']==prior.LIMIT_NS and Path(x['request']).stem==prior.LIMIT_KEY:
   assert x['provider_present'] and x['budget_present']
   f=list((LIVE/'provider_journal').glob('*/response/'+x['provider_key']+'.json'));assert len(f)==1 and json.loads(f[0].read_text())['data']['finish_reason']=='length'
   continue
  remaining.append(x)
 assert all(not x['provider_present']and not x['budget_present']for x in remaining)
 return remaining

def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  proof=unsent();holds=json.loads((LIVE/'isolated_path_holds.json').read_text());assert all(n in holds and holds[n]['month']==m for n,(m,s)in TARGETS.items())
  original={str(p.relative_to(LIVE)):base.sha(p)for p in (LIVE/'records_prompt_v53_full_memory').rglob('*.json')};manifest=[]
  auth=json.loads((launch.PREP/'authorization.json').read_text());budget=json.loads((LIVE/'budget_cny.json').read_text())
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
   for name,(m,stage)in TARGETS.items():
    en,env=next((e,v)for n,e,v in paths if n==name);key,retry=keys(m,stage);obs=env.observe(en.store.get('state',f'm{m-1:03d}_close')['data'],m)
    assert not en.store.get('request',retry)
    try:en.step(obs)
    except engine.UnknownCallOutcome:pass
    request=en.store.get('request',retry)['data'];q=engine.clone(request);assert q['context'].pop('format_feedback')['maximum_extra_attempts']==1
    assert q==en.store.get('request',key)['data']and not en.store.get('response',retry)
    provider_key=base.digest(dict(namespace=en.store.namespace,request=request,authorization=base.digest(auth)))
    assert provider_key not in budget['requests'] and not list((LIVE/'provider_journal').glob('*/request/'+provider_key+'.json'))
    manifest.append(dict(path=name,month=m,stage=stage,original_response=key+'_schema_retry1',retry=retry,provider_key=provider_key,economic_input_identical=True,maximum_extra_attempts=1))
   assert len({r['provider_key']for r in manifest})==14
   for p,h in original.items():assert base.sha(root/p)==h
  for p,h in original.items():assert base.sha(LIVE/p)==h
  launch.run.atomic(OUT/'preservation.json',original);launch.run.atomic(OUT/'authorization.json',dict(user_approval='14개 저것도 다시해',scope='exact_14_requests_once_each',requests=manifest))
  launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,unsent=proof,holds_before=holds,released_exactly=list(TARGETS),runtime_sha256=base.sha(__file__),prior_runtime_sha256=base.sha(prior.__file__),scheduler_sha256=base.sha(launch.ROOT/'analysis/phase2_main50_isolated_scheduler_20261202.py'),original_bytes_unchanged=True,independent_ledger=True,first_month_hash=True,distinct_provider_keys=True,economic_inputs_identical=True,paid_calls=0))
 print('PASS',cycles,executions,'14 distinct approved retries, original preserved',flush=True)

def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE'and v['runtime_sha256']==base.sha(__file__)and v['prior_runtime_sha256']==base.sha(prior.__file__)and v['scheduler_sha256']==base.sha(launch.ROOT/'analysis/phase2_main50_isolated_scheduler_20261202.py');install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert unsent()==v['unsent']
   for p,h in json.loads((OUT/'preservation.json').read_text()).items():assert base.sha(LIVE/p)==h
   for row in v['unsent']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dest=OUT/'epoch'/f.relative_to(LIVE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dest))
   holds=json.loads((LIVE/'isolated_path_holds.json').read_text());assert holds==v['holds_before']
   shutil.copy2(LIVE/'isolated_path_holds.json',OUT/'holds_before.json')
   launch.run.atomic(LIVE/'isolated_path_holds.json',{n:x for n,x in holds.items()if n not in TARGETS})
   launch.run.atomic(OUT/'applied.json',dict(released=list(TARGETS),unsent_archived=len(v['unsent']),paid_retries_authorized=14))
 return launch.execute(24)
if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
