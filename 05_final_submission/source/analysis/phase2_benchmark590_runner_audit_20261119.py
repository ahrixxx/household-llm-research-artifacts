"""Audit existing bounded runner results; never starts new household computations."""
import hashlib,json,subprocess,sys
from pathlib import Path
from phase2_benchmark590_runner_20261119 import ROOT

OUT=ROOT/'outputs/phase2_benchmark590_runner_validation_20261119'
PREP=ROOT/'outputs/phase2_benchmark590_runner_prepared_20261119'

def main():
    files=list((OUT/'households').rglob('*.json'))
    assert len(files)==2, 'Require exactly one already completed validation household'
    before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    result=json.loads(next((OUT/'households').rglob('result.json')).read_text())['body']['data']
    old=json.loads((ROOT/'outputs/phase2_terminal8_20261119/mini01_C_private.json').read_text())
    assert result['replay']['actions']==old['treatment']['actions']
    assert result['replay']['records']==old['treatment']['records']
    assert result['metrics']==old['summary']['with_terminal']
    command=[sys.executable,str(ROOT/'analysis/phase2_benchmark590_runner_20261119.py'),
             '--out',str(OUT),'--verify-existing','mini01']
    replay=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,check=True)
    status=json.loads(replay.stdout)
    assert status['completed']==1 and status['not_started']==589 and status['failed']==0
    assert before=={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    tests=subprocess.run([sys.executable,'-m','unittest','analysis/test_phase2_benchmark590_runner_20261119.py','-v'],cwd=ROOT,capture_output=True,text=True,check=True)
    (OUT/'unit_tests.txt').write_text(tests.stdout+tests.stderr)
    prepared=json.loads((PREP/'progress.json').read_text())
    assert prepared['not_started']==590 and prepared['completed']==0
    assert not (PREP/'households').exists()
    report=dict(status='PASS_OPERATIONAL_RUNNER_ONLY',operational_tests=11,
        real_households_verified=1,real_months_verified=24,existing_C8_household_only=True,
        previous_actions_records_metrics_exact_match=True,completed_resume_artifacts_unchanged=True,
        population_directory_completed=0,population_directory_not_started=590,
        population_execution_started=False,paid_calls=0,new_holdout_validation_completed=False,
        global_optimality_certified=False,artifact_sha256=before)
    (OUT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='artifact_sha256'},ensure_ascii=False))

if __name__=='__main__':main()
