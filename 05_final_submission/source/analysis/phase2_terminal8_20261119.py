"""Eight-household terminal validation only; no population or provider interface."""
import json,math,hashlib
from copy import deepcopy
from pathlib import Path
import numpy as np
from scipy.optimize import minimize,LinearConstraint,Bounds,lsq_linear
from phase2_v24_mandatory_payment_20261119 import environments,ROOT
from phase2_integrated_v24.contracts import zero_action
from phase2_integrated_v24.late_costs import fee_totals
from phase2_rational_simple.terminal_value_v1 import TerminalValue,stationary_crra,R,DELTA
from phase2_rational_simple.optimizer_ledger_terminal_v1 import OptimizerLedger
from phase2_rational_simple.model import solve as finite_solve
from phase2_rational_simple.allocation_v23 import build_action
from phase2_rational_simple.allocation_policy_v24 import approved_reference

OUT=ROOT/'outputs/phase2_terminal8_20261119'

def flows(e):
    y=[];rent=[];template=e.initial_state()
    for m in range(1,25):
        template.update(month_completed=m-1,late_cost_accrued_through_month=m-1)
        ob=e.observe(template,m);i=e.insurance.get(e.record_id,m,e.condition)
        y.append(ob['income_krw']+ob['cash_transfer_krw']-i['total_insurance_cash_outflow_krw']-e.debt_for_month(m))
        rent.append(e.insurance.rent_claim(e.record_id,m))
    return np.array(y)/10000,np.array(rent)/10000

def solve24(e,terminal):
    y,rent=flows(e);a=(e.initial_state()['cash_krw']+e.initial_state()['deposit_krw'])/10000
    price=np.array([1.]*12+[114.18/111.59]*12)
    baseline=finite_solve(y,price,rent,a)
    if baseline['status']!='SOLVED':return dict(status=baseline['status'],baseline=baseline)
    if not terminal:return dict(status='SOLVED',consumption_krw=(np.array(baseline['consumption'])*10000).tolist(),solver='finite_CRRA_block_pooling',baseline=baseline)
    tv=TerminalValue(e)
    if tv.net<=0 or tv.net<tv.rent:
        return dict(status='NONFINITE_OR_UNSUPPORTED_FUTURE',baseline=baseline)
    t=np.arange(24);disc=R**(-t);L=np.tril(np.ones((24,24)))*disc
    budget=a+np.cumsum(y*disc);start=np.array(baseline['consumption'])
    scale=float(np.median(start));b=budget/scale;floor=rent/scale
    terminal_coeff=R**24*disc
    def objective(x):
        if np.any(x<=0):return float('inf')
        aa=R**24*(budget[-1]-np.dot(disc,x*scale))*10000
        v=stationary_crra(max(0,aa),tv.net)
        return float(np.sum(DELTA**t*price/x)-DELTA**24*v['value']*scale)
    def gradient(x):
        if np.any(x<=0):return np.zeros(24)
        aa=R**24*(budget[-1]-np.dot(disc,x*scale))*10000
        v=stationary_crra(max(0,aa),tv.net)
        return -DELTA**t*price/x**2+DELTA**24*v['marginal_value']*10000*scale**2*terminal_coeff
    runs=[]
    for initial in [start/scale,np.maximum(rent,np.minimum(start,np.maximum(y,rent)))/scale]:
        res=minimize(objective,initial,jac=gradient,method='SLSQP',bounds=Bounds(floor,np.full(24,np.inf)),
                     constraints=[LinearConstraint(L,np.full(24,-np.inf),b)],options=dict(ftol=1e-11,maxiter=1000))
        feasible=float(np.min(b-L@res.x))>=-1e-7 and float(np.min(res.x-floor))>=-1e-7
        runs.append(dict(success=bool(res.success),message=str(res.message),feasible=feasible,
                         objective=float(res.fun),x=res.x.tolist(),iterations=int(res.nit)))
    valid=[r for r in runs if r['success'] and r['feasible']]
    if not valid:return dict(status='SOLVER_NOT_VERIFIED',runs=runs)
    best=min(valid,key=lambda r:r['objective']);x=np.array(best['x']);grad=gradient(x)
    columns=[L[i] for i in range(24) if b[i]-L[i]@x<1e-6]
    columns += [-np.eye(24)[i] for i in range(24) if x[i]-floor[i]<1e-6]
    if columns:
        A=np.array(columns).T;mult=lsq_linear(A,-grad,bounds=(0,np.inf),tol=1e-12)
        residual=float(np.max(np.abs(grad+A@mult.x)))
    else:residual=float(np.max(np.abs(grad)))
    return dict(status='SOLVED' if residual<1e-5 else 'KKT_REVIEW_REQUIRED',
                consumption_krw=(x*scale*10000).tolist(),runs=runs,kkt_residual=residual,
                objective_spread=max(r['objective'] for r in valid)-min(r['objective'] for r in valid),
                solver='24_month_convex_full_payment_subproblem_with_stationary_terminal',
                common_ledger_feasibility_pending=True,global_v24_optimality_claimed=False)


def reference(e):
    # Same approved nonrent composition adapter; this is not a preference fit.
    return approved_reference(e.h['past_spending']['consumption_krw'],e.insurance.rent_claim(e.record_id,1))


def replay(e,totals=None):
    ev=OptimizerLedger(e);s=e.initial_state();records=[];actions=[];adjustments=[]
    ref=reference(e)
    for m in range(1,25):
        ob=e.observe(s,m);op=e.open_month(s,m,ob)
        if totals is None:
            # Explicit diagnostic path only when objective is nonfinite/not solved.
            # Spend no discretionary amount; actual mandatory rent remains consumption.
            ac=zero_action()
        else:
            ins=e.insurance.get(e.record_id,m,e.condition)
            direct=ins['pension_direct_krw']+ins['health_direct_krw']+e.debt_for_month(m)
            rent=e.insurance.rent_claim(e.record_id,m)
            budget=op['cash_krw']+op['deposit_krw']-direct
            desired=math.floor(totals[m-1]+1e-7);total=min(desired,budget)
            if desired-total>50 or total<rent:raise AssertionError('Not a KRW-only rounding adjustment')
            adjustments.append(desired-total)
            remaining=op['cash_krw']+op['deposit_krw']-direct-total
            ac=build_action(total,rent,ref,deposit_delta=remaining-op['deposit_krw'])
        row=ev.evaluate(s,m,ac);out=row['settlement']
        assert out['valid'],(m,out['violations'])
        assert out['calculation']['liquid_asset_identity_residual_krw']==0
        records.append(row);actions.append(ac);s=out['closing_state']
    scored=ev.evaluate_plan(e.initial_state(),actions,terminal_value=TerminalValue(e))
    assert scored['records']==records
    return dict(records=records,actions=actions,scored={k:v for k,v in scored.items() if k!='records'},rounding_adjustments_krw=adjustments,
                diagnostic_only=totals is None)


def metrics(run):
    rr=run['records'];c=[x['settlement']['calculation']['consumption_total_krw'] for x in rr]
    s=rr[-1]['settlement']['closing_state'];arrears=sum(s['arrears_krw'].values())+s['rent_arrears_krw']+sum(fee_totals(s['arrears_cost_lots']).values())
    return dict(consumption24_krw=sum(c),monthly_consumption_krw=c,
                last_change_percent=(100*(c[-1]/c[-2]-1) if c[-2] else None),
                last_vs_previous3_percent=(100*(c[-1]/np.mean(c[20:23])-1) if np.mean(c[20:23]) else None),
                assets24_krw=s['cash_krw']+s['deposit_krw'],arrears24_krw=arrears,
                completed_months=len(rr),terminal_status=run['scored']['terminal_evaluation']['status'],
                diagnostic_only=run['diagnostic_only'])


def preserved():
    roots=['analysis/phase2_integrated_v24','outputs/phase2_mini8_live_20261112/records_parallel_v5','outputs/phase2_adaptive_new4_20261119']
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for root in roots for p in (ROOT/root).rglob('*') if p.is_file() and '__pycache__' not in str(p)}


def main():
    if OUT.exists():raise SystemExit('Output exists; retain prior evidence, choose a new audit version')
    OUT.mkdir();before=preserved();rows=[]
    for pid,condition,profile,e in environments():
        if condition not in ('B','C'):continue
        none=solve24(e,False);full=solve24(e,True)
        baseline=replay(e,none.get('consumption_krw'))
        treatment=replay(e,full.get('consumption_krw'))
        row=dict(household=pid,condition=condition,baseline_solver=none['status'],terminal_solver=full['status'],
                 without_terminal=metrics(baseline),with_terminal=metrics(treatment))
        payload=dict(summary=row,baseline_solver=none,terminal_solver=full,baseline=baseline,treatment=treatment)
        (OUT/f'{pid}_{condition}_private.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False))
        rows.append(row);print(pid,condition,full['status'],row['with_terminal']['terminal_status'],flush=True)
    assert preserved()==before
    (OUT/'preserved_hashes.json').write_text(json.dumps(before))
    (OUT/'summary_private.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
    print('DONE',len(rows),flush=True)
if __name__=='__main__':main()
