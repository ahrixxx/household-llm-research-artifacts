"""Freeze user-approved C590 membership; no solver or provider imports."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/phase2_benchmark590_scope_20261119'
AUDIT=ROOT/'outputs/phase2_terminal645_C_input_audit_20261119/households_private.json'
OLD=ROOT/'outputs/phase2_joint_stability_20261118/comparison645_scope_private.json'
ROSTER=ROOT/'outputs/phase2_main700_frozen_20261112/roster_private.jsonl'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    sources=[AUDIT,OLD,ROSTER,ROOT/'outputs/phase2_terminal645_C_input_audit_20261119/summary.json',ROOT/'outputs/phase2_terminal645_C_input_audit_20261119/independent_validation.json']
    before={str(p.relative_to(ROOT)):sha(p) for p in sources}
    audit=json.loads(AUDIT.read_text());old=json.loads(OLD.read_text())
    roster=[json.loads(line) for line in ROSTER.read_text().splitlines()]
    main_ids=[r['record_id'] for r in roster];old_ids=old['included_record_ids']
    byid={r['record_id']:r for r in audit}
    assert len(main_ids)==len(set(main_ids))==700
    assert len(old_ids)==len(set(old_ids))==645 and set(old_ids)==set(byid)
    selected=[rid for rid in old_ids if byid[rid]['group']=='CONDITIONAL_TERMINAL_DOMAIN_PASS']
    excluded=[rid for rid in old_ids if rid not in selected]
    etf_excluded=[rid for rid in main_ids if rid not in old_ids]
    assert len(selected)==590 and len(excluded)==len(etf_excluded)==55
    assert not set(selected)&set(excluded) and not set(excluded)&set(etf_excluded)
    assert set(main_ids)==set(selected)|set(excluded)|set(etf_excluded)
    for rid in selected:
        r=byid[rid]
        assert r['net_before_rent_krw']>0 and r['net_before_rent_krw']>=max(r['future_rent_krw'],r['protection_cap_krw'])
    assert all(r['assets']['investment_krw']>0 for r in roster if r['record_id'] in etf_excluded)
    public=dict(version='benchmark590_C_scope_20261119_v1',approval='User explicitly fixed C590 and kept other55 in LLM experiment',
        main_llm_households=700,main_llm_conditions=['B','C','D0','D1'],benchmark_households=590,benchmark_conditions=['C'],horizon_months=24,
        existing_etf_excluded_from_benchmark=55,additional_terminal_domain_excluded_from_benchmark=55,
        additional_exclusion_breakdown=dict(nonpositive_net=9,net_below_rent=3,net_below_cap=43),
        llm_households_removed=0,matched_comparison='Same 590 record_ids, C versus C only',
        membership_fixed_before_population_outputs=True,actual_terminal_arrears_checked=False,
        planned_denominator=590,failed_paths='Keep membership and report failure reason/count; never zero-fill or silently shrink denominator',
        missing_llm_match='Report missing paired path separately; never substitute a different household',
        scope_limit='Applicable-household C total consumption and saving benchmark; not a rational C-minus-B MPC or portfolio-optimality benchmark',
        model='v24 mandatory ledger plus stationary terminal value, no balance floor/bequest',
        prohibited_legacy_run='645 B/C480 runner and old heuristic candidate search are historical only',
        authorization=dict(scope_preparation=True,population_execution=False,new_paid_llm_execution=False),
        execution_started=False,paid_calls=0)
    private=dict(**public,included_record_ids=selected,llm_comparison_record_ids=selected,
        additional_excluded_llm_retained_record_ids=excluded,existing_etf_excluded_llm_retained_record_ids=etf_excluded,
        main_llm_record_ids=main_ids,source_sha256=before)
    raw=json.dumps(private,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    public['private_scope_sha256']=hashlib.sha256(raw).hexdigest()
    if OUT.exists():
        assert (OUT/'scope_private.json').read_bytes()==raw,'Frozen membership changed'
    else:
        OUT.mkdir();(OUT/'scope_private.json').write_bytes(raw)
    (OUT/'scope_summary.json').write_text(json.dumps(public,ensure_ascii=False,indent=2))
    assert before=={str(p.relative_to(ROOT)):sha(p) for p in sources}
    validation=dict(status='PASS',unique_main=700,unique_benchmark=590,additional_retained=55,etf_retained=55,
        three_disjoint_groups_partition_700=True,same_C_pair_ids=True,prior_inputs_preserved=True,
        population_execution=False,paid_calls=0,scope_sha256=public['private_scope_sha256'])
    (OUT/'validation.json').write_text(json.dumps(validation,indent=2))
    print(json.dumps(validation))
if __name__=='__main__':main()
