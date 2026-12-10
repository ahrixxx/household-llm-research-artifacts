"""Two explicitly approved 402 retries; 20C HTTP429 stays held."""
import json,shutil,tempfile,sys
from pathlib import Path
import phase2_main50_balance_hold_resume_20261203 as prior
base=prior.base;launch=prior.launch;LIVE=prior.LIVE;engine=prior.engine
OUT=LIVE/'balance_retry2_20261203'
TARGETS={'main023_D1':(13,'m013_a000','decide'),'main024_C':(21,'m021_reflection','reflect')}
BASE_CALL=None

def retry(self,stage,key,month,payload):
 name=self.store.namespace['household']+'_'+self.store.namespace['condition']
 if name in TARGETS and TARGETS[name]==(month,key,stage):
  p=engine.clone(payload);p['authorized_retry_identity']=dict(original_request=key,attempt=1,reason='user_explicit_402_retry_20261203')
  retrykey=key+'_user_402_retry1';value=self._call_once(stage,retrykey,month,p)
  self.store.put('audit',key+'_response_origin_402_retry',month,dict(final_response_id='response/'+retrykey,maximum_extra_attempts=1,original_preserved=True,user_approval='이 2건의 재전송·추가 유료 재시도 각 1회 승인'))
  return value
 return BASE_CALL(self,stage,key,month,payload)

def install():
 global BASE_CALL
 prior.install();BASE_CALL=engine.MonthlyEngine._call;engine.MonthlyEngine._call=retry

def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  v=json.loads((prior.OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE'and v['runtime_sha256']==base.sha(prior.__file__)
  assert (prior.OUT/'applied.json').exists()
  # Reuse just-completed full replay only after proving all its source bytes persist.
  for rel,h in json.loads((prior.OUT/'preservation.json').read_text()).items():
   q=LIVE/rel
   if not q.exists():q=prior.OUT/'epoch'/rel
   assert q.exists()and base.sha(q)==h
  proof,unknown=prior.pending();assert not proof
  holds=json.loads((LIVE/'isolated_path_holds.json').read_text());assert holds['main020_C']['month']==19
  assert all(holds[n]['month']==m for n,(m,k,s)in TARGETS.items())
  original={str(p.relative_to(LIVE)):base.sha(p)for p in (LIVE/'records_prompt_v53_full_memory').rglob('*.json')}
  with tempfile.TemporaryDirectory()as td:
   root=Path(td);shutil.copytree(LIVE/'records_prompt_v53_full_memory',root/'records_prompt_v53_full_memory');ids={}
   for d in (root/'records_prompt_v53_full_memory').iterdir():
    j=json.loads((d/'config/run.json').read_text());ids[base.digest(j['namespace'])]=j['data']['model']
   paths=launch.run.build_paths(root,lambda ns:base.prior.base.NoCall(ids[base.digest(ns)]))
   auth=json.loads((launch.PREP/'authorization.json').read_text());budget=json.loads((LIVE/'budget_cny.json').read_text());manifest=[]
   for name,(m,key,stage)in TARGETS.items():
    en,env=next((e,v)for n,e,v in paths if n==name);obs=env.observe(en.store.get('state',f'm{m-1:03d}_close')['data'],m)
    rk=key+'_user_402_retry1';assert not en.store.get('request',rk)
    try:en.step(obs)
    except engine.UnknownCallOutcome:pass
    req=en.store.get('request',rk)['data'];q=engine.clone(req);assert q['context'].pop('authorized_retry_identity')['attempt']==1
    assert q==en.store.get('request',key)['data']and not en.store.get('response',rk)
    pk=base.digest(dict(namespace=en.store.namespace,request=req,authorization=base.digest(auth)))
    assert pk not in budget['requests']and not list((LIVE/'provider_journal').glob('*/request/'+pk+'.json'))
    manifest.append(dict(path=name,month=m,stage=stage,key=rk,provider_key=pk,economic_inputs_identical=True))
   assert len({x['provider_key']for x in manifest})==2
   for rel,h in original.items():assert base.sha(root/rel)==h
  for rel,h in original.items():assert base.sha(LIVE/rel)==h
  launch.run.atomic(OUT/'preservation.json',original)
  launch.run.atomic(OUT/'authorization.json',dict(user_approval='이 2건의 재전송·추가 유료 재시도 각 1회 승인',requests=manifest,main020_C_still_held=True))
  launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles=v['cycles'],executions=v['executions'],full_replay_evidence=str(prior.OUT/'validation.json'),prior_sha256=base.sha(prior.__file__),runtime_sha256=base.sha(__file__),holds_before=holds,unknown_preserved=unknown,paid_calls=0,economic_inputs_identical=True))
 print('PASS',v['cycles'],v['executions'],'two scoped retries; original hashes match full replay; 20C held',flush=True)

def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE'and v['runtime_sha256']==base.sha(__file__)and v['prior_sha256']==base.sha(prior.__file__)
 install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   for rel,h in json.loads((OUT/'preservation.json').read_text()).items():assert base.sha(LIVE/rel)==h
   holds=json.loads((LIVE/'isolated_path_holds.json').read_text());assert holds==v['holds_before']
   shutil.copy2(LIVE/'isolated_path_holds.json',OUT/'holds_before.json')
   for n in TARGETS:holds.pop(n)
   assert holds['main020_C']['month']==19
   launch.run.atomic(LIVE/'isolated_path_holds.json',holds)
   launch.run.atomic(OUT/'applied.json',dict(released=list(TARGETS),retries_each=1,main020_C_held=True))
 return launch.execute(24)
if __name__=='__main__':
 if '--verify'in sys.argv:verify()
 elif '--execute'in sys.argv:print(execute(),flush=True)
