"""590 dummy households only; no economic solver/provider calls."""
import json
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy
from phase2_benchmark590_population_20261119 import PopulationStore,execute_population,check_approval
from phase2_benchmark590_runner_20261119 import digest,IntegrityError,locked

class Fake:
    def __init__(self):self.calls=[];self.stop=True
    def solve(self,rid):self.calls.append(rid);return dict(status='SOLVED',fake=True)
    def finish(self,rid,solved):
        if rid==16 and self.stop:raise KeyboardInterrupt()
        if rid==7:raise ValueError('synthetic numerical failure')
        return dict(fake=True)

class PopulationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.out=Path(self.temp.name);self.context=dict(population=list(range(590)),condition='C',months=24,
            environment_contract_sha256={'fake':'original'},sources={'fake':'original'})
        self.store=PopulationStore(self.out,self.context);self.worker=Fake()
        self.approval=dict(authorized=True,plan_sha256=digest(self.context),run_directory=str(self.out.resolve()),
            condition='C',months=24,households=590,scope='offline_rational_population_only',
            user_instruction_reference='SYNTHETIC_TEST_ONLY_NOT_REAL_AUTHORIZATION')

    def test_gate_rejects_missing_wrong_plan_scope_and_directory(self):
        for approval in [None,{},dict(self.approval,authorized=False),dict(self.approval,plan_sha256='wrong'),
                         dict(self.approval,condition='B'),dict(self.approval,run_directory='/tmp/wrong'),dict(self.approval,user_instruction_reference='')]:
            with self.assertRaises(PermissionError):execute_population(self.store,self.worker,approval)
        self.assertEqual(self.worker.calls,[])
        self.assertFalse((self.out/'execution_approval.json').exists())

    def test_full_dummy_iteration_reuse_failure_interrupt_resume(self):
        for rid in range(5):
            self.store.save(rid,'solver',dict(status='SOLVED',fake=True));self.store.save(rid,'result',dict(fake=True))
        snapshots={p:p.read_bytes() for p in (self.out/'households').rglob('*.json')}
        with locked(self.out):
            with self.assertRaises(KeyboardInterrupt):execute_population(self.store,self.worker,self.approval)
        self.assertEqual(self.store.status()['solver_checkpoint'],1)
        self.worker.stop=False
        self.store=PopulationStore(self.out,self.context)  # Fresh process/resume verifies all saved files.
        with locked(self.out):result=execute_population(self.store,self.worker,self.approval)
        self.assertEqual(result['completed'],589);self.assertEqual(result['failed'],1)
        self.assertTrue(result['population_execution_started']);self.assertEqual(result['planned_denominator'],590)
        self.assertEqual(result['run_state'],'FINISHED_WITH_FAILURES')
        self.assertEqual(len(self.worker.calls),585);self.assertEqual(len(set(self.worker.calls)),585)
        self.assertEqual(snapshots,{p:p.read_bytes() for p in snapshots})
        self.assertIsNone(self.store.read(7,'result'))
        with locked(self.out):execute_population(self.store,self.worker,self.approval)
        self.assertEqual(len(self.worker.calls),585)

    def test_contract_change_blocks_resume_and_old_approval(self):
        for key in ['sources','environment_contract_sha256']:
            changed=deepcopy(self.context);changed[key]={'fake':'changed'}
            with self.assertRaises(IntegrityError):PopulationStore(self.out,changed)
            with self.assertRaises(PermissionError):check_approval(self.approval,changed,self.out)

if __name__=='__main__':unittest.main(verbosity=2)
