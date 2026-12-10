"""Freeze an input-balanced 50-household sample; no LLM/solver outcomes or API calls.

Deterministic constrained selection, NOT a probability sample. Old pools stay intact.
"""
from pathlib import Path
import json, hashlib, math
from collections import Counter
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from phase2_benchmark590_runner_20261119 import scope
from phase2_housing_adapter_20261117 import HousingInputs

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'outputs/phase2_main50_frozen_20261130'
SEED = 'main50-20261130-v1'

def read(name):
    return [json.loads(s) for s in (ROOT/name).read_text().splitlines() if s.strip()]

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def save(path, data):
    content = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2)+'\n'
    if path.exists() and path.read_text()!=content:
        raise ValueError('Frozen artifact differs; use a new version: '+str(path))
    path.write_text(content)

def main():
    frozen=scope(); inputs=HousingInputs()
    source_names=[
        'outputs/phase2_benchmark590_scope_20261119/scope_private.json',
        'outputs/phase2_main700_frozen_20261112/roster_private.jsonl',
        'outputs/phase2_full778_dedup_20261111/roster_private.jsonl',
        'outputs/phase2_policy700_frozen_20261112/policy_private.jsonl',
        'outputs/phase2_pension700_member_inputs_20261117/monthly_insurance_private.jsonl',
        'outputs/phase2_debt3_exception_20261116/candidate_schedule_private.jsonl',
        'outputs/phase2_housing700_followup_20261117/households_private.jsonl',
        'outputs/phase2_mini8_design_20261112/selection_private.jsonl',
    ]
    before={n:sha(ROOT/n) for n in source_names}
    hs={h['record_id']:h for h in read(source_names[1])}
    meta={h['record_id']:h for h in read(source_names[2])}
    pilot={h['record_id'] for h in read(source_names[-1])}
    rows=[]
    for rid in sorted(frozen['included_record_ids']):
        h=hs[rid]; m=meta[rid]
        assert (h['family'],h['target_pid'])==(m['family'],m['target_pid'])
        ins=[inputs.get(rid,t,'C') for t in range(1,25)]
        net=h['income']['after_loss_annual_krw']/12-sum(x['pension_payroll_krw']+x['health_payroll_krw'] for x in ins)/24
        assert h['assets']['investment_krw']==0 and net>=0
        debt=inputs.debt_schedule(rid)
        r=dict(record_id=rid,family=h['family'],target_pid=h['target_pid'],net_regular_monthly_krw=net,
               initial_liquid_krw=h['assets']['deposit_krw'],occupation=str(m['ksco7'])[0],
               household_size=h['adults']+h['minors'],minors=h['minors']>0,elder=bool(m['has_elder']),
               ui=bool(inputs.policies[rid]['ui_receipt']),debt=any(debt),
               rent=inputs.rent_claim(rid,1)>0,share_band=m['share_band'],
               debt_monthly_mean_krw=sum(debt)/24,rent_monthly_krw=inputs.rent_claim(rid,1),
               ict=str(m['ksco7']) in {'221','222','223','224'},
               engineering=str(m['ksco7']) in {'231','232','234','235','237','239'},
               development_exposed=rid in pilot)
        rows.append(r)
    assert len(rows)==len({r['family'] for r in rows})==590
    cuts={k:float(np.median([r[k] for r in rows if r[k]>0])) for k in ['net_regular_monthly_krw','initial_liquid_krw']}
    for r in rows:
        for key,tag in [('net_regular_monthly_krw','income'),('initial_liquid_krw','assets')]:
            r[tag+'_band']='zero' if r[key]==0 else ('low' if r[key]<=cuts[key] else 'high')
        r['cell']=r['income_band']+'/'+r['assets_band']
    counts=Counter(r['cell'] for r in rows)
    # Proportional largest-remainder allocation, at least one per populated cell.
    quotas={k:max(1,math.floor(v*50/590)) for k,v in counts.items()}
    while sum(quotas.values())<50:
        k=max(sorted(counts),key=lambda k:(counts[k]*50/590-quotas[k],counts[k]))
        quotas[k]+=1
    while sum(quotas.values())>50:
        k=max((k for k in sorted(counts) if quotas[k]>1),key=lambda k:quotas[k]-counts[k]*50/590)
        quotas[k]-=1
    masks={}
    for key in ['occupation','share_band']:
        for value in sorted({r[key] for r in rows}):
            masks[key+':'+value]=np.array([r[key]==value for r in rows],float)
    for key in ['ui','debt','rent','minors','elder','ict','engineering']:
        masks[key]=np.array([r[key] for r in rows],float)
    for label,pred in [('size1',lambda r:r['household_size']==1),('size2',lambda r:r['household_size']==2),('size3plus',lambda r:r['household_size']>=3)]:
        masks[label]=np.array([pred(r) for r in rows],float)
    for key in ['net_regular_monthly_krw','initial_liquid_krw','debt_monthly_mean_krw','rent_monthly_krw']:
        cutoff=float(np.quantile([r[key] for r in rows],.9))
        masks[key+':top_decile']=np.array([r[key]>cutoff for r in rows],float)
    matrix=[]; lo=[]; hi=[]
    for k in sorted(counts):
        matrix.append([r['cell']==k for r in rows]);lo.append(quotas[k]);hi.append(quotas[k])
    # Each secondary margin within one household of proportional rounding envelope.
    bounds={}
    for k,a in masks.items():
        target=float(a.sum()*50/590)
        lower=max(1 if a.sum() else 0,math.floor(target)-1)
        upper=min(50,math.ceil(target)+1)
        matrix.append(a);lo.append(lower);hi.append(upper);bounds[k]=[lower,upper]
    # Stable random tie-breaking objective; no outcome variable is read.
    cost=np.array([int(hashlib.sha256((SEED+r['record_id']).encode()).hexdigest()[:12],16)/16**12 for r in rows])
    result=milp(cost,integrality=np.ones(590),bounds=Bounds(0,1),constraints=LinearConstraint(np.array(matrix,float),lo,hi),options={'time_limit':60,'mip_rel_gap':0.01})
    if result.x is None:raise RuntimeError('Balance constraints infeasible; no sample frozen')
    ix=np.flatnonzero(result.x>.5); selected=[dict(rows[i]) for i in ix]
    assert len(selected)==len({r['family'] for r in selected})==50
    x=np.array([int(i in ix) for i in range(590)]); values=np.array(matrix)@x
    assert np.all(values>=np.array(lo)) and np.all(values<=np.array(hi))
    assert Counter(r['cell'] for r in selected)==quotas
    for i,r in enumerate(selected,1):r['sample_id']=f'main{i:03d}'
    balance={k:dict(candidate=int(a.sum()),selected=int(a@x),target=float(a.sum()*50/590),allowed=bounds[k]) for k,a in masks.items()}
    summary=dict(status='FROZEN_SAMPLE_ONLY_NOT_EXECUTED',households=50,candidates=590,conditions=['B','C','D0','D1'],months=24,repetitions=1,paths=200,path_months=4800,
        seed=SEED,positive_median_cutoffs_krw=cuts,candidate_cells=dict(counts),selected_cells=quotas,balance=balance,
        development_overlap=sum(r['development_exposed'] for r in selected),
        method='Input-only constrained balanced selection; proportional nine-cell allocation; secondary margins within floor(target)-1 to ceil(target)+1; stable hashed objective. Not a probability sample; no inverse-probability weights.',
        definitions={'income':'Mean recurring monthly income after payroll pension/health deductions, excludes UI/UBI/new asset returns; direct bills not subtracted.', 'assets':'Initial observed deposits. All C590 initial investment assets and derived cash remainder are zero; no unobserved cash imputed.'},
        limitations=['Restricted C590 population, not Korean household representation.','Small cells do not support precise subgroup policy effects.','One LLM realization per condition; household dispersion does not measure repeated-run variation.','Development-exposed cases flagged; old responses cannot serve as new main results.','Rational benchmark matching applies only to C and requires compatible final economic inputs.'],
        paid_calls=0,solver_status=int(result.status),source_sha256=before,selection_code_sha256=sha(Path(__file__)))
    assert before=={n:sha(ROOT/n) for n in source_names}
    OUT.mkdir(exist_ok=True)
    save(OUT/'roster_private.json',selected)
    save(OUT/'condition_manifest_private.json',dict(conditions={c:[r['record_id'] for r in selected] for c in summary['conditions']},months=24,repetitions=1,execution_authorized=False))
    summary['roster_sha256']=sha(OUT/'roster_private.json')
    save(OUT/'summary.json',summary)
    save(OUT/'validation.json',dict(status='PASS',unique_households=50,subset_of_frozen590=True,all_primary_quotas=True,all_secondary_bounds=True,same_roster_four_conditions=True,source_files_unchanged=True,no_outcomes_read=True,paid_calls=0,roster_sha256=summary['roster_sha256']))
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
