"""Recover ONLY two KKT-held households. Frozen model and acceptance threshold unchanged."""
import json
import hashlib
import math
from pathlib import Path
import numpy as np
from scipy.optimize import brentq,minimize,LinearConstraint,Bounds,lsq_linear
from phase2_benchmark590_runner_20261119 import ROOT,Worker,digest,atomic,locked
from phase2_benchmark590_population_20261119 import OUT as RUN,checked_source
from phase2_terminal8_20261119 import flows
from phase2_rational_simple.model import solve as finite_solve
from phase2_rational_simple.terminal_value_v1 import TerminalValue,stationary_crra,R,DELTA,G

OUT=ROOT/'outputs/phase2_benchmark590_recovery2_20261119'
FAILURES=ROOT/'outputs/phase2_benchmark590_population_results_20261119/failures_private.json'

def frozen_hashes():
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in RUN.rglob('*') if p.is_file()}


def problem(e):
    y,rent=flows(e);a=(e.initial_state()['cash_krw']+e.initial_state()['deposit_krw'])/10000
    price=np.array([1.]*12+[114.18/111.59]*12);base=finite_solve(y,price,rent,a)
    assert base['status']=='SOLVED'
    scale=float(np.median(base['consumption']));t=np.arange(24);disc=R**(-t)
    L=np.tril(np.ones((24,24)))*disc;budget=a+np.cumsum(y*disc);b=budget/scale;floor=rent/scale
    tv=TerminalValue(e)
    def value(x):
        assets=R**24*(budget[-1]-np.dot(disc,x*scale))*10000
        return stationary_crra(max(0,assets),tv.net)
    def objective(x):return float(np.sum(DELTA**t*price/x)-DELTA**24*value(x)['value']*scale)
    def gradient(x):return -DELTA**t*price/x**2+DELTA**24*value(x)['marginal_value']*10000*scale**2*R**24*disc
    def diagnostic(x):
        columns=[L[i] for i in range(24) if b[i]-L[i]@x<1e-6]
        columns += [-np.eye(24)[i] for i in range(24) if x[i]-floor[i]<1e-6]
        grad=gradient(x)
        if columns:
            A=np.array(columns).T;mult=lsq_linear(A,-grad,bounds=(0,np.inf),tol=1e-12)
            residual=float(np.max(np.abs(grad+A@mult.x)))
        else:residual=float(np.max(np.abs(grad)))
        return dict(kkt_residual=residual,active_constraints=len(columns),objective=objective(x),
                    min_budget_slack=float(np.min(b-L@x)),min_rent_slack=float(np.min(x-floor)))
    return scale,price,L,b,floor,objective,gradient,diagnostic


def main():
    if OUT.exists():raise ValueError('Preserve recovery evidence; select another version')
    with locked(RUN):
        before=frozen_hashes();manifest=json.loads((RUN/'manifest_private.json').read_text())
        for name,h in manifest['sources'].items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h
        held=json.loads(FAILURES.read_text());assert len(held)==2
        worker=Worker();results=[];payloads=[]
        for index,case in enumerate(held,1):
            rid=case['record_id'];old,_=checked_source(RUN,rid,'solver');failure,_=checked_source(RUN,rid,'failure')
            assert old['status']==case['solver_status']=='KKT_REVIEW_REQUIRED'
            assert not (RUN/'households'/hashlib.sha256(rid.encode()).hexdigest()/'result.json').exists()
            e=worker.environment(rid);assert digest(e.contract())==manifest['environment_contract_sha256'][rid]
            scale,price,L,b,floor,obj,grad,diagnostic=problem(e)
            oldx=np.array(old['consumption_krw'])/(scale*10000);old_diag=diagnostic(oldx)
            assert abs(old_diag['kkt_residual']-old['kkt_residual'])<1e-10
            assert old_diag['active_constraints']==0, 'Scalar interior refinement not applicable'
            # Interior Euler equations reduce 24 unknowns to one scale. The same
            # terminal marginal value closes the scalar equation; no new assumption.
            shape=G**np.arange(24)*np.sqrt(price)
            lower=float(np.max(floor/shape));upper=float(np.min(b/(L@shape)))
            lo=max(lower,oldx[0]/2)
            while grad(lo*shape)[0]>=0 and lo>lower:
                lo=(lo+lower)/2
            assert lo>0 and lo<upper and grad(lo*shape)[0]<0 and grad(upper*shape)[0]>0
            c0=brentq(lambda c:float(grad(c*shape)[0]),lo,upper,xtol=1e-14,rtol=1e-14)
            root=c0*shape;new_diag=diagnostic(root)
            assert new_diag['active_constraints']==0 and new_diag['min_budget_slack']>=0 and new_diag['min_rent_slack']>=0
            assert new_diag['kkt_residual']<1e-5 # Exact same frozen acceptance threshold.
            assert new_diag['objective']<=old_diag['objective']+1e-10 # floating summation allowance, not KKT relaxation
            # Independent constrained-method refinement, tighter termination only.
            polish=minimize(obj,oldx,jac=grad,method='SLSQP',bounds=Bounds(floor,np.full(24,np.inf)),
                constraints=[LinearConstraint(L,np.full(24,-np.inf),b)],options=dict(ftol=1e-13,maxiter=3000))
            polish_diag=diagnostic(polish.x)
            maximum_difference=float(np.max(np.abs(polish.x-root))*scale*10000)
            assert polish.success and polish_diag['kkt_residual']<1e-5 and maximum_difference<1
            solved=dict(status='SOLVED',consumption_krw=(root*scale*10000).tolist(),
                kkt_residual=new_diag['kkt_residual'],solver='same_problem_interior_Euler_scalar_root',
                global_v24_optimality_claimed=False,acceptance_threshold_unchanged=1e-5)
            result=worker.finish(rid,solved)
            changes=np.array(solved['consumption_krw'])-np.array(old['consumption_krw'])
            # Diagnostic replay of the old candidate solely quantifies numerical
            # difference; it remains a failed result in the original dataset.
            old_replay=worker.replay(e,old['consumption_krw']);old_metrics=worker.metrics(old_replay)
            row=dict(case=index,old_kkt=old_diag['kkt_residual'],new_kkt=new_diag['kkt_residual'],
                old_active_constraints=old_diag['active_constraints'],
                tighter_slsqp_kkt=polish_diag['kkt_residual'],root_vs_tighter_slsqp_max_krw=maximum_difference,
                max_monthly_consumption_change_before_integer_krw=float(np.max(np.abs(changes))),
                executed_consumption24_difference_krw=result['metrics']['consumption24_krw']-old_metrics['consumption24_krw'],
                ending_assets_difference_krw=result['metrics']['assets24_krw']-old_metrics['assets24_krw'],
                completed_months=result['metrics']['completed_months'],ending_arrears_krw=result['metrics']['arrears24_krw'],
                terminal_status=result['metrics']['terminal_status'],status='RECOVERED_WITH_UNCHANGED_THRESHOLD')
            payloads.append(dict(record_id=rid,source_plan_sha256=digest(manifest),source_failure=failure,
                original_solver=old,original_diagnostic=old_diag,recovered_diagnostic=new_diag,
                tighter_slsqp_diagnostic=polish_diag,recovered_solver=solved,result=result,summary=row))
            results.append(row)
        assert before==frozen_hashes()
        OUT.mkdir()
        for payload in payloads:atomic(OUT/(payload['record_id']+'_private.json'),payload)
        atomic(OUT/'original_hashes.json',before)
        report=dict(status='RECOVERED_2_UNCHANGED_ACCEPTANCE',households=2,rows=results,
            old_completed_households_preserved=588,original_run_files_unchanged=True,
            original_failure_records_retained=True,acceptance_threshold=1e-5,
            recovered_months_audited=48,combined_available_households=590,
            original_run_not_rewritten=True,paid_calls=0,
            diagnosis='Objective-value termination met before independent gradient/KKT tolerance; interior feasible candidates, not resource infeasibility',
            combination='Original 588 plus explicit recovery overlay of these two; not an overwrite')
        atomic(OUT/'validation.json',report)
        print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
