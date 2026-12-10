"""Select a disjoint second batch while preserving frozen first50; no LLM/solver outcomes or API calls.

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
OUT = ROOT/'outputs/phase2_main100_batches_20261130'
SEED = 'main100-batch2-20261130-v1'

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
    first_dir=ROOT/'outputs/phase2_main50_frozen_20261130'
    first_files={str(p.relative_to(ROOT)):sha(p)for p in first_dir.iterdir()if p.is_file()}
    first=json.loads((first_dir/'roster_private.json').read_text())
    first_ids={r['record_id']for r in first};first_families={r['family']for r in first}
    assert len(first_ids)==len(first_families)==50
    frozen_summary=json.loads((first_dir/'summary.json').read_text())
    assert cuts==frozen_summary['positive_median_cutoffs_krw']
    assert quotas==frozen_summary['selected_cells']
    x1=np.array([int(r['record_id']in first_ids)for r in rows])
    assert int(x1.sum())==50
    for r in first:
        current=next(v for v in rows if v['record_id']==r['record_id'])
        assert all(current[k]==v for k,v in r.items()if k!='sample_id')
    matrix=[];lo=[];hi=[];bounds={};combined_bounds={}
    for k in sorted(counts):
        matrix.append([r['cell']==k for r in rows]);lo.append(quotas[k]);hi.append(quotas[k])
    for k,a in masks.items():
        target=float(a.sum()*50/590)
        lower=max(1 if a.sum()else 0,math.floor(target)-1);upper=min(50,math.ceil(target)+1)
        matrix.append(a);lo.append(lower);hi.append(upper);bounds[k]=[lower,upper]
        target100=float(a.sum()*100/590);existing=int(a@x1)
        low100=max(1 if a.sum()else 0,math.floor(target100)-1);high100=min(100,math.ceil(target100)+1)
        matrix.append(a);lo.append(low100-existing);hi.append(high100-existing);combined_bounds[k]=[low100,high100]
    upper=np.array([0 if r['family']in first_families or r['development_exposed']else 1 for r in rows])
    cost=np.array([int(hashlib.sha256((SEED+r['record_id']).encode()).hexdigest()[:12],16)/16**12 for r in rows])
    result=milp(cost,integrality=np.ones(590),bounds=Bounds(np.zeros(590),upper),constraints=LinearConstraint(np.array(matrix,float),lo,hi),options={'time_limit':60,'mip_rel_gap':0.01})
    if result.x is None:raise RuntimeError('No feasible second batch; original50 unchanged')
    ix=np.flatnonzero(result.x>.5);second=[dict(rows[i])for i in ix]
    x2=np.array([int(i in ix)for i in range(590)]);v=np.array(matrix)@x2
    assert len(second)==50 and np.all(v>=np.array(lo))and np.all(v<=np.array(hi))
    assert Counter(r['cell']for r in second)==quotas
    assert not first_ids.intersection(r['record_id']for r in second)
    assert len({r['family']for r in first+second})==100
    assert not any(r['development_exposed']for r in second)
    for i,r in enumerate(second,51):r['sample_id']=f'main{i:03d}'
    balance={k:dict(candidate=int(a.sum()),batch1=int(a@x1),batch2=int(a@x2),combined=int(a@(x1+x2)),target50=float(a.sum()*50/590),target100=float(a.sum()*100/590),batch2_allowed=bounds[k],combined_allowed=combined_bounds[k])for k,a in masks.items()}
    assert before=={n:sha(ROOT/n)for n in source_names}
    assert first_files=={str(p.relative_to(ROOT)):sha(p)for p in first_dir.iterdir()if p.is_file()}
    OUT.mkdir(exist_ok=True)
    save(OUT/'batch2_roster_private.json',second)
    save(OUT/'combined_roster_private.json',[dict(r,batch=1)for r in first]+[dict(r,batch=2)for r in second])
    save(OUT/'batch2_condition_manifest_private.json',dict(conditions={c:[r['record_id']for r in second]for c in ['B','C','D0','D1']},months=24,repetitions=1,execution_authorized=False,budget_increase_authorized=False))
    summary=dict(status='FROZEN_TWO_BATCHES_NOT_EXECUTED',batch1=50,batch2=50,combined=100,candidates=590,seed=SEED,positive_median_cutoffs_krw=cuts,candidate_cells=dict(counts),batch1_cells=dict(Counter(r['cell']for r in first)),batch2_cells=quotas,combined_cells=dict(Counter(r['cell']for r in first+second)),balance=balance,development_overlap_batch2=0,source_sha256=before,first_batch_files_sha256=first_files,selection_code_sha256=sha(Path(__file__)),solver_status=int(result.status),solver_gap=float(result.mip_gap),paid_calls=0,method='Preserve first50 exactly; second50 uses same primary quotas and cutoffs, excludes first families and pilot8; secondary margins constrained for both second50 and combined100. Hashed input-only objective; not probability sampling.',execution_note='Batch2 is reserve only. Original50 live input and budget unchanged. Selecting100 does not authorize running100 or raising2500CNY cap.')
    summary['batch2_roster_sha256']=sha(OUT/'batch2_roster_private.json')
    save(OUT/'summary.json',summary)
    save(OUT/'validation.json',dict(status='PASS',first50_files_unchanged=True,unique_families=100,disjoint_batches=True,primary_quotas_match=True,batch2_and_combined_secondary_bounds=True,source_files_unchanged=True,prior_pilot_excluded_batch2=True,no_behavioral_outcomes_read=True,same_second50_four_conditions=True,paid_calls=0))
    print(json.dumps({k:summary[k]for k in ['status','batch1','batch2','combined','batch2_cells','solver_status','solver_gap']},ensure_ascii=False))

if __name__=='__main__':main()
