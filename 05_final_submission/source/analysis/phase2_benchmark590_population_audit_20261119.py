"""Prepare/reuse audit with numerical optimizers disabled; no execution permit created."""
import json
import sys
from pathlib import Path
from unittest.mock import patch
from phase2_benchmark590_population_20261119 import OUT,main,Worker,ROOT,sha
from phase2_benchmark590_final_preflight_20261119 import hashes
from phase2_benchmark590_pairs_20261119 import benchmark
from phase2_benchmark590_runner_20261119 import atomic


def audit():
    before=hashes()
    with patch.object(sys,'argv',['population-prepare']),patch.object(Worker,'solve',side_effect=AssertionError('No numerical solve authorized')),patch('phase2_terminal8_20261119.solve24',side_effect=AssertionError('No numerical solve authorized')):
        main()
        files=list((OUT/'households').rglob('*.json'));saved={str(p):sha(p) for p in files}
        main()
        assert saved=={str(p):sha(p) for p in files}
    assert before==hashes()
    manifest=json.loads((OUT/'manifest_private.json').read_text())
    assert len(manifest['reuse_registry'])==5
    worker=Worker()
    for rid in manifest['reuse_registry']:
        status,rows,_=benchmark(OUT,rid,worker)
        assert status=='COMPLETE' and len(rows)==24
    progress=json.loads((OUT/'progress.json').read_text())
    assert progress['completed']==5 and progress['not_started']==585 and progress['failed']==0
    assert not progress['population_execution_started']
    assert not (OUT/'execution_approval.json').exists()
    result=dict(status='PASS_PREPARATION_AND_REUSE_ONLY',reused_households=5,replayed_months=120,
                remaining_not_computed=585,new_numerical_solves=0,paid_calls=0,
                original_artifacts_unchanged=True,repeat_preparation_unchanged=True,
                paired_reader_compatible=True,real_execution_approval_created=False,
                population_execution_started=False)
    atomic(OUT/'reuse_validation.json',result);print(json.dumps(result))

if __name__=='__main__':audit()
