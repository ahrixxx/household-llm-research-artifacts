"""Meaningful boundary/weighting guards for the offline audit."""
import unittest
import numpy as np
from audit_catboost_llm_revisions_20261024 import label

class RevisionAuditTests(unittest.TestCase):
    def test_rounding_does_not_become_substantive_improvement(self):
        before, after, truth = 100.49, 100., 100.
        self.assertEqual(label(abs(after-truth)-abs(before-truth)), 'unchanged')
        self.assertEqual(label(-1.01), 'improved')
        self.assertEqual(label(1.01), 'worsened')

    def test_changed_prediction_can_have_unchanged_error(self):
        self.assertEqual(label(abs(110-100)-abs(90-100)), 'unchanged')
        self.assertGreater(abs(110-90), 1)

    def test_available_repeat_weight_does_not_overweight_complete_household(self):
        losses = [[0, 0], [30, 30, 30]]
        weighted = sum(sum(v)/len(v) for v in losses)/len(losses)
        self.assertEqual(weighted, 15)
        self.assertNotEqual(weighted, np.mean(sum(losses, [])))

    def test_loss_of_mean_is_not_mean_loss(self):
        draws = np.array([0., 200.])
        self.assertEqual(abs(draws-100).mean(), 100)
        self.assertEqual(abs(draws.mean()-100), 0)

if __name__ == '__main__':
    unittest.main()
