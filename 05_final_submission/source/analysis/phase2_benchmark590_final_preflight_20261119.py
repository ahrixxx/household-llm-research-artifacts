"""Final specification audit only. Deliberately disables numerical solve entrypoints."""
import ast
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
from phase2_benchmark590_runner_20261119 import ROOT,Worker,scope,digest,atomic,locked
from phase2_rational_simple.model import GAMMA,DELTA,ANNUAL_RETURN

OUT=ROOT/'outputs/phase2_benchmark590_final_preflight_20261119'
PREP=ROOT/'outputs/phase2_benchmark590_runner_prepared_20261119'
EVIDENCE=['outputs/phase2_terminal8_20261119/validation_C8.json',
 'outputs/phase2_benchmark590_runner_validation_20261119/validation.json',
 'outputs/phase2_benchmark590_new4_20261119/validation.json',
 'outputs/phase2_benchmark590_pairs_verified_20261119/validation.json']

def hashes():
    folders=['phase2_benchmark590_scope_20261119','phase2_benchmark590_runner_prepared_20261119',
             'phase2_benchmark590_runner_validation_20261119','phase2_benchmark590_new4_20261119',
             'phase2_benchmark590_pairs_verified_20261119']
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
        for folder in folders for p in (ROOT/'outputs'/folder).rglob('*') if p.is_file()}

def main():
    if OUT.exists():raise ValueError('Audit already preserved; choose new version')
    before=hashes();s=scope();worker=Worker();ids=s['included_record_ids']
    # Neither direct solver imports nor Worker dispatch may be used in this audit.
    with patch('phase2_terminal8_20261119.solve24',side_effect=AssertionError('No optimization authorized')),patch.object(worker,'solve',side_effect=AssertionError('No optimization authorized')):
        current=worker.context(ids)
        original=json.loads((PREP/'manifest_private.json').read_text())
        assert current['resolved_inputs_sha256']==original['resolved_inputs_sha256']
        assert current['market_sha256']==original['market_sha256']
        assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in original['sources'].items())
        contracts={rid:digest(worker.environment(rid).contract()) for rid in ids}
        assert len(contracts)==590
    with locked(PREP):
        assert not (PREP/'households').exists()
    extra=list((ROOT/'analysis/phase2_integrated_v24').glob('*.json'))
    extra += [ROOT/'analysis/phase2_benchmark590_pairs_20261119.py',Path(__file__)]
    sources=dict(original['sources']);sources.update({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in extra})
    evidence={p:dict(sha256=hashlib.sha256((ROOT/p).read_bytes()).hexdigest(),report=json.loads((ROOT/p).read_text())) for p in EVIDENCE}
    assert evidence[EVIDENCE[1]]['report']['operational_tests']==11
    assert evidence[EVIDENCE[2]]['report']['completed_households']==4
    assert evidence[EVIDENCE[3]]['report']['tests']==5
    runner=(ROOT/'analysis/phase2_benchmark590_runner_20261119.py').read_text();ast.parse(runner)
    assert 'len(selected) > 8' in runner and "parser.add_argument('--verify-existing'" in runner
    specification=dict(version='C590_final_spec_audit_v1',population=ids,scope_sha256=current['scope_sha256'],
      condition='C',months=24,planned_denominator=590,
      coefficients=dict(gamma=GAMMA,monthly_delta=DELTA,annual_deposit_return=ANNUAL_RETURN),
      terminal=dict(type='stationary_CRRA_continuation',post24_ui=0,other_income='last month remaining income',
                    ubi='last month C cash transfer continues',claims='last month insurance/debt/rent continue',
                    prices='2024 annual CPI held fixed',bequest=False,balance_floor=False,unpriced_arrears='failure, no imputation'),
      optimization=dict(type='SLSQP continuous full-payment safe-asset subproblem',starts=2,ftol=1e-11,maxiter=1000,
                        kkt_residual_max_exclusive=1e-5,global_full_action_optimality=False),
      completion=['SOLVED','24 consecutive common-ledger months','finite terminal value','zero ending arrears','ledger identities','no zero-action fallback'],
      failures='preserve fixed denominator and reason; no automatic failed retry or household replacement',
      source_sha256=sources,resolved_inputs_sha256=current['resolved_inputs_sha256'],market_sha256=current['market_sha256'],
      environment_contract_sha256=contracts,evidence=evidence,
      status='AUDIT_PASSED_WITH_EXPLICIT_EXECUTION_WIRING_PENDING',population_execution_authorized=False,
      numerical_solves_this_audit=0,paid_calls=0,
      pending_before_population_execution=[
        'Implement separate approved population entrypoint: current CLI/function deliberately limited to eight.',
        'Bind final environment-contract and JSON-policy hashes to that entrypoint; current runner manifest only covers Python modules plus resolved monetary inputs.',
        'Specify provenance-safe adoption of existing five validation households or a separate clearly identified full-run dataset; do not copy files across differing context hashes.'],
      pending_before_llm_comparison=['Register matching v24 LLM C results; current paired count is zero. Not a prerequisite for offline rational calculation.'])
    assert hashes()==before
    OUT.mkdir();atomic(OUT/'execution_spec_private.json',specification)
    public={k:v for k,v in specification.items() if k not in ['population','resolved_inputs_sha256','environment_contract_sha256','evidence','source_sha256']}
    public.update(households=590,source_files_verified=len(sources),environment_contracts_frozen=590,
                  old_artifact_hashes_unchanged=True,execution_spec_sha256=digest(specification))
    atomic(OUT/'audit_summary.json',public);print(json.dumps(public,ensure_ascii=False))

if __name__=='__main__':main()
