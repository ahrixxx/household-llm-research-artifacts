"""CPU-parallel offline harness. Production engine/decisions untouched; synthetic only."""
import json,socket,threading,multiprocessing,time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import test_phase2_main50_20261130 as fixture
from test_phase2_v50_action_patch_20261124 import calls,hashes,no_network
from phase2_main50_freeze_20261130 import verify,OUT
import phase2_main50_execution_20261130 as run
import phase2_main50_cognition_gate_20261130 as gate
LIVE=OUT/'offline_full24_v2';GROUPS={}

def worker(pid):
 paths=GROUPS[pid];rows=[];count=len(calls);replay_calls=0
 for m in range(1,25):
  for name,en,env in paths:
   prior=en.store.get('state','initial' if m==1 else f'm{m-1:03d}_close')['data']
   obs=env.observe(prior,m);assert en.step(obs)['status']=='COMPLETE'
   ex=en.store.get('execution',f'm{m:03d}')['data'];opened=en.store.get('state',f'm{m:03d}_open')['data']
   replay=env.preview(opened,obs,ex['requested_action']);assert all(replay[k]==ex[k] for k in replay)
   assert ex['calculation']['liquid_asset_identity_residual_krw']==0
   for file in (en.store.root/'request').glob(f'm{m:03d}*.json'):
    rec=en.store.get('request',file.stem)['data'];sources=rec['context']['sources']
    assert all(s['month']<=m and s['available_month']<=m for s in sources)
    assert all('reason'in s['data'] for s in sources if s['kind']=='plan')
    if m>1 and rec['stage']!='reflect':assert any(s['id']==f'execution/m{m-1:03d}' for s in sources)
    if m>3 and m%3==1 and rec['stage']!='reflect':assert any(s['id']==f'interpretation/m{m-1:03d}_reflection' for s in sources)
   a=ex['requested_action'];rows.append(dict(path=name,month=m,buy=a['buy_units'],sell=a['sell_units'],deposit=a['deposit_delta_krw'],cbdc=sum(a['cbdc_use_krw'].values())))
  if m==4:
   # Recreate engines at the exact same records, then replay completed month4.
   restarted=[];before=len(calls)
   for name,en,env in paths:
    ns=en.store.namespace
    fresh=run.MonthlyEngine(LIVE/'records_prompt_v53_full_memory',ns,en.store.get('profile','fixed')['data'],env.initial_state(),run.EngineConfig.study(24),env,fixture.Model(ns))
    assert fresh.step(env.observe(fresh.store.get('state','m003_close')['data'],4))['status']=='COMPLETE'
    restarted.append((name,fresh,env))
   assert len(calls)==before;paths=restarted
 for name,en,env in paths:
  before=len(calls)
  assert en.step(env.observe(en.store.get('state','m023_close')['data'],24))['status']=='COMPLETE'
  assert len(calls)==before
  assert len(en.store.list('execution'))==24 and sum(r['id'].endswith('_complete') for r in en.store.list('event'))==24
 report=dict(household=pid,executions=96,calls=len(calls)-count,rows=rows,recreated_engines_after4=True,cache_extra_calls=0)
 run.atomic(OUT/'worker_checks'/f'{pid}.json',report)
 return report

def main():
 socket.socket=no_network;socket.create_connection=no_network
 assert not LIVE.exists(),'preserve previous run; use a new namespace'
 before=hashes();verify();envs=list(run.environments())
 fixture.envs.update({(p,c):e for p,c,pf,e in envs})
 paths=run.build_paths(LIVE,fixture.Model)
 for x in paths:GROUPS.setdefault(x[1].store.namespace['household'],[]).append(x)
 assert len(GROUPS)==50 and len(paths)==200
 inputs=[]
 for pid,items in GROUPS.items():
  profiles=[en.store.get('profile','fixed')['data'] for n,en,e in items]
  assert all(p==profiles[0] for p in profiles)
  ref=items[0][2]
  for n,en,e in items:
   assert e.initial_state()==ref.initial_state() and e.market==ref.market
   assert len(profiles[0]['observed']['members'])==e.h['adults']+e.h['minors']
   for month in range(1,25):
    row=e.income_schedule()[month-1];base=ref.income_schedule()[month-1]
    assert row['net_household_income_krw']==base['net_household_income_krw']
    assert e.insurance.get(e.record_id,month,e.condition)==ref.insurance.get(ref.record_id,month,'B')
    assert row['cash_basic_income_krw']==(e.pay[month-1] if e.condition=='C' else 0)
    assert row['cbdc_grant_krw']==(e.pay[month-1] if e.condition in ['D0','D1'] else 0)
  inputs.append(dict(household=pid,conditions=4,months=24,shared_profile_initial_market_income_insurance=True))
 run.atomic(OUT/'input_validation.json',inputs)
 reports=[]
 with ProcessPoolExecutor(max_workers=8,mp_context=multiprocessing.get_context('fork')) as pool:
  futures={pool.submit(worker,pid):pid for pid in GROUPS}
  for f in as_completed(futures):
   report=f.result();reports.append(report)
   run.atomic(OUT/'offline_progress.json',dict(status='RUNNING',completed_households=len(reports),completed_path_months=96*len(reports),target=4800,paid_calls=0))
   print('completed households',len(reports),'/50',flush=True)
 ev=gate.evidence(LIVE);assert ev['technical_pass'] and len(ev['rows'])==200
 assert not gate.continuation_approved(LIVE,ev)
 assert gate.execute(LIVE,fixture.Model,target=24)=='WAITING_COGNITION_REVIEW'
 count=len(calls)
 assert run.execute(LIVE,fixture.Model,months=4)=='WAITING_FIRST_MONTH_REVIEW';assert len(calls)==count
 ctl=run.DispatchControl();ctl.fail()
 assert run.run_parallel(LIVE,paths,ctl,months=24)=='STOPPED';assert len(calls)==count
 assert run.run_parallel(LIVE,paths,run.DispatchControl(),months=24)=='FINISHED';assert len(calls)==count
 assert hashes()==before;verify()
 rows=[r for rep in reports for r in rep['rows']];assert len(rows)==4800
 result=dict(status='PASS_OFFLINE',households=50,paths=200,executions=4800,months=24,paid_calls=0,
   synthetic_generation_calls=sum(r['calls']for r in reports),ledger_replay_4800=True,all_cycles_complete=True,
   source_and_budget_preserved=True,first_month_gate_blocked=True,four_month_gate_blocked=True,
   recreated_engine_resume_after4=True,dispatch_stop_and_resume=True,cache_extra_calls=0,
   temporal_sources=True,plan_reason_preserved=True,quarter_reflection_to_next_month=True,
   synthetic_action_coverage={k:sum(bool(r[k])for r in rows)for k in ['buy','sell','deposit','cbdc']},
   real_llm_comprehension=False,new_cny_budget_connected=False,paid_execution_started=False)
 run.atomic(OUT/'validation.json',result);run.atomic(OUT/'offline_progress.json',dict(status='FINISHED',completed_path_months=4800,paid_calls=0))
 print(json.dumps(result),flush=True)
if __name__=='__main__':main()
