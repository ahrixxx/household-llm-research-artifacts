"""Operational fault injection only; no population optimization or paid calls."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import phase2_benchmark590_runner_20261119 as r


class Fake:
    def __init__(self):
        self.solves = []
        self.finishes = []
        self.fail = set()
        self.interrupt = set()

    def solve(self, rid):
        self.solves.append(rid)
        return {'status': 'SOLVED', 'consumption_krw': [100] * 24}

    def finish(self, rid, solved):
        self.finishes.append(rid)
        if rid in self.interrupt:
            raise KeyboardInterrupt()
        if rid in self.fail:
            raise ValueError('injected ledger failure')
        return {'metrics': {'consumption24_krw': 2400}, 'validation': 'FAKE_ONLY'}


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.out = Path(self.temp.name)
        self.ctx = {'population': list(range(590)), 'condition': 'C', 'months': 24, 'version': 'TEST_ONLY'}
        self.s = r.Store(self.out, self.ctx)
        self.w = Fake()

    def tearDown(self):
        self.temp.cleanup()

    def test_success_failure_resume_denominator(self):
        self.w.fail.add(1)
        result = r.run_selected(self.s, self.w, [0, 1, 2])
        self.assertEqual((result['completed'], result['failed'], result['not_started']), (2, 1, 587))
        self.assertEqual(result['planned_denominator'], 590)
        before = {p: p.read_bytes() for p in (self.out/'households').rglob('*.json')}
        r.run_selected(self.s, self.w, [0, 1, 2])
        self.assertEqual(self.w.solves, [0, 1, 2])
        self.assertEqual(before, {p:p.read_bytes() for p in before})
        self.assertIsNone(self.s.read(1, 'result'))
        self.assertFalse(self.s.read(1, 'failure')['zero_imputed'])

    def test_interrupt_after_solver_checkpoint(self):
        self.w.interrupt.add(1)
        with self.assertRaises(KeyboardInterrupt):
            r.run_selected(self.s, self.w, [0, 1, 2])
        self.assertEqual(self.s.status()['solver_checkpoint'], 1)
        self.assertEqual(json.loads((self.out/'progress.json').read_text())['run_state'], 'INTERRUPTED')
        self.w.interrupt.clear()
        r.run_selected(self.s, self.w, [0, 1, 2])
        self.assertEqual(self.w.solves, [0, 1, 2])
        self.assertEqual(self.s.status()['completed'], 3)

    def test_hard_kill_stale_progress_uses_saved_artifacts(self):
        self.s.save(0, 'solver', self.w.solve(0))
        self.s.progress('RUNNING', active_record_id=0)
        resumed = r.Store(self.out, self.ctx)
        r.run_selected(resumed, self.w, [0])
        self.assertEqual(self.w.solves, [0])

    def test_corrupt_checkpoint_blocks_all_dispatch(self):
        self.s.save(0, 'solver', self.w.solve(0))
        path = self.s.folder(0)/'solver.json'
        data = json.loads(path.read_text())
        data['body']['data']['status'] = 'ALTERED'
        path.write_text(json.dumps(data))
        with self.assertRaises(r.IntegrityError):
            r.run_selected(self.s, self.w, [1])
        self.assertEqual(self.w.solves, [0])

    def test_context_change_blocks_resume(self):
        for field, value in [('months', 480), ('condition', 'B'), ('version', 'changed')]:
            with self.assertRaises(r.IntegrityError):
                r.Store(self.out, dict(self.ctx, **{field:value}))

    def test_population_unknown_duplicate_rejected(self):
        for selected in [[], list(range(590)), [900], [0,0]]:
            with self.assertRaises(ValueError):
                r.run_selected(self.s, self.w, selected)
        self.assertEqual(self.w.solves, [])

    def test_lock_contention_and_release(self):
        with r.locked(self.out):
            with self.assertRaises(BlockingIOError):
                with r.locked(self.out):
                    pass
        with r.locked(self.out):
            pass

    def test_atomic_interruption_preserves_previous_json(self):
        path = self.out/'atomic.json'
        r.atomic(path, {'old':1})
        with patch.object(r.os, 'replace', side_effect=OSError('interrupted before rename')):
            with self.assertRaises(OSError):
                r.atomic(path, {'new':2})
        self.assertEqual(json.loads(path.read_text()), {'old':1})
        self.assertFalse(list(self.out.glob('.pending-*')))

    def test_immutable_artifact(self):
        self.s.save(0, 'solver', {'x':1})
        with self.assertRaises(r.IntegrityError):
            self.s.save(0, 'solver', {'x':2})

    def test_numerical_failure_no_diagnostic_fallback(self):
        worker = object.__new__(r.Worker)
        with self.assertRaisesRegex(ValueError, 'Numerical solution'):
            worker.finish(0, {'status':'KKT_REVIEW_REQUIRED'})

    def test_scope_frozen(self):
        self.assertEqual(len(r.scope()['included_record_ids']), 590)


if __name__ == '__main__':
    unittest.main(verbosity=2)
