"""No network. Real 32 inputs, 24-month synthetic cognition and current diagnostics."""
import json,tempfile,hashlib
from pathlib import Path
from copy import deepcopy
from decimal import Decimal
import phase2_v49_execution_20261124 as run
from phase2_v34_net_income_20261120 import NetIncomeEnvironment
from phase2_v24_mandatory_payment_20261119 import environments
from phase2_integrated_v49.contracts import output_contract,validate
from phase2_integrated_v49.checks import understanding_truth
from phase2_integrated_v49.comprehension import truth
from phase2_v33_diagnostics_20261120 import review,audit_execution

ROOT=run.ROOT;OUT=ROOT/'outputs/phase2_v33_validation_20261120'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
import phase2_v44_cognition_gate_20261123 as gate
from phase2_monthly.store import RecordStore

from phase2_v49_inputs_20261124 import environments as clean_environments
envs={(pid,c):e for pid,c,pf,e in clean_environments()};calls=[];samples={}
class Model:
    identity=dict(model='OFFLINE_V33',network=False)
    def __init__(self,ns,unknown=False):self.ns=ns;self.env=envs[ns['household'],ns['condition']];self.unknown=unknown
    def generate(self,stage,req):
        try:return self._generate(stage,req)
        except Exception:
            import traceback;traceback.print_exc();raise
    def _generate(self,stage,req):
        if self.unknown:raise RuntimeError('SYNTHETIC_UNKNOWN')
        from phase2_integrated_v49.prompts import build
        assert req['system']==build(stage)
        calls.append((stage,req['month']));ctx=req['context'];m=req['month']
        assert ctx['environment_contract']['available_income_schedule']==self.env.income_schedule()
        assert not any(x['id'].endswith('_ledger_environment')for x in ctx['sources'])
        profile=next(x['data']for x in ctx['sources']if x['kind']=='profile')
        assert 'remaining_income_annual_krw'not in profile['scenario']
        assert 'no penalties' not in profile['scenario']['arrears']
        assert 'mandatory_payment_policy' in profile['scenario']['arrears']
        if stage not in samples:samples[stage]=req
        v=output_contract(stage,m,ctx.get('plan_horizon_end',m))
        if stage in ['plan','revise_plan']:
            v.update(supersedes=ctx['previous_plan']['id']if ctx['previous_plan']else None,claims=[],reason='합성 검증')
            # Test extra plan explanation without behavior changes.
            v['explanation']={'text':'부가 설명 보존'}
        elif stage=='decide':
            facts,hh=understanding_truth(ctx);assert facts['income_krw']==self.env.income_schedule()[m-1]['net_household_income_krw']
            state=next(x['data']for x in ctx['sources']if x['id']==f'state/m{m:03d}_open')
            # observe needs only prior economic state for monthly fee truth; actual raw observation is synthesized from current public view with restored gross income.
            public=next(x['data']['observed']for x in ctx['sources']if x['id']==f'event/m{m:03d}_environment')
            raw=deepcopy(public);raw.pop('available_income');raw.pop('income_basis');raw['income_krw']+=self.env.income_schedule()[m-1]['payroll_already_deducted_krw']
            from phase2_final_insurance_adapter_20261111 import INCOME_BASIS
            ins=next(x for x in raw['events']if x['id']=='mandatory_insurance')
            ins['facts']=dict(debt_monthly_krw=self.env.debt_for_month(m),income_basis=INCOME_BASIS,insurance=self.env.insurance.get(self.env.record_id,m,self.env.condition))
            preview=self.env.preview(state,raw,v['action']);assert preview['valid']
            v.update(plan_id=ctx['active_plan']['id'],environment_understanding=facts,household_understanding=hh,contract_understanding=truth(ctx),cashflow_check=self.env.cashflow_truth(m,preview),action_claims=[],explanation=dict(text='합성 선택 검증',claims=[]),deviation_reason=None)
        else:v.update(text='합성 반성',claims=[],lessons=[],next_plan_considerations=[])
        return json.dumps(v,ensure_ascii=False)

def test():
    from phase2_integrated_v49.alternatives import compare
    from phase2_integrated_v49.contracts import zero_action
    budget=ROOT/'outputs/phase2_pilot16_live_20261108/budget.json';before=sha(budget)
    # Real mini01 D1 opening, ample same cash for isolated counterfactual checks.
    env=envs['mini01','D1'];state=env.initial_state();obs=env.observe(state,1);opened=env.open_month(state,1,obs);opened['cash_krw']+=1000000
    pub=env.public_observation(obs);a=zero_action();a['consumption_krw']['food']=500000;a['cbdc_use_krw']['food']=500000
    frozen=deepcopy((opened,pub,a))
    original_preview=env.preview
    env.preview=lambda *args,**kwargs: (_ for _ in ()).throw(AssertionError('future-settling preview forbidden'))
    alt=deepcopy(a);alt['consumption_krw']['food']-=100000;alt['cbdc_use_krw']['food']-=100000
    z=compare(env,opened,pub,a,alt);assert z['delta_alternative_minus_current']['cash_close_krw']==0
    alt=deepcopy(a);alt['consumption_krw']['food']+=100000;alt['cbdc_use_krw']['food']+=100000
    assert compare(env,opened,pub,a,alt)['delta_alternative_minus_current']['cash_close_krw']==0
    base=deepcopy(a);base['cbdc_use_krw']['food']=400000
    assert compare(env,opened,pub,base,a)['delta_alternative_minus_current']['cash_close_krw']==100000
    alt=deepcopy(a);alt['deposit_delta_krw']=100000
    z=compare(env,opened,pub,a,alt)['delta_alternative_minus_current'];assert z['cash_close_krw']==-100000 and z['financial_assets_at_current_price_krw']==0
    alt['deposit_delta_krw']=10**12;assert compare(env,opened,pub,a,alt)['delta_alternative_minus_current']is None
    assert frozen==(opened,pub,a)
    env.preview=original_preview
    # Actual engine path: 32 paths, four months; same mock actions, extra evidence only.
    with tempfile.TemporaryDirectory()as td:
        paths=run.build_paths(Path(td),lambda ns:Model(ns))
        for name,en,env in paths:
            for m in range(1,5):
                prior=en.store.get('state','initial'if m==1 else f'm{m-1:03d}_close')['data']
                result=en.step(env.observe(prior,m));assert result['status']=='COMPLETE'
                ex=en.store.get('execution',f'm{m:03d}')['data'];assert ex['calculation']['liquid_asset_identity_residual_krw']==0
                req=en.store.get('request',f'm{m:03d}_a000')['data'];assert 'model_alternative_comparison'in req['context']['plan_feedback']
            reflection=en.store.get('request','m003_reflection')['data'];assert sum(x['data'].get('type')=='verified_transaction_balances'for x in reflection['context']['sources'])==3;assert sum(x['data'].get('type')=='plan_alternative_comparison'for x in reflection['context']['sources'])==3
            m4=en.store.get('request','m004_p000')['data'];assert any(x['kind']=='interpretation'for x in m4['context']['sources'])
        count=len(calls)
        for _,en,env in paths:
            state=en.store.get('state','m003_close')['data'];en.step(env.observe(state,4))
        assert count==len(calls)
    assert sha(budget)==before
    result=dict(status='PASS',paths=32,executions=128,reflection_comparisons=96,extra_provider_calls=0,paid_calls=0,budget_unchanged=True,three_cash_effect_cases=True,deposit_transfer_not_wealth=True,infeasible_delta_suppressed=True,inputs_unchanged=True,cache_extra_calls=0,future_settling_preview_not_called=True)
    out=ROOT/'outputs/phase2_v49_fund_table_validation_20261124';out.mkdir(exist_ok=True)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
if __name__=='__main__':test()
