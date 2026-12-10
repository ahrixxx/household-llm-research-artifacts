"""Exactly one user-approved retry and one lossless saved-response repair."""
import json,sys,tempfile,subprocess,shutil
from pathlib import Path
import phase2_main50_approved_retry3_20261204 as prior
base=prior.base;launch=prior.launch;LIVE=prior.LIVE;engine=prior.engine
OUT=LIVE/'approved_retry32b_20261204'
TARGETS={'main032_B':(20,'plan')}
BASE_CALL=None

def key_for(m,stage):return f'm{m:03d}_'+('p000'if stage=='plan'else'reflection')
def retry(self,stage,key,month,payload):
 name=self.store.namespace['household']+'_'+self.store.namespace['condition']
 if name in TARGETS and TARGETS[name]==(month,stage) and key==key_for(month,stage):
  p=engine.clone(payload);rk=key+'_user_approved_retry32b_20261204'
  p['authorized_retry_identity']=dict(original_request=key,attempt=1,scope='explicit_32B20_request_20261204')
  if name=='main032_B':
   old=key+'_schema_retry1';p['format_feedback']=dict(original_response_id='response/'+old,raw_response=self.store.get('response',old)['data']['raw_text'],maximum_extra_attempts=1,instruction='사용자가 이 계획만 추가 1회 재응답을 승인했다. 동일 상태에서 alternative_action 및 schedule의 모든 필수 행동표를 포함한 완전한 계획을 제출하라. 금액과 선택은 스스로 판단하며 시스템은 보충하지 않는다.')
  value=self._call_once(stage,rk,month,p)
  self.store.put('audit',key+'_response_origin_approved32b_20261204',month,dict(final_response_id='response/'+rk,maximum_extra_attempts=1,original_preserved=True,user_explicit_approval=True))
  return value
 return BASE_CALL(self,stage,key,month,payload)
FIX_NS=dict(household='main031',condition='B',repeat=0)
FIX_KEY='m024_a000_schema_retry1'
FIX_FILE=LIVE/'records_prompt_v53_full_memory'/base.digest(FIX_NS)/'response'/(FIX_KEY+'.json')
FIX_RAW=json.loads(FIX_FILE.read_text())['data']['raw_text']
BASE_DECODE=BASE_PUT=None
def decode(raw,stage,month):
 if raw==FIX_RAW and stage=='decide' and month==24:
  v=json.loads(raw);assert 'household_understanding'not in v;v['household_understanding']=None
  value,audit=BASE_DECODE(json.dumps(v,ensure_ascii=False),stage,month);audit['post_first_month_null_32b_recovery']=dict(raw_digest=base.digest(raw),all_original_values_unchanged=True);return value,audit
 return BASE_DECODE(raw,stage,month)
def put(self,kind,key,month,data,*args,**kwargs):
 if self.namespace==FIX_NS and kind in ['audit','failure'] and key.startswith(FIX_KEY):key+='_null_32b_recovery'
 return BASE_PUT(self,kind,key,month,data,*args,**kwargs)
def install():
 global BASE_CALL,BASE_DECODE,BASE_PUT
 prior.install();BASE_CALL=engine.MonthlyEngine._call;engine.MonthlyEngine._call=retry
 BASE_DECODE=engine.decode_response;engine.decode_response=decode;BASE_PUT=engine.RecordStore.put;engine.RecordStore.put=put

def unsent():
 all_rows=json.loads((LIVE/'held_audit_20261204/retry32b_unsent.json').read_text());proof=[x for x in all_rows if not x['provider_present'] and not x['budget_present']];auth=json.loads((launch.PREP/'authorization.json').read_text());budget=json.loads((LIVE/'budget_cny.json').read_text())
 assert len(proof)==len(all_rows)
 for row in proof:
  f=LIVE/row['request'];q=json.loads(f.read_text());ns=q['namespace'] if 'namespace'in q else dict(household=row['path'].split('_')[0],condition=row['path'].split('_')[1],repeat=0)
  key=base.digest(dict(namespace=ns,request=q['data'],authorization=base.digest(auth)));assert key==row['provider_key'] and key not in budget['requests'] and not list((LIVE/'provider_journal').glob('*/request/'+key+'.json'))
  assert not (f.parent.parent/'response'/f.name).exists()
 return proof

def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  proof=unsent();original={str(p.relative_to(LIVE)):base.sha(p)for p in (LIVE/'records_prompt_v53_full_memory').rglob('*.json')};holds=json.loads((LIVE/'isolated_path_holds.json').read_text());tested=[];manifest=[];auth=json.loads((launch.PREP/'authorization.json').read_text());budget=json.loads((LIVE/'budget_cny.json').read_text())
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
     m,stage=TARGETS[name];key=key_for(m,stage);rk=key+'_user_approved_retry32b_20261204';assert not en.store.get('request',rk);obs=env.observe(en.store.get('state',f'm{m-1:03d}_close')['data'],m)
     try:en.step(obs)
     except engine.UnknownCallOutcome:pass
     request=en.store.get('request',rk)['data'];q=engine.clone(request);assert q['context'].pop('authorized_retry_identity')['attempt']==1
     if name=='main032_B':assert q['context'].pop('format_feedback')['maximum_extra_attempts']==1
     assert q==en.store.get('request',key)['data'] and not en.store.get('response',rk)
     pk=base.digest(dict(namespace=en.store.namespace,request=request,authorization=base.digest(auth)));assert pk not in budget['requests'] and not list((LIVE/'provider_journal').glob('*/request/'+pk+'.json'))
     manifest.append(dict(path=name,month=m,stage=stage,original=key,retry=rk,provider_key=pk,economic_input_identical=True));tested.append(name)
   en,env=next((e,v)for n,e,v in paths if n=='main031_B');obs=env.observe(en.store.get('state','m023_close')['data'],24)
   try:en.step(obs)
   except engine.UnknownCallOutcome:pass
   assert any('post_first_month_null_32b_recovery'in str(x)for x in en.store.list('audit'))
   rec=en.store.get('execution','m024')
   if rec:
    ex=rec['data'];state=en.store.get('state','m023_close')['data'];v=env.preview(env.open_month(state,24,obs),obs,ex['requested_action']);assert v['action']==ex['action']and v['closing_state']==ex['closing_state']and v['calculation']['liquid_asset_identity_residual_krw']==0
   p=json.loads((LIVE/'progress.json').read_text());assert cycles==sum(x['completed_cycles']for x in p['paths']) and executions==sum(x['completed_months']for x in p['paths'])
   assert launch.run.checkpoint(paths)['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
   for p,h in original.items():assert base.sha(root/p)==h
  for p,h in original.items():assert base.sha(LIVE/p)==h
  assert set(tested)==set(TARGETS)
  launch.run.atomic(OUT/'preservation.json',original);launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,unsent=proof,holds=holds,approved_requests=manifest,runtime_sha=base.sha(__file__),prior_sha=base.sha(prior.__file__),paid_calls=0))
 print('PASS',cycles,executions,'1 approved retry, 1 exact null repair; unsent',len(proof),flush=True)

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
   for name in [*TARGETS,'main031_B']:del holds[name]
   launch.run.atomic(LIVE/'isolated_path_holds.json',holds);launch.run.atomic(OUT/'applied.json',dict(unsent_archived=len(v['unsent']),approved_requests=v['approved_requests'],remaining_holds=holds,extra_retry_authorizations=1))
 return launch.execute(24)

if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
