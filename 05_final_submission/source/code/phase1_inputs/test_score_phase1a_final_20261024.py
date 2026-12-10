import unittest
import numpy as np
from score_phase1a_final_20261024 import score
class FinalScoreTests(unittest.TestCase):
 def test_missing_and_loss_before_mean(self):
  y={c:np.full(12,100.) for c in ['a','b']};arms={k:{'a':{i:np.full(12,v) for i,v in enumerate([0,200,0,200,100])},'b':{i:np.full(12,130.) for i in range(4)}} for k in ['llm_v61','catboost_llm']}
  r=score(['a','b'],['a','b'],y,y,arms,{'catboost_mae':y},bootstrap_draws=100)
  self.assertEqual(r['primary_complete_five']['households'],1)
  self.assertEqual(r['primary_complete_five']['models']['llm_v61']['item_mae'],80)
  self.assertEqual(r['all_assigned_available_sensitivity']['models']['llm_v61']['item_mae'],55)
  self.assertEqual(r['missing_draws']['llm_v61'],1)
 def test_family_flag_does_not_delete_sensitivity(self):
  y={c:np.zeros(12) for c in ['a','b']};arms={k:{c:{i:np.ones(12) for i in range(5)} for c in y} for k in ['llm_v61','catboost_llm']}
  r=score(['a','b'],['a'],y,y,arms,{'catboost_mae':y},bootstrap_draws=100)
  self.assertEqual(r['primary_complete_five']['households'],1)
  self.assertEqual(r['all_assigned_available_sensitivity']['households'],2)
  self.assertEqual(r['exposure_flagged_available_descriptive']['households'],1)
  self.assertEqual(r['exposure_flagged_available_descriptive']['comparisons'],{})
  self.assertEqual(r['primary_eligible_available_sensitivity']['households'],1)
 def test_infinite_output_rejected(self):
  y={'a':np.zeros(12)};arms={k:{'a':{0:np.full(12,np.inf)}} for k in ['llm_v61','catboost_llm']}
  with self.assertRaises(AssertionError):score(['a'],['a'],y,y,arms,{'catboost_mae':y},bootstrap_draws=100)
if __name__=='__main__':unittest.main()
