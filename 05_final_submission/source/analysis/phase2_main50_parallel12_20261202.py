"""User-approved 12-household execution; exact one extra plan reanswer for 14D0."""
import json,inspect,shutil,tempfile,sys,hashlib
from pathlib import Path
import phase2_main50_continue24_recovery18_20261202 as prior
base=prior.base;launch=prior.launch;LIVE=prior.LIVE
OUT=LIVE/'parallel12_20261202'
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

def install():
 global BASE_CALL
 prior.install();BASE_CALL=engine.MonthlyEngine._call;engine.MonthlyEngine._call=retry14
 source=inspect.getsource(launch.run.execute)
 assert 'not 1<=workers<=8' in source
 source=source.replace('not 1<=workers<=8','not 1<=workers<=12')
 exec(compile(source,__file__+':execute12','exec'),launch.run.__dict__)
 source=inspect.getsource(launch.execute)
 assert 'workers=8,control=control' in source
 source=source.replace('workers=8,control=control','workers=12,control=control')
 exec(compile(source,__file__+':launch12','exec'),launch.__dict__)

def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  proof=base.prior.prior.pending();assert len(proof)==7 and all(not x['provider_present'] and not x['budget_present'] for x in proof)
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
   assert cycles==1523 and executions==1524
   assert launch.run.checkpoint(paths)['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
   for p,h in original.items():assert base.sha(root/p)==h
   en,env=next((e,v)for n,e,v in paths if n=='main014_D0');obs=env.observe(en.store.get('state','m007_close')['data'],8)
   try:en.step(obs)
   except engine.UnknownCallOutcome:pass
   request=en.store.get('request',RETRY)['data'];old=en.store.get('request',KEY)['data']
   comparable=engine.clone(request);assert comparable['context'].pop('format_feedback')['original_response_id']=='response/'+KEY+'_schema_retry1'
   assert comparable==old
   assert not en.store.get('response',RETRY)
  for p,h in original.items():assert base.sha(LIVE/p)==h
  capacity=json.loads((launch.ROOT/'outputs/phase2_parallel_capacity_check_20261202/validation.json').read_text())
  assert capacity['status']=='PASS_OFFLINE' and any(x['workers']==12 and x['observed_parallel']==12 and x['no_missing'] for x in capacity['scheduler'])
  launch.run.atomic(OUT/'preservation.json',original)
  launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,unsent=proof,workers=12,original_bytes_unchanged=True,independent_ledger=True,first_month_hash=True,retry_economic_input_identical=True,retry_authorization='이 계획만 추가 1회 재응답 승인',retry_namespace=NS,retry_key=RETRY,maximum_extra_attempts=1,prior_10_holds_unchanged=True,runtime_sha256=base.sha(__file__),paid_calls=0))
 print('PASS 1523 cached cycles /1524 ledger executions; 12 workers; one authorized plan retry',flush=True)

def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE' and v['runtime_sha256']==base.sha(__file__);install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert base.prior.prior.pending()==v['unsent']
   for p,h in json.loads((OUT/'preservation.json').read_text()).items():assert base.sha(LIVE/p)==h
   for row in v['unsent']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dest=OUT/'epoch'/f.relative_to(LIVE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dest))
   launch.run.atomic(OUT/'applied.json',dict(unsent_archived=7,workers=12,old_10_holds_preserved=True,retry_authorization=v['retry_authorization'],retry_key=RETRY))
 return launch.execute(24)
if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
