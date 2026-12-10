import unittest
import numpy as np
from score_phase1a_three_repeats_20261025 import score

class ThreeRepeatScoreTest(unittest.TestCase):
 def test_complete_case_available_weight_and_loss_before_average(self):
  y={c:np.full(12,100.) for c in ['a','b','flag']}
  arms={a:{'a':{i:np.full(12,v) for i,v in enumerate([0,200,100])},'b':{0:np.full(12,130.)},'flag':{i:np.full(12,1000.) for i in range(3)}} for a in ['llm_v61','catboost_llm']}
  r=score(list(y),['a','b'],y,y,arms,{'catboost_mae':y},bootstrap_draws=100)
  self.assertEqual(r['primary_complete_three']['households'],1)
  self.assertAlmostEqual(r['primary_complete_three']['models']['llm_v61']['item_mae'],200/3)
  self.assertAlmostEqual(r['primary_eligible_available_sensitivity']['models']['llm_v61']['item_mae'],(200/3+30)/2)
  self.assertEqual(r['missing_draws']['llm_v61'],2)
  self.assertEqual(r['exposure_flagged_available_descriptive']['comparisons'],{})
 def test_repeats_outside_three_rejected(self):
  y={'a':np.ones(12)};arms={a:{'a':{3:np.ones(12)}} for a in ['llm_v61','catboost_llm']}
  with self.assertRaises(AssertionError):score(['a'],['a'],y,y,arms,{'catboost_mae':y})

if __name__=='__main__':unittest.main()
