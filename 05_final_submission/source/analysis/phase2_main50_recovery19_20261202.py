"""Recover unsent requests; hold new unknown outcome unless explicitly authorized."""
import json,hashlib,shutil,tempfile,inspect,argparse
from pathlib import Path
import phase2_main50_recovery9_20261201 as prior
base=prior.base
recovery=base.recovery;launch=base.launch;LIVE=base.LIVE;OUT=LIVE/'recovery19_20261202'

from phase2_integrated_v53.store import clone
import phase2_integrated_v53.engine as engine
BASE_CALL=None
PLAN_NS=dict(household='main020',condition='D0',repeat=0)
PLAN_KEY='m003_p000';RETRY_KEY=PLAN_KEY+'_user_schema_retry2'
def scoped_call(self,stage,key,month,payload):
 if self.store.namespace==dict(household='main018',condition='D0',repeat=0) and stage=='plan' and key=='m004_p000' and month==4:
  try:
   value=self._call_once(stage,key,month,payload)
   response_key=key+'_user_retry1'
  except engine.InvalidModelOutput:
   response_key=key+'_schema_retry1'
   retry=clone(payload)
   retry['format_feedback']=dict(original_response_id='response/'+key+'_user_retry1',raw_response=self.store.get('response',key+'_user_retry1')['data']['raw_text'],instruction='앞선 응답이 필수 alternative_action을 누락했다. 동일 정보·상태에서 모든 필수 항목을 포함한 계약에 맞는 새 응답을 제출한다. 원응답은 집행되지 않았고 보존된다. 금액은 네가 판단한다.')
   value=self._call_once(stage,response_key,month,retry)
  self.store.put('audit',key+'_response_origin',month,dict(final_response_id='response/'+response_key,schema_reanswered=response_key.endswith('_schema_retry1')))
  return value
 if self.store.namespace==PLAN_NS and stage=='plan' and key==PLAN_KEY and month==3:
  p=clone(payload)
  p['format_feedback']=dict(original_response_id='response/'+PLAN_KEY+'_schema_retry1',raw_response=self.store.get('response',PLAN_KEY+'_schema_retry1')['data']['raw_text'],instruction='이 계획만 사용자가 승인한 추가 1회 형식 재응답이다. 앞선 응답 모두 필수 alternative_action을 누락했다. schedule과 별개인 alternative_action에 모든 필수 항목을 갖춘 전체 행동표를 포함하라. 대안의 소비·예금·ETF·결제 금액은 네가 판단한다. 시스템이 금액을 대신 채우지 않는다. 같은 가구·월·자료를 사용하며 추가 자동 재응답은 없다.')
  value=self._call_once(stage,RETRY_KEY,month,p)
  self.store.put('audit',key+'_response_origin',month,dict(final_response_id='response/'+RETRY_KEY,schema_reanswered=True))
  self.store.put('audit',key+'_extra_schema_authorization',month,dict(original_response_ids=['response/'+PLAN_KEY,'response/'+PLAN_KEY+'_schema_retry1'],retry_response_id='response/'+RETRY_KEY,approval='User explicit reply 이 계획만 추가 1회 재응답 승인',maximum_extra_attempts=1))
  return value
 return BASE_CALL(self,stage,key,month,payload)

import phase2_integrated_v53.action_patch as action_patch
WRAPPED_NS=dict(household='main026',condition='C',repeat=0)
WRAPPED_KEY='m002_a000_schema_retry1'
WRAPPED_RAW=json.loads((LIVE/'records_prompt_v53_full_memory'/recovery.digest(WRAPPED_NS)/'response'/(WRAPPED_KEY+'.json')).read_text())['data']['raw_text']
WRAPPED_VALUE=json.loads(WRAPPED_RAW)
WRAPPED_HASH=recovery.digest(WRAPPED_VALUE)
WRAPPED_RAW2=json.loads((LIVE/'records_prompt_v53_full_memory'/recovery.digest(dict(household='main026',condition='D1',repeat=0))/'response/m003_a000_schema_retry1.json').read_text())['data']['raw_text']
NULL_NS=dict(household='main030',condition='C',repeat=0)
NULL_KEY='m004_a000_schema_retry1'
NULL_RAW=json.loads((LIVE/'records_prompt_v53_full_memory'/recovery.digest(NULL_NS)/'response'/(NULL_KEY+'.json')).read_text())['data']['raw_text']
BASE_PUT=None
def put_versioned(self,kind,key,month,data,*args,**kwargs):
 if self.namespace==NULL_NS and kind=='audit' and key in {NULL_KEY+'_syntax_v37',NULL_KEY+'_action_patch',NULL_KEY+'_format_adapter_v37'}:key+='_recovery17'
 return BASE_PUT(self,kind,key,month,data,*args,**kwargs)
BASE_DECODE=None
def decode_saved(raw,stage,month):
 if raw==NULL_RAW and stage=='decide' and month==4:
  v=json.loads(raw);assert 'household_understanding' not in v
  clean=clone(v);clean['household_understanding']=None
  result,audit=BASE_DECODE(json.dumps(clean,ensure_ascii=False),stage,month)
  audit['exact_post_first_month_null_placeholder']=dict(original_sha256=recovery.digest(v),field='household_understanding',action_values_unchanged=True)
  return result,audit
 if raw==WRAPPED_RAW2 and stage=='decide' and month==3:
  v=json.loads(raw);assert set(v)=={'stage','output_contract'} and v['stage']=='decide'
  result,audit=BASE_DECODE(json.dumps(v['output_contract'],ensure_ascii=False),stage,month)
  assert result==v['output_contract']
  audit['exact_saved_wrapper_removed']=dict(original_sha256=recovery.digest(v),inner_values_unchanged=True)
  return result,audit
 if raw==WRAPPED_RAW and stage=='decide' and month==2:
  assert set(WRAPPED_VALUE)=={'stage','output_contract'} and WRAPPED_VALUE['stage']=='decide'
  result,audit=BASE_DECODE(json.dumps(WRAPPED_VALUE['output_contract'],ensure_ascii=False),stage,month)
  assert result==WRAPPED_VALUE['output_contract']
  audit['exact_saved_wrapper_removed']=dict(original_sha256=WRAPPED_HASH,inner_values_unchanged=True)
  return result,audit
 return BASE_DECODE(raw,stage,month)

def install():
 global BASE_CALL,BASE_DECODE,BASE_PUT
 prior.install();BASE_CALL=engine.MonthlyEngine._call;engine.MonthlyEngine._call=scoped_call
 report=json.loads((prior.OUT/'validation.json').read_text());auth=json.loads((prior.OUT/'retry_authorization.json').read_text())
 rows=[x for x in report['pending'] if x['provider_key'] in auth['provider_keys']]
 assert len(rows)==4 and auth['attempts_each']==1
 for row in rows:
  if not any(x['provider_key']==row['provider_key']for x in recovery.UNKNOWN):recovery.UNKNOWN.append(row)

 # User said 다시 진행해 in direct response to the scoped eight-request retry question.
 report8=json.loads((LIVE/'evening_unknown8_20261201.json').read_text())
 rows8=[x for x in report8['pending'] if x['namespace']['household']!='main015']
 assert len(rows8)==8 and all(x['provider_present'] and x['budget_present'] for x in rows8)
 for row in rows8:
  if not any(x['provider_key']==row['provider_key'] for x in recovery.UNKNOWN):recovery.UNKNOWN.append(row)

 BASE_DECODE=engine.decode_response;engine.decode_response=decode_saved
 BASE_PUT=engine.RecordStore.put;engine.RecordStore.put=put_versioned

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
 source=source.replace(old,"     if name in {'main015_D1','main025_C','main047_D1'} and month>=2:continue\n     if name=='main040_D0' and month>=3:continue\n"+old)
 source=source.replace('blocked=dict(errors)',"blocked=dict(errors, **({'main015_D1':dict(month=2,error_type='HELD_UNKNOWN_PROVIDER_OUTCOME',message='Original request and reservation preserved; explicit retry approval pending'),'main025_C':dict(month=2,error_type='HELD_MISSING_ALTERNATIVE_ACTION',message='Both responses preserved; extra schema retry approval pending'),'main040_D0':dict(month=3,error_type='HELD_MISSING_ALTERNATIVE_ACTION',message='Both responses preserved; extra schema retry approval pending'),'main047_D1':dict(month=2,error_type='HELD_MISSING_ALTERNATIVE_ACTION',message='Both responses preserved; extra schema retry approval pending')} if months>=2 else {}))")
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
   if name=='main020_D0':
    try:en.step(env.observe(en.store.get('state','m002_close')['data'],3))
    except engine.UnknownCallOutcome:pass
    old=clone(en.store.get('request',PLAN_KEY+'_schema_retry1')['data']);new=clone(en.store.get('request',RETRY_KEY)['data'])
    old['context'].pop('format_feedback');new['context'].pop('format_feedback');assert old==new,'ECONOMIC_INPUT_CHANGED'
  for name,en,env in paths:
   if name=='main018_D0':
    try:en.step(env.observe(en.store.get('state','m003_close')['data'],4))
    except engine.UnknownCallOutcome:pass
    rq=en.store.get('request','m004_p000_schema_retry1')['data']
    assert rq['context']['format_feedback']['original_response_id']=='response/m004_p000_user_retry1'
    assert en.store.get('response','m004_p000_schema_retry1') is not None
  for name,en,env in paths:
   if name=='main026_C':
    result=en.step(env.observe(en.store.get('state','m001_close')['data'],2))
    assert result['status']=='COMPLETE'
    ex=en.store.get('execution','m002')['data']
    state=en.store.get('state','m001_close')['data'];obs=env.observe(state,2);z=env.preview(env.open_month(state,2,obs),obs,ex['requested_action'])
    assert z['action']==ex['action'] and z['closing_state']==ex['closing_state'] and z['calculation']['liquid_asset_identity_residual_krw']==0
    assert en.store.get('audit',WRAPPED_KEY+'_syntax_v37')['data']['exact_saved_wrapper_removed']['inner_values_unchanged']
  for name,en,env in paths:
   if name=='main026_D1':
    try:en.step(env.observe(en.store.get('state','m002_close')['data'],3))
    except engine.UnknownCallOutcome as exc:assert 'reflection' in str(exc)
    ex=en.store.get('execution','m003')['data'];state=en.store.get('state','m002_close')['data'];obs=env.observe(state,3);z=env.preview(env.open_month(state,3,obs),obs,ex['requested_action'])
    assert z['action']==ex['action'] and z['closing_state']==ex['closing_state'] and z['calculation']['liquid_asset_identity_residual_krw']==0
  for name,en,env in paths:
   if name=='main030_C':
    result=en.step(env.observe(en.store.get('state','m003_close')['data'],4));assert result['status']=='COMPLETE'
    ex=en.store.get('execution','m004')['data'];state=en.store.get('state','m003_close')['data'];obs=env.observe(state,4);z=env.preview(env.open_month(state,4,obs),obs,ex['requested_action'])
    assert z['action']==ex['action'] and z['closing_state']==ex['closing_state'] and z['calculation']['liquid_asset_identity_residual_krw']==0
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
  paths=[('main015_D1',E('main015'),env),('main001_B',E('main001'),env),('main025_C',E('main025'),env),('main040_D0',E('main040'),env),('main047_D1',E('main047'),env)]
  assert launch.run.run_parallel(Path(td),paths,launch.run.DispatchControl(),months=4,workers=2)=='PARTIAL_FINISHED_UNKNOWN_HELD'
  assert paths[0][1].store.months==[1]and paths[1][1].store.months==[1,2,3,4] and paths[2][1].store.months==[1] and paths[3][1].store.months==[1,2] and paths[4][1].store.months==[1]
 launch.run.run_parallel=original_scheduler
 launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles_replayed=count,preserved_execution_and_response_files=len(original),pending=proof,held_scheduler_mock_pass=True,first_month_hash_unchanged=True,paid_calls=0,runtime_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
 print('PASS',count,'replayed, 5 unsent; retry response reference repaired, 1 held unknown; mock hold scheduler PASS')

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
 install_hold()
 return launch.execute(4)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');p.add_argument('--execute',action='store_true');a=p.parse_args()
 if a.verify:verify()
 elif a.execute:print(execute(),flush=True)
