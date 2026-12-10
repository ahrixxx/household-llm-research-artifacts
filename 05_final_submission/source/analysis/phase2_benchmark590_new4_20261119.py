"""Preselected four-household C24 check only; no population/provider interface."""
import argparse
import hashlib
import json
import math
import time
from fractions import Fraction
from pathlib import Path
from phase2_benchmark590_runner_20261119 import ROOT, Worker, Store, locked, scope, atomic, digest, run_selected

OUT=ROOT/'outputs/phase2_benchmark590_new4_20261119'
AUDIT=ROOT/'outputs/phase2_terminal645_C_input_audit_20261119/households_private.json'
PROFILES=ROOT/'outputs/phase2_mini8_preflight_20261112/profiles_private.jsonl'
PRIOR4=ROOT/'outputs/phase2_benchmark_new4_20261118/selection.json'

def selection():
    population=scope()['included_record_ids']
    excluded={r['record_id'] for r in map(json.loads,PROFILES.read_text().splitlines())}
    excluded.update(r['record_id'] for r in json.loads(PRIOR4.read_text())['households'])
    rows=[r for r in json.loads(AUDIT.read_text()) if r['record_id'] in population and r['record_id'] not in excluded]
    # Fixed input-only stress cases. Ties resolved by frozen pseudonymous ID.
    rules=[('smallest_terminal_margin',lambda r:(r['sufficient_condition_margin_krw'],r['record_id'])),
           ('lowest_initial_assets',lambda r:(r['initial_assets_krw'],r['record_id'])),
           ('largest_rent',lambda r:(-r['future_rent_krw'],r['record_id'])),
           ('largest_direct_claim_share',lambda r:(-Fraction(r['future_direct_claims_krw'],r['future_income_including_ubi_krw']-r['future_payroll_krw']),r['record_id']))]
    chosen=[]
    for label,key in rules:
        row=min(rows,key=key)
        chosen.append(dict(label=label,inputs=row))
        rows=[r for r in rows if r['record_id']!=row['record_id']]
    ids=[x['inputs']['record_id'] for x in chosen]
    assert len(set(ids))==4 and not set(ids)&excluded
    return dict(version='C590_new4_input_selection_v1',selected=chosen,
        included_record_ids=ids,excluded_previous_development_ids=sorted(excluded),
        selection_before_outcomes=True,representative_sample=False,
        replacement_after_failure=False,condition='C',months=24,
        source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [AUDIT,PROFILES,PRIOR4]})

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true')
    args=parser.parse_args()
    with locked(OUT):
        selected=selection();path=OUT/'selection_private.json'
        if path.exists():
            assert json.loads(path.read_text())==selected,'Preserve fixed selection'
        else:atomic(path,selected)
        if not args.execute:
            print(json.dumps(dict(selected=4,condition='C',months=24,optimization_started=False)))
            return
        started=time.monotonic();worker=Worker();context=worker.context(scope()['included_record_ids'])
        context.update(bounded_selection_sha256=digest(selected),bounded_validation_only=True)
        store=Store(OUT/'run',context)
        status=run_selected(store,worker,selected['included_record_ids'])
        diagnostics=[]
        for choice in selected['selected']:
            rid=choice['inputs']['record_id'];solved=store.read(rid,'solver');result=store.read(rid,'result');failure=store.read(rid,'failure')
            row=dict(label=choice['label'],completed=result is not None,solver_status=solved['status'] if solved else None,failure=failure)
            if result:
                records=result['replay']['records'];monthly=[]
                for record in records:
                    c=record['settlement']['calculation'];s=record['settlement']['closing_state'];op=record['opened']
                    # Independent deposit conservation; full-payment scope must not leave claims unpaid.
                    assert s['deposit_krw']==op['deposit_krw']+c['deposit_delta_krw']+c['deposit_interest_krw']
                    assert sum(s['arrears_krw'].values())==s['rent_arrears_krw']==0
                    assert c['cbdc_used_krw']==c['buy_gross_krw']==c['sale_gross_krw']==0
                    assert c['current_rent_paid_krw']==c['rent_claimed_krw']
                    monthly.append(c['consumption_total_krw'])
                assert solved['kkt_residual']<1e-5 and math.isfinite(result['replay']['scored']['score'])
                row.update(kkt_residual=solved['kkt_residual'],objective_spread=solved['objective_spread'],
                    elapsed_seconds=result['wall_seconds_this_attempt'],months_verified=len(records),
                    last_month_change_percent=result['metrics']['last_change_percent'],
                    terminal_status=result['metrics']['terminal_status'],arrears24_krw=result['metrics']['arrears24_krw'],
                    max_rounding_adjustment_krw=max(result['replay']['rounding_adjustments_krw']))
            diagnostics.append(row)
        artifacts={str(p.relative_to(OUT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (OUT/'run/households').rglob('*.json')}
        resumed=run_selected(store,worker,selected['included_record_ids'])
        assert artifacts=={str(p.relative_to(OUT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (OUT/'run/households').rglob('*.json')}
        assert resumed['completed']==status['completed']
        times=[x['elapsed_seconds'] for x in diagnostics if x['completed']]
        report=dict(status='PASS_NEW4' if len(times)==4 else 'INCOMPLETE_KEEP_SELECTED_CASES',
            selected_households=4,completed_households=len(times),failed_households=4-len(times),
            planned_population=590,remaining_population_uncomputed=status['not_started'],
            rows=diagnostics,wall_seconds_including_setup_and_audit=time.monotonic()-started,
            household_compute_seconds=times,
            rough_590_sequential_compute_seconds=[min(times)*590,max(times)*590] if times else None,
            runtime_estimate_note='Four stress cases only; no representative or guaranteed runtime estimate; setup/I/O excluded from extrapolation',
            resume_artifacts_unchanged=True,population_execution_started=False,paid_calls=0,
            scientific_behavior_validity_claimed=False,global_v24_optimum_claimed=False)
        atomic(OUT/'validation.json',report)
        print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
