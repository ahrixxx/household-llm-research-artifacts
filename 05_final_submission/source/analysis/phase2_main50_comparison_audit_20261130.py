"""Read-only source/result audit. No provider calls or optimization."""
import json, hashlib
from pathlib import Path
from phase2_main50_inputs_20261130 import environments, ROOT
from phase2_benchmark590_runner_20261119 import Worker, digest
from phase2_benchmark590_final_aggregate_20261119 import INDEX, load_result, RUN
from phase2_main50_freeze_v2_20261130 import verify

OUT=ROOT/'outputs/phase2_main50_comparison_audit_20261130'

def main():
    verify()
    manifest=json.loads((RUN/'manifest_private.json').read_text())
    index={r['record_id']:r for r in json.loads(INDEX.read_text())}
    worker=Worker();rows=[];originals={};months=0
    permitted={'financial_comprehension_terms','shared_etf_information','etf_information_bridge_sha256','available_income_schedule','income_presentation'}
    for pid,condition,profile,e in environments():
        if condition!='C':continue
        rid=e.record_id;old=worker.environment(rid);entry=index[rid]
        path=Path(entry['path']);originals[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
        result=load_result(entry,manifest)
        expected=digest(dict(household=old.h,policy=worker.inputs.policies[rid],insurance=[worker.inputs.get(rid,m,'C')for m in range(1,25)],debt=[old.debt_for_month(m)for m in range(1,25)],rent=[worker.inputs.rent_claim(rid,m)for m in range(1,25)]))
        source_ok=(expected==manifest['resolved_inputs_sha256'][rid] and digest(worker.inputs.market)==manifest['market_sha256'])
        a,b=e.contract(),old.contract();diff=sorted(k for k in set(a)|set(b)if a.get(k)!=b.get(k))
        mismatches=[];state=e.initial_state()
        for m,record in enumerate(result['replay']['records'],1):
            observed=e.observe(state,m);opened=e.open_month(state,m,observed)
            ex=record['settlement'];new=e.preview(opened,observed,ex['requested_action'])
            bad=[k for k in ['valid','violations','action','calculation','closing_state','etf_value_krw','cbdc_expired','cbdc_redeemed','mandatory_payment']if new.get(k)!=ex.get(k)]
            if bad:mismatches.append({'month':m,'fields':bad})
            state=new['closing_state'];months+=1
        inputs_equal={k:getattr(e,k)==getattr(old,k) for k in ['h','market','ui','pay','expiry','caps']}
        rows.append(dict(pilot_id=pid,record_id=rid,source_unchanged=source_ok,initial_state_equal=e.initial_state()==old.initial_state(),inputs_equal=inputs_equal,contract_different_fields=diff,unexpected_contract_differences=sorted(set(diff)-permitted),replay_months=len(result['replay']['records']),replay_mismatches=mismatches,benchmark_role='safe_asset_restricted_reference_not_full_choice_optimum'))
    preserved=all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in originals.items())
    passed=len(rows)==50 and months==1200 and preserved and all(r['source_unchanged']and r['initial_state_equal']and all(r['inputs_equal'].values())and not r['unexpected_contract_differences']and not r['replay_mismatches']for r in rows)
    report=dict(status='PASS_SHARED_LEDGER_RESTRICTED_COMPARATOR'if passed else'REVIEW_REQUIRED',households=len(rows),months_checked=months,matched_initial_states=sum(r['initial_state_equal']for r in rows),replay_mismatch_households=sum(bool(r['replay_mismatches'])for r in rows),original_results_unchanged=preserved,contract_differences=sorted({k for r in rows for k in r['contract_different_fields']}),full_choice_equivalence=False,etf_comparison_new50='NOT_COMPUTED',paid_calls=0,new_optimization_runs=0)
    OUT.mkdir(exist_ok=True)
    (OUT/'households_private.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
    (OUT/'source_hashes_private.json').write_text(json.dumps(originals,indent=2))
    (OUT/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
