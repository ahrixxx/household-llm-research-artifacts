"""Network-disabled 50x4x24 synthetic integration, not behavioral evidence."""
import json,socket,threading,hashlib
from pathlib import Path
from copy import deepcopy
import phase2_main50_execution_20261130 as run
import phase2_main50_cognition_gate_20261130 as gate
from phase2_main50_freeze_20261130 import verify,OUT,ROOT
from test_phase2_v50_action_patch_20261124 import SameModel,no_network,hashes,calls
from phase2_integrated_v53.action_patch import baseline,materialize,encode_action

LIVE=OUT/'offline_full24';mutex=threading.Lock();checks=[];envs={}
class Model(SameModel):
 identity=dict(model='SYNTHETIC_MAIN50_NO_NETWORK',network=False,not_real_behavior=True)
 def __init__(self,ns):self.ns=ns;self.env=envs[ns['household'],ns['condition']];self.unknown=False;self.compact=True
 def generate(self,stage,request):
  if 'input_encoding' in request:raise AssertionError('compressed input')
  result=json.loads(super().generate(stage,request))
  if stage=='decide':
   b=baseline(request);a=materialize(result['action_selection'],b)
   state=next(r['data'] for r in request['context']['sources'] if r['id']==f"state/m{request['month']:03d}_open")
   pub=next(r['data']['observed'] for r in request['context']['sources'] if r['id']==f"event/m{request['month']:03d}_environment")
   raw=deepcopy(pub);raw.pop('available_income');raw.pop('income_basis')
   raw['income_krw']+=self.env.income_schedule()[request['month']-1]['payroll_already_deducted_krw']
   from phase2_final_insurance_adapter_20261111 import INCOME_BASIS
   ins=next(e for e in raw['events'] if e['id']=='mandatory_insurance')
   ins['facts']=dict(debt_monthly_krw=self.env.debt_for_month(request['month']),income_basis=INCOME_BASIS,insurance=self.env.insurance.get(self.env.record_id,request['month'],self.env.condition))
   # Exercise actual finance and CBDC fields only when the shared ledger accepts them.
   candidates=[];m=request['month']
   if m%4==1:
    t=deepcopy(a);t['deposit_delta_krw']=1000;candidates.append(t)
   if m%4==2:
    t=deepcopy(a);t['buy_units']=1;candidates.append(t)
   if m%4==3 and state['etf_units']:
    t=deepcopy(a);t['sell_units']=1;candidates.append(t)
   if m%4==0 and state['deposit_krw']>=1000:
    t=deepcopy(a);t['deposit_delta_krw']=-1000;candidates.append(t)
   if self.ns['condition'] in ('D0','D1'):
    t=deepcopy(a);t['consumption_krw']['food']=100;t['cbdc_use_krw']['food']=100;candidates.append(t)
   for t in candidates:
    if self.env.preview(state,raw,t)['valid']:a=t;break
   if not self.env.preview(state,raw,a)['valid']:
    from phase2_integrated_v53.contracts import zero_action
    a=zero_action()
   preview=self.env.preview(state,raw,a);assert preview['valid']
   result['action_selection']=encode_action(a,b);result['cashflow_check']=self.env.cashflow_truth(m,preview)
  return json.dumps(result,ensure_ascii=False)

def main():
 socket.socket=no_network;socket.create_connection=no_network
 assert not LIVE.exists(),'Keep prior evidence; select a separate test directory for reruns'
 before=hashes();verify()
 allenv=list(run.environments());assert len(allenv)==200
 for pid,c,pf,env in allenv:envs[pid,c]=env
 inputs=[]
 for pid in sorted({p for p,c,pf,e in allenv}):
  four=[r for r in allenv if r[0]==pid];assert [r[1]for r in four]==['B','C','D0','D1']
  assert all(r[2]==four[0][2] and r[3].initial_state()==four[0][3].initial_state() for r in four)
  e=four[0][3];assert len(e.ui)==len(e.pay)==24
  assert len(four[0][2]['observed']['members'])==e.h['adults']+e.h['minors']
  for _,c,pf,env in four:
   for m,row in enumerate(env.income_schedule(),1):
    assert row['net_household_income_krw']==e.income_schedule()[m-1]['net_household_income_krw']
    assert row['cash_basic_income_krw']==(env.pay[m-1] if c=='C' else 0)
    assert row['cbdc_grant_krw']==(env.pay[m-1] if c in ('D0','D1') else 0)
    assert env.market==e.market and env.insurance.get(env.record_id,m,c)==e.insurance.get(e.record_id,m,'B')
  inputs.append(dict(household=pid,conditions=4,months=24,profile_initial_assets_common=True,net_income_and_insurance_common=True))
 print('50 profiles/200 conditions/4800 schedules PASS',flush=True)
 paths=run.build_paths(LIVE,Model)
 seen=set()
 for name,en,env in paths:
  original=en.step
  def step(observed,original=original,en=en,env=env,name=name):
   result=original(observed);m=observed['month']
   if result['status']=='COMPLETE' and (name,m) not in seen:
    ex=en.store.get('execution',f'm{m:03d}')['data'];opened=en.store.get('state',f'm{m:03d}_open')['data']
    replay=env.preview(opened,observed,ex['requested_action'])
    assert all(replay[k]==ex[k] for k in replay)
    assert ex['calculation']['liquid_asset_identity_residual_krw']==0
    for rec in en.store.list('request'):
     if rec['month']!=m:continue
     sources=rec['data']['context']['sources']
     assert all(s['month']<=m and s['available_month']<=m for s in sources)
     for s in sources:
      if s['kind']=='plan':assert 'reason'in s['data']
    with mutex:
     seen.add((name,m));checks.append(dict(path=name,month=m,buy=ex['requested_action']['buy_units'],sell=ex['requested_action']['sell_units'],deposit=ex['requested_action']['deposit_delta_krw'],cbdc=sum(ex['requested_action']['cbdc_use_krw'].values())))
   return result
  en.step=step
 assert run.run_parallel(LIVE,paths,run.DispatchControl(),months=4)=='FINISHED'
 ev=gate.evidence(LIVE);assert ev['technical_pass'] and len(ev['rows'])==200
 assert not gate.continuation_approved(LIVE,ev)
 assert gate.execute(LIVE,Model,target=24)=='WAITING_COGNITION_REVIEW'
 count=len(calls)
 assert run.execute(LIVE,Model,months=4)=='WAITING_FIRST_MONTH_REVIEW'
 assert len(calls)==count
 # Stop before dispatch, then resume from the preserved four-month records.
 ctl=run.DispatchControl();ctl.fail()
 assert run.run_parallel(LIVE,paths,ctl,months=24)=='STOPPED';assert len(calls)==count
 assert run.run_parallel(LIVE,paths,run.DispatchControl(),months=24)=='FINISHED'
 assert len(checks)==len(seen)==4800
 count=len(calls)
 assert run.run_parallel(LIVE,paths,run.DispatchControl(),months=24)=='FINISHED'
 assert len(calls)==count
 assert hashes()==before;verify()
 result=dict(status='PASS_OFFLINE',households=50,paths=200,executions=4800,months=24,paid_calls=0,synthetic_generation_calls=count,
   ledger_replay_4800=True,all_cycles_complete=True,source_and_budget_preserved=True,first_month_gate_blocked=True,four_month_gate_blocked=True,
   stop_resume_pass=True,cache_extra_calls=0,temporal_source_checks=True,plan_reason_present=True,
   synthetic_action_coverage={k:sum(bool(r[k]) for r in checks)for k in ['buy','sell','deposit','cbdc']},real_llm_comprehension=False,
   new_cny_budget_connected=False,paid_execution_started=False)
 (OUT/'input_validation.json').write_text(json.dumps(inputs,indent=2)+'\n')
 (OUT/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
 (OUT/'offline_execution_checks.json').write_text(json.dumps(checks)+'\n')
 print(json.dumps(result),flush=True)
if __name__=='__main__':main()
