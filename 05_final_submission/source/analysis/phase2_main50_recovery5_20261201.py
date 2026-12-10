"""Exact saved first-plan envelope repair; never combine different model choices."""
import json,hashlib,shutil,tempfile,argparse
from pathlib import Path
import phase2_main50_recovery4_20261201 as prior
import phase2_integrated_v53.engine as engine
from phase2_integrated_v53.store import digest,clone
from phase2_integrated_v53.contracts import validate
from phase2_integrated_v53.response_format import decode_response
launch=prior.launch;LIVE=prior.LIVE;OUT=LIVE/'recovery5_20261201'
NS=dict(household='main009',condition='B',repeat=0);KEY='m003_p000'
FOLDER=LIVE/'records_prompt_v53_full_memory'/digest(NS)
RAW=json.loads((FOLDER/'response'/f'{KEY}.json').read_text())['data']['raw_text']
PARSED,_=decode_response(RAW,'plan',3);EXPECTED=digest(PARSED)
ORIGINAL_NORMALIZE=engine.normalize

def normalize(stage,value,month,**kw):
 if stage=='plan'and month==3 and kw.get('namespace')==NS and kw.get('response_key')==KEY and digest(value)==EXPECTED:
  clean=clone(value);assert clean.pop('type')=='plan'
  result,audit=ORIGINAL_NORMALIZE(stage,clean,month,**kw)
  assert result['schedule']==value['schedule']and result['alternative_action']==value['alternative_action']and result['reason']==value['reason']and result['claims']==value['claims']
  validate(stage,result,month,kw['horizon_end'])
  audit=dict(audit,exact_saved_response_recovery=dict(raw_parsed_sha256=EXPECTED,separated_metadata={'type':'plan'},action_values_unchanged=True))
  return result,audit
 return ORIGINAL_NORMALIZE(stage,value,month,**kw)

def scoped_call(self,stage,key,month,payload):
 if self.store.namespace==NS and stage=='plan'and key==KEY and month==3:
  result=self._call_once(stage,key,month,payload)
  self.store.put('audit',key+'_response_origin',month,dict(final_response_id='response/'+key,schema_reanswered=False))
  self.store.put('audit',key+'_saved_response_recovery',month,dict(used_response_id='response/'+key,unused_response_id='response/'+key+'_schema_retry1',reason='Original first response fully valid after separating exact redundant type=plan envelope. Preserve complete first decision; do not merge or infer missing alternative in later invalid retry.',parsed_sha256=EXPECTED))
  return result
 return prior.scoped_call(self,stage,key,month,payload)

def install():
 prior.install();engine.normalize=normalize;engine.MonthlyEngine._call=scoped_call

def verify():
 launch.verify_preparation();install();proof=prior.pending();assert len(proof)==3
 original={str(p.relative_to(LIVE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in (LIVE/'records_prompt_v53_full_memory').glob('*/execution/*.json')}
 rawhash={str(p.relative_to(LIVE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in (LIVE/'records_prompt_v53_full_memory').glob('*/response/*.json')}
 result,_=normalize('plan',PARSED,3,namespace=NS,response_key=KEY,horizon_end=5)
 assert result['schedule']==PARSED['schedule']and result['alternative_action']==PARSED['alternative_action']
 bad=clone(PARSED);bad['type']='decide'
 try:normalize('plan',bad,3,namespace=NS,response_key=KEY,horizon_end=5)
 except ValueError:pass
 else:raise AssertionError('CONFLICTING_TYPE_ACCEPTED')
 with tempfile.TemporaryDirectory()as td:
  root=Path(td);shutil.copytree(LIVE/'records_prompt_v53_full_memory',root/'records_prompt_v53_full_memory');ids={}
  for d in (root/'records_prompt_v53_full_memory').iterdir():
   j=json.loads((d/'config/run.json').read_text());ids[digest(j['namespace'])]=j['data']['model']
  paths=launch.run.build_paths(root,lambda ns:prior.base.NoCall(ids[digest(ns)]));count=0
  for name,en,env in paths:
   for rec in en.store.list('execution'):
    m=rec['month'];state=env.initial_state()if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m);ex=rec['data'];z=env.preview(env.open_month(state,m,obs),obs,ex['requested_action']);assert z['action']==ex['action']and z['closing_state']==ex['closing_state']and z['calculation']['liquid_asset_identity_residual_krw']==0
    if en.store.get('event',f'm{m:03d}_complete')is not None:assert en.step(obs)['status']=='COMPLETE';count+=1
   if name=='main009_B':
    try:en.step(env.observe(en.store.get('state','m002_close')['data'],3))
    except engine.UnknownCallOutcome as exc:assert 'm003_a000' in str(exc)
    pl=en.store.get('plan',KEY)['data'];assert pl==result
  cp=launch.run.checkpoint(paths);assert cp['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
  for p,h in original.items():assert hashlib.sha256((root/p).read_bytes()).hexdigest()==h
  for p,h in rawhash.items():assert hashlib.sha256((root/p).read_bytes()).hexdigest()==h
 launch.run.atomic(OUT/'preservation.json',rawhash)
 launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cycles_replayed=count,executions_identical=len(original),raw_responses_preserved=len(rawhash),pending=proof,new_paid_calls=0,original_plan_lossless_recovery=True,conflicting_type_rejected=True,first_month_hash_unchanged=True,runtime_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
 print('PASS',count,'cycles; exact first-plan recovery, values preserved, no new call')

def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE'and v['runtime_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest();launch.verify_preparation();install()
 with launch.run.run_lock(LIVE):
  if not (OUT/'applied.json').exists():
   assert prior.pending()==v['pending']
   for row in v['pending']:
    q=LIVE/row['request']
    for f in [q,q.parent.parent/'failure'/q.name]:
     if f.exists():
      dst=OUT/'epoch'/f.relative_to(LIVE);dst.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dst))
   for n in ['progress.json','summary.json','stopped.json']:shutil.copy2(LIVE/n,OUT/('before_'+n))
   launch.run.atomic(OUT/'applied.json',dict(unsent_archived=3,repair='exact first-response type metadata separated',original_and_retry_responses_preserved=True))
 return launch.execute(4)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');p.add_argument('--execute',action='store_true');a=p.parse_args()
 if a.verify:verify()
 elif a.execute:print(execute(),flush=True)
