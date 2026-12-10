"""Two explicitly scoped user reattempts; no inferred behavior or automatic repeats."""
import json,hashlib,shutil,tempfile,argparse
from pathlib import Path
import phase2_main50_continue4_20261201 as base
recovery=base.recovery;launch=base.launch;LIVE=base.LIVE;OUT=LIVE/'recovery4_20261201'
ORIGINAL_CALL=recovery.MonthlyEngine._call
NEW_UNKNOWN=[r for r in json.loads((LIVE/'recovery2_20261201/validation.json').read_text())['pending']if r['provider_present']][0]
PLAN_NS=dict(household='main002',condition='B',repeat=0)
PLAN_KEY='m004_p000';NEW_PLAN_KEY='m004_p000_user_schema_retry2'
FEEDBACK='이 계획만 사용자가 승인한 추가 1회 형식 재응답이다. 앞선 두 응답 모두 필수 alternative_action을 누락했다. 동일 가구·월·자료에서 schedule과 별개인 alternative_action에 전체 행동표를 반드시 포함한다. 대안의 소비·예금·ETF·결제 선택은 네가 판단한다. 시스템이 금액을 대신 채우지 않는다. 기존 응답은 보존되며 추가 자동 재응답은 없다.'

def scoped_call(self,stage,key,month,payload):
 if self.store.namespace==PLAN_NS and key==PLAN_KEY and stage=='plan':
  p=recovery.clone(payload) if hasattr(recovery,'clone')else json.loads(json.dumps(payload))
  p['format_feedback']=dict(original_response_id='response/m004_p000_schema_retry1',raw_response=self.store.get('response','m004_p000_schema_retry1')['data']['raw_text'],instruction=FEEDBACK)
  value=self._call_once(stage,NEW_PLAN_KEY,month,p)
  self.store.put('audit',key+'_response_origin',month,dict(final_response_id='response/'+NEW_PLAN_KEY,schema_reanswered=True))
  self.store.put('audit',key+'_extra_schema_authorization',month,dict(original_response_ids=['response/m004_p000','response/m004_p000_schema_retry1'],retry_response_id='response/'+NEW_PLAN_KEY,approval='User said 재개해 immediately after explanation of the two pending paths',maximum_extra_attempts=1))
  return value
 return ORIGINAL_CALL(self,stage,key,month,payload)

def install():
 base.install()
 if not any(x['provider_key']==NEW_UNKNOWN['provider_key']for x in recovery.UNKNOWN):recovery.UNKNOWN.append(NEW_UNKNOWN)
 recovery.MonthlyEngine._call=scoped_call

def pending():
 b=json.loads((LIVE/'budget_cny.json').read_text());a=json.loads((launch.PREP/'authorization.json').read_text());out=[]
 known={(x['request'])for x in recovery.UNKNOWN}|{NEW_UNKNOWN['request']}
 for d in (LIVE/'records_prompt_v53_full_memory').iterdir():
  ns=json.loads((d/'config/run.json').read_text())['namespace']
  for q in (d/'request').glob('*.json'):
   if (d/'response'/q.name).exists()or str(q.relative_to(LIVE))in known:continue
   req=json.loads(q.read_text());k=recovery.digest(dict(namespace=ns,request=req['data'],authorization=recovery.digest(a)))
   assert k not in b['requests'] and not list((LIVE/'provider_journal').glob('*/request/'+k+'.json')),'NEW_UNKNOWN_NOT_AUTHORIZED'
   out.append(dict(request=str(q.relative_to(LIVE)),provider_key=k,sha256=hashlib.sha256(q.read_bytes()).hexdigest()))
 return sorted(out,key=lambda x:x['request'])

def verify():
 launch.verify_preparation();install();proof=pending()
 originals={str(p.relative_to(LIVE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in (LIVE/'records_prompt_v53_full_memory').glob('*/execution/*.json')}
 rawhash={str(p.relative_to(LIVE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in (LIVE/'records_prompt_v53_full_memory').glob('*/response/*.json')}
 with tempfile.TemporaryDirectory()as td:
  root=Path(td);shutil.copytree(LIVE/'records_prompt_v53_full_memory',root/'records_prompt_v53_full_memory');ids={}
  for d in (root/'records_prompt_v53_full_memory').iterdir():
   j=json.loads((d/'config/run.json').read_text());ids[recovery.digest(j['namespace'])]=j['data']['model']
  paths=launch.run.build_paths(root,lambda ns:base.NoCall(ids[recovery.digest(ns)]));count=0
  for name,en,env in paths:
   for rec in en.store.list('execution'):
    m=rec['month'];state=env.initial_state()if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m);ex=rec['data'];z=env.preview(env.open_month(state,m,obs),obs,ex['requested_action']);assert z['action']==ex['action']and z['closing_state']==ex['closing_state']and z['calculation']['liquid_asset_identity_residual_krw']==0
    if en.store.get('event',f'm{m:03d}_complete') is not None:
     assert en.step(obs)['status']=='COMPLETE';count+=1
   if name=='main002_B':
    try:en.step(env.observe(en.store.get('state','m003_close')['data'],4))
    except Exception as exc:
     assert type(exc).__name__=='UnknownCallOutcome'
    old=en.store.get('request','m004_p000_schema_retry1')['data'];new=en.store.get('request',NEW_PLAN_KEY)['data'];old=json.loads(json.dumps(old));new=json.loads(json.dumps(new));old['context'].pop('format_feedback');new['context'].pop('format_feedback');assert old==new,'ECONOMIC_REQUEST_CHANGED'
   if name=='main004_C':
    try:en.step(env.observe(en.store.get('state','m001_close')['data'],2))
    except Exception as exc:assert type(exc).__name__=='UnknownCallOutcome'
    old=en.store.get('request','m002_a000')['data'];new=en.store.get('request','m002_a000_user_retry1')['data'];assert old==new
  cp=launch.run.checkpoint(paths);assert cp['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
  for p,h in originals.items():assert hashlib.sha256((root/p).read_bytes()).hexdigest()==h
  for p,h in rawhash.items():assert hashlib.sha256((root/p).read_bytes()).hexdigest()==h
 launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles_replayed=count,executions_identical=len(originals),raw_responses_preserved=len(rawhash),pending=proof,new_paid_calls=0,unknown_retry_same_input=True,extra_schema_only_feedback_changed=True,first_month_hash_unchanged=True,runtime_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
 print('PASS',count,'completed cycles; exact two retry scopes; raw/action preservation')

def execute():
 v=json.loads((OUT/'validation.json').read_text());a=json.loads((OUT/'authorization.json').read_text());assert a['unknown_provider_key']==NEW_UNKNOWN['provider_key']and a['extra_schema_path']=='main002_B:m004_p000'and a['attempts_each']==1
 assert v['runtime_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest();launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert pending()==v['pending']
   for row in v['pending']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dst=OUT/'epoch'/f.relative_to(LIVE);dst.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dst))
   for n in ['progress.json','summary.json','stopped.json']:shutil.copy2(LIVE/n,OUT/('before_'+n))
   launch.run.atomic(OUT/'applied.json',dict(unsent_archived=len(v['pending']),approved_retry_paths=['main004_C:m002_a000','main002_B:m004_p000'],originals_preserved=True))
 return launch.execute(4)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');p.add_argument('--execute',action='store_true');a=p.parse_args()
 if a.verify:verify()
 elif a.execute:print(execute(),flush=True)
