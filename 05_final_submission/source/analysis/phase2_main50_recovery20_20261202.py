"""Four explicitly authorized held requests; immutable old results and reservations."""
import json,hashlib,shutil,tempfile,argparse
from pathlib import Path
import phase2_main50_recovery19_20261202 as prior
from phase2_integrated_v53.store import clone,digest
import phase2_integrated_v53.engine as engine
base=prior.base;launch=prior.launch;recovery=prior.recovery;LIVE=prior.LIVE;OUT=LIVE/'recovery20_20261202'
TARGETS={'main025_C':2,'main040_D0':3,'main047_D1':2}
BASE_CALL=None

def scoped(self,stage,key,month,payload):
 name=self.store.namespace['household']+'_'+self.store.namespace['condition']
 if stage=='plan' and TARGETS.get(name)==month and key==f'm{month:03d}_p000':
  retry_key=key+'_user_schema_retry2';p=clone(payload)
  p['format_feedback']=dict(original_response_id='response/'+key+'_schema_retry1',raw_response=self.store.get('response',key+'_schema_retry1')['data']['raw_text'],instruction='이 계획만 사용자가 승인한 추가 1회 형식 재응답이다. 앞선 응답 모두 필수 alternative_action을 누락했다. schedule과 별개인 alternative_action에 모든 필수 항목을 갖춘 전체 행동표를 포함하라. 대안의 소비·예금·ETF·결제 금액은 네가 판단한다. 시스템이 금액을 대신 채우지 않는다. 같은 가구·월·자료를 사용하며 추가 자동 재응답은 없다.')
  value=self._call_once(stage,retry_key,month,p)
  self.store.put('audit',key+'_response_origin',month,dict(final_response_id='response/'+retry_key,schema_reanswered=True))
  self.store.put('audit',key+'_extra_schema_authorization',month,dict(approval='왜 보류야 승인해 — four held requests explicitly approved',retry_response_id='response/'+retry_key,maximum_extra_attempts=1))
  return value
 return BASE_CALL(self,stage,key,month,payload)

def install():
 global BASE_CALL
 prior.install();BASE_CALL=engine.MonthlyEngine._call;engine.MonthlyEngine._call=scoped
 rows=json.loads((prior.OUT/'validation.json').read_text())['pending']
 row=next(x for x in rows if x['namespace']==dict(household='main015',condition='D1',repeat=0))
 assert row['provider_present'] and row['budget_present']
 if not any(x['provider_key']==row['provider_key']for x in recovery.UNKNOWN):recovery.UNKNOWN.append(row)

def verify():
 launch.verify_preparation();install();assert prior.pending()==[]
 original={str(p.relative_to(LIVE)):hashlib.sha256(p.read_bytes()).hexdigest()for kind in ['execution','response']for p in (LIVE/'records_prompt_v53_full_memory').glob('*/'+kind+'/*.json')}
 with tempfile.TemporaryDirectory()as td:
  root=Path(td);shutil.copytree(LIVE/'records_prompt_v53_full_memory',root/'records_prompt_v53_full_memory');ids={}
  for d in (root/'records_prompt_v53_full_memory').iterdir():
   j=json.loads((d/'config/run.json').read_text());ids[digest(j['namespace'])]=j['data']['model']
  paths=launch.run.build_paths(root,lambda ns:base.NoCall(ids[digest(ns)]));count=0;tested=[]
  for name,en,env in paths:
   for rec in en.store.list('execution'):
    m=rec['month'];state=env.initial_state()if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m);ex=rec['data'];z=env.preview(env.open_month(state,m,obs),obs,ex['requested_action'])
    assert z['action']==ex['action']and z['closing_state']==ex['closing_state']and z['calculation']['liquid_asset_identity_residual_krw']==0
    assert en.step(obs)['status']=='COMPLETE';count+=1
   if name in TARGETS or name=='main015_D1':
    m=TARGETS.get(name,2);key=f'm{m:03d}_p000';newkey=key+('_user_retry1'if name=='main015_D1'else '_user_schema_retry2')
    try:en.step(env.observe(en.store.get('state',f'm{m-1:03d}_close')['data'],m))
    except engine.UnknownCallOutcome:pass
    else:raise AssertionError('expected offline paid boundary')
    new=clone(en.store.get('request',newkey)['data']);old=clone(en.store.get('request',key if name=='main015_D1'else key+'_schema_retry1')['data'])
    for x in [new,old]:x['context'].pop('format_feedback',None)
    assert new==old,'economic input changed';tested.append(name)
  assert count==789 and len(tested)==4
  cp=launch.run.checkpoint(paths);assert cp['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
  for p,h in original.items():assert hashlib.sha256((root/p).read_bytes()).hexdigest()==h
 launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles_replayed=count,independent_ledger=True,original_bytes_preserved=True,first_month_hash_unchanged=True,economic_input_equal_targets=tested,paid_calls=0,runtime_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
 print('PASS 789 cached cycles; four retry boundaries; economic inputs, ledger and original bytes preserved',flush=True)

def execute():
 v=json.loads((OUT/'validation.json').read_text());a=json.loads((OUT/'authorization.json').read_text());assert v['status']=='PASS_OFFLINE'and v['runtime_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest();assert a['attempts_each']==1 and a['target_month']==4
 install();assert prior.pending()==[]
 return launch.execute(4)
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--verify',action='store_true');ap.add_argument('--execute',action='store_true');a=ap.parse_args()
 if a.verify:verify()
 elif a.execute:print(execute(),flush=True)
