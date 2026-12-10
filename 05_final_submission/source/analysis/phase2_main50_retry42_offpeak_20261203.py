import json,shutil,tempfile,sys
from pathlib import Path
import phase2_main50_balance_retry2_20261203 as prior
base=prior.base;launch=prior.launch;LIVE=prior.LIVE
OUT=LIVE/'retry42_offpeak_20261203'

engine=prior.engine
TARGETS={'main039_B':(6,'m006_p000'),'main049_D1':(7,'m007_p000'),'main042_D1':(19,'m019_p000')}
BASE_CALL=None
def scoped_retry(self,stage,key,month,payload):
 if self.store.namespace['household']=='main042' and self.store.namespace['condition']=='D1' and (stage,key,month)==('plan','m019_p000',19):
  p=engine.clone(payload);p['authorized_retry_identity']=dict(original_request=key,attempt=1,reason='user_explicit_42D1_429_retry_20261203')
  rk=key+'_user_429_retry1';value=self._call_once(stage,rk,month,p)
  self.store.put('audit',key+'_response_origin_429_retry',month,dict(final_response_id='response/'+rk,maximum_extra_attempts=1,original_preserved=True,user_approval='이 1건만 추가 1회 유료 재시도 승인'))
  return value
 return BASE_CALL(self,stage,key,month,payload)
def install():
 global BASE_CALL
 prior.install();BASE_CALL=engine.MonthlyEngine._call;engine.MonthlyEngine._call=scoped_retry

def pending():
 rows=base.prior.prior.pending();unsent=[];unknown=[]
 for x in rows:
  ns=x['namespace'];name=ns['household']+'_'+ns['condition'];key=Path(x['request']).stem
  if not x['provider_present'] and not x['budget_present']:
   unsent.append(x);continue
  assert x['provider_present'] and x['budget_present']
  folder=(LIVE/x['request']).parent.parent
  if name in ['main023_D1','main024_C']:
   assert (folder/'response'/ (key+'_user_402_retry1.json')).exists();continue
  if name in ['main015_D0','main023_D0']:
   assert (folder/'response'/ (key+'_user_pause_retry1.json')).exists();continue
  if name in ['main017_D1','main039_B','main049_D1']:
   f=list((LIVE/'provider_journal').glob('*/response/'+x['provider_key']+'.json'))
   assert len(f)==1 and json.loads(f[0].read_text())['data']['finish_reason']=='length'
   if name=='main017_D1':
    assert (folder/'response'/ (key+'_user_retry1.json')).exists();continue
   unknown.append(x);continue
  assert name in ['main020_C','main042_D1'] and key=='m019_p000'
  assert not list((LIVE/'provider_journal').glob('*/response/'+x['provider_key']+'.json'))
  unknown.append(x)
 assert len(unknown)==4 and len(unsent)==6
 return unsent,unknown

def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  proof,unknown=pending()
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
   progress=json.loads((LIVE/'progress.json').read_text());assert cycles==sum(x['completed_cycles']for x in progress['paths'])and executions==sum(x['completed_months']for x in progress['paths'])
   assert launch.run.checkpoint(paths)['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
   en,env=next((e,v)for n,e,v in paths if n=='main042_D1')
   key='m019_p000';rk=key+'_user_429_retry1';assert not en.store.get('request',rk)
   obs=env.observe(en.store.get('state','m018_close')['data'],19)
   try:en.step(obs)
   except engine.UnknownCallOutcome:pass
   req=en.store.get('request',rk)['data'];q=engine.clone(req);assert q['context'].pop('authorized_retry_identity')['attempt']==1
   assert q==en.store.get('request',key)['data'] and not en.store.get('response',rk)
   auth=json.loads((launch.PREP/'authorization.json').read_text());budget=json.loads((LIVE/'budget_cny.json').read_text())
   pk=base.digest(dict(namespace=en.store.namespace,request=req,authorization=base.digest(auth)))
   assert pk not in budget['requests'] and not list((LIVE/'provider_journal').glob('*/request/'+pk+'.json'))
   launch.run.atomic(OUT/'authorization.json',dict(user_approval='이 1건만 추가 1회 유료 재시도 승인',path='main042_D1',month=19,request_key=rk,provider_key=pk,economic_inputs_identical=True,maximum_extra_attempts=1))
   for p,h in original.items():assert base.sha(root/p)==h
  for p,h in original.items():assert base.sha(LIVE/p)==h
  launch.run.atomic(OUT/'preservation.json',original)
  launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=cycles,executions=executions,unsent=proof,unknown=unknown,held_without_retry=list(TARGETS),prior_sha256=base.sha(prior.__file__),runtime_sha256=base.sha(__file__),paid_calls=0))
 print('PASS',cycles,executions, 'unsent',len(proof),flush=True)
def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE'and v['runtime_sha256']==base.sha(__file__)
 assert v['prior_sha256']==base.sha(prior.__file__)
 install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert pending()==(v['unsent'],v['unknown'])
   for p,h in json.loads((OUT/'preservation.json').read_text()).items():assert base.sha(LIVE/p)==h
   for row in v['unsent']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dest=OUT/'epoch'/f.relative_to(LIVE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dest))
   holds=json.loads((LIVE/'isolated_path_holds.json').read_text())
   for name,(month,key)in TARGETS.items():
    holds.setdefault(name,dict(month=month,error_type='HELD_PROVIDER_RESPONSE_EXPLICIT_RETRY_APPROVAL_PENDING',automatic_retry=False,reason='Preserve original provider record and reservation; no retransmission without explicit approval'))
   holds.pop('main042_D1',None)
   launch.run.atomic(LIVE/'isolated_path_holds.json',holds)
   launch.run.atomic(OUT/'applied.json',dict(user_approval='오프피크 시간동안 계속 진행',unsent_archived=len(v['unsent']),existing_holds_preserved=True,held_requests=list(TARGETS),approved_retries=1))
 return launch.execute(24)
if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
