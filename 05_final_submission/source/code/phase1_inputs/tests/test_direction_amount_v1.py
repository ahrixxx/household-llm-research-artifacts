import unittest,json,sys
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from korean_direction_amount_v1 import parse,synthetic,describe_repeats,ITEMS,score_prediction
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  p=Path(__file__).resolve().parents[3]/'outputs/phase1_inputs/fullpool_wage_korean_v3_review_excluded_20261020/korean_inputs.jsonl'
  with p.open() as f:cls.x=json.loads(f.readline())['model_input']
 def runparse(self,o):return parse(json.dumps(o,ensure_ascii=False),self.x)
 def row(self,o):return next(iter(o['항목별판단'].values()))['식비']
 def test_valid(self):
  p=self.runparse(synthetic(self.x));self.assertTrue(all(p['facts_match'].values()));self.assertFalse(p['reference_errors']);self.assertFalse(p['judgment_structure_errors'])
 def test_direction_mismatch_preserves_amount(self):
  o=synthetic(self.x);r=self.row(o);r['변화방향']='감소';p=self.runparse(o)
  self.assertFalse(p['direction_amount_checks'][0]['direction_matches_amount']);self.assertEqual(next(iter(p['prediction'].values()))['food'],r['최종소비추정액'])
 def test_wrong_magnitude_retained(self):
  o=synthetic(self.x);self.row(o)['변화금액']=123;p=self.runparse(o);self.assertFalse(p['direction_amount_checks'][0]['change_matches_amount'])
 def test_wrong_anchor_retained(self):
  o=synthetic(self.x);self.row(o)['기준소비액']=123;self.assertFalse(self.runparse(o)['direction_amount_checks'][0]['anchor_amount_correct'])
 def test_wrong_fact_retained(self):
  o=synthetic(self.x);o['사실확인']['가구상태관측연도']=-1;self.assertFalse(self.runparse(o)['facts_match']['가구상태관측연도'])
 def test_wrong_evidence_retained(self):
  o=synthetic(self.x);self.row(o)['관측근거'][0]['경로']='/targets/0';self.assertEqual(len(self.runparse(o)['reference_errors']),1)
 def test_missing_reason_retained(self):
  o=synthetic(self.x);del self.row(o)['크기판단근거'];self.assertTrue(self.runparse(o)['judgment_structure_errors'])
 def test_negative_final_rejected(self):
  o=synthetic(self.x);self.row(o)['최종소비추정액']=-1
  with self.assertRaises(ValueError):self.runparse(o)
 def test_nan_rejected(self):
  o=synthetic(self.x);self.row(o)['최종소비추정액']=float('nan')
  with self.assertRaises(ValueError):self.runparse(o)
 def test_bool_rejected(self):
  o=synthetic(self.x);self.row(o)['최종소비추정액']=True
  with self.assertRaises(ValueError):self.runparse(o)
 def test_year_rejected(self):
  o=synthetic(self.x);o['항목별판단']['9999']=o['항목별판단'].pop(next(iter(o['항목별판단'])))
  with self.assertRaises(ValueError):self.runparse(o)
 def test_missing_item_rejected(self):
  o=synthetic(self.x);del next(iter(o['항목별판단'].values()))['식비']
  with self.assertRaises(ValueError):self.runparse(o)
 def test_zero_allowed(self):
  o=synthetic(self.x);r=self.row(o);r['최종소비추정액']=0;r['변화금액']=-r['기준소비액'];r['변화방향']='감소' if r['기준소비액'] else '유지'
  self.assertTrue(self.runparse(o)['direction_amount_checks'][0]['change_matches_amount'])
 def test_three_draw_median_separate(self):
  draws=[]
  for val in [40,45,60]:
   o=synthetic(self.x);self.row(o)['최종소비추정액']=val;draws.append(self.runparse(o))
  r=next(iter(describe_repeats(draws).values()))['food'];self.assertEqual(r['repeat_median'],45);self.assertEqual(r['valid_draws'],3)
 def test_single_draw_sd_not_zero(self):self.assertIsNone(next(iter(describe_repeats([self.runparse(synthetic(self.x))]).values()))['food']['repeat_sample_sd'])
 def test_score_bridge(self):
  p=self.runparse(synthetic(self.x));target={'years':[{'reference_year':int(y),'items':v} for y,v in p['prediction'].items()]}
  self.assertTrue(all(r['item_mae_real2023']==0 for r in score_prediction(p,target,lambda _,y:2)))
if __name__=='__main__':unittest.main()
