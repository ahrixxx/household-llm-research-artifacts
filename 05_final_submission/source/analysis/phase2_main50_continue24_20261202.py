"""Explicit user acceptance of documented limitations; no false semantic PASS."""
import json,hashlib,shutil,tempfile,argparse,fcntl
from pathlib import Path
from decimal import Decimal
import phase2_main50_recovery20_20261202 as prior
launch=prior.launch;LIVE=prior.LIVE;OUT=LIVE/'continue24_20261202'
from phase2_integrated_v53.store import digest
ORIGINAL_APPROVAL=launch.gate.continuation_approved
REVIEW_FILES=['research/phase2_main50_semantic_audit_20261202.md','research/phase2_main027_d0_probe_results_20261202.md']
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def accepted(root,ev):
 if Path(root).resolve()!=LIVE.resolve():return ORIGINAL_APPROVAL(root,ev)
 p=OUT/'user_accepted_limitations.json'
 if not p.exists():return ORIGINAL_APPROVAL(root,ev)
 a=json.loads(p.read_text())
 return bool(a.get('decision')=='CONTINUE_ORIGINAL_WITH_DISCLOSED_LIMITATIONS'and a.get('user_approval')=='응 일단 돌려'and a.get('months')==[5,24]and a.get('paths')==200 and a.get('audit_sha256')==ev['audit_sha256']and ev['technical_pass']and a.get('probe_injected')is False and a.get('core_changed')is False and a.get('known_material_risk')=='main027_D0_memory_and_cbdc_reasoning'and all(sha(launch.ROOT/p)==h for p,h in a['review_sha256'].items()))
def verify():
 OUT.mkdir(exist_ok=True);launch.verify_preparation();prior.install();assert prior.prior.pending()==[]
 with launch.run.run_lock(LIVE):
  p=json.loads((LIVE/'progress.json').read_text());assert len(p['paths'])==200 and all(x['completed_cycles']==4 and x['completed_months']==4 for x in p['paths'])and not p['blocked']
  original={str(p.relative_to(LIVE)):sha(p)for p in (LIVE/'records_prompt_v53_full_memory').rglob('*.json')}
  ev=launch.gate.evidence(LIVE);assert ev['technical_pass']and ev['complete_boundary4']
  with tempfile.TemporaryDirectory()as td:
   root=Path(td);shutil.copytree(LIVE/'records_prompt_v53_full_memory',root/'records_prompt_v53_full_memory');ids={}
   for d in (root/'records_prompt_v53_full_memory').iterdir():
    j=json.loads((d/'config/run.json').read_text());ids[digest(j['namespace'])]=j['data']['model']
   paths=launch.run.build_paths(root,lambda ns:prior.base.NoCall(ids[digest(ns)]));count=0
   for name,en,env in paths:
    for m in range(1,5):
     state=env.initial_state()if m==1 else en.store.get('state',f'm{m-1:03d}_close')['data'];obs=env.observe(state,m);ex=en.store.get('execution',f'm{m:03d}')['data'];v=env.preview(env.open_month(state,m,obs),obs,ex['requested_action']);assert v['action']==ex['action']and v['closing_state']==ex['closing_state']and v['calculation']['liquid_asset_identity_residual_krw']==0;assert en.step(obs)['status']=='COMPLETE';count+=1
   assert count==800
   for p,h in original.items():assert sha(root/p)==h
   assert launch.run.checkpoint(paths)['audit_sha256']==json.loads((LIVE/'first_month_review.json').read_text())['audit_sha256']
  for p,h in original.items():assert sha(LIVE/p)==h
  budget=launch.Budget(LIVE/'budget_cny.json','2500').snapshot();remaining=launch.remaining_cost();assert remaining<Decimal('2500')-Decimal(budget['total_cny'])and not budget['halted']
  acceptance=dict(decision='CONTINUE_ORIGINAL_WITH_DISCLOSED_LIMITATIONS',user_approval='응 일단 돌려',approval_context='기존버전·기억유지 5~24개월,27D0별도검증응답미주입,전체50및27가구4조건제외49민감도',months=[5,24],paths=200,audit_sha256=ev['audit_sha256'],known_material_risk='main027_D0_memory_and_cbdc_reasoning',semantic_all_pass_claimed=False,probe_injected=False,core_changed=False,review_sha256={p:sha(launch.ROOT/p)for p in REVIEW_FILES},retry_unknown_authorization=False)
  launch.run.atomic(OUT/'user_accepted_limitations.json',acceptance);assert accepted(LIVE,ev);bad=dict(ev,audit_sha256='tampered');assert not accepted(LIVE,bad)
  launch.run.atomic(OUT/'preservation.json',original);launch.run.atomic(OUT/'validation.json',dict(status='PASS_OFFLINE',cached_cycles=800,source_bytes_preserved=True,independent_ledger=True,first_month_hash=True,acceptance_hash_bound=True,budget=budget,remaining_plus50_cny=str(remaining),runtime_sha256=sha(__file__),paid_calls=0))
 print('PASS 800 cached cycles, original bytes, ledger, explicit limitation acceptance, budget',flush=True)
def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE'and v['runtime_sha256']==sha(__file__)
 prior.install();assert prior.prior.pending()==[];launch.gate.continuation_approved=accepted
 return launch.execute(24)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');p.add_argument('--execute',action='store_true');a=p.parse_args()
 if a.verify:verify()
 elif a.execute:print(execute(),flush=True)
