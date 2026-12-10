import unittest,sys,json
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from korean_contract_v2 import parse,synthetic,score_prediction
from korean_household_v2 import ROOT,ITEMS,decode_consumption_items,months
from datetime import date
class ContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  p=ROOT/'outputs/phase1_inputs/fullpool_wage_korean_v2_20261020/korean_inputs.jsonl'
  cls.x=json.loads(p.open().readline())['model_input']
 def check(self,o):return parse(json.dumps(o,ensure_ascii=False),self.x)
 def test_valid(self):
  r=self.check(synthetic(self.x));self.assertTrue(all(r['facts_match'].values()));self.assertFalse(r['reference_errors'])
 def test_false_fact_retained(self):
  o=synthetic(self.x);o['사실확인']['가구상태관측연도']=-1;r=self.check(o);self.assertFalse(r['facts_match']['가구상태관측연도']);self.assertTrue(r['prediction'])
 def test_wrong_reference_retained(self):
  o=synthetic(self.x);next(iter(o['예측'].values()))['판단근거']['식비']['입력근거'][0]['값']=-1
  self.assertEqual(len(self.check(o)['reference_errors']),1)
 def test_future_reference_retained_as_error(self):
  o=synthetic(self.x);next(iter(o['예측'].values()))['판단근거']['식비']['입력근거'][0]['경로']='/observed_output/years/0/items/food'
  self.assertEqual(len(self.check(o)['reference_errors']),1)
 def test_wrong_year_rejected(self):
  o=synthetic(self.x);o['예측']['9999']=o['예측'].pop(next(iter(o['예측'])))
  with self.assertRaises(ValueError):self.check(o)
 def test_missing_item_rejected(self):
  o=synthetic(self.x);next(iter(o['예측'].values()))['消費']=0
  with self.assertRaises(ValueError):self.check(o)
 def test_median_rule(self):
  o=synthetic(self.x);next(iter(o['예측'].values()))['지출확률']['식비']=.5
  with self.assertRaises(ValueError):self.check(o)
 def test_nonfinite_rejected(self):
  o=synthetic(self.x);next(iter(o['예측'].values()))['소비중앙값']['식비']=float('nan')
  with self.assertRaises(ValueError):self.check(o)
 def test_boolean_rejected(self):
  o=synthetic(self.x);next(iter(o['예측'].values()))['소비중앙값']['식비']=True
  with self.assertRaises(ValueError):self.check(o)
 def test_duplicate_rejected(self):
  with self.assertRaises(ValueError):parse('{"사실확인":{},"사실확인":{}}',self.x)
 def test_roundtrip(self):self.assertEqual(decode_consumption_items({k:123 for k in ITEMS.values()}),dict.fromkeys(ITEMS,123))
 def test_calendar(self):self.assertEqual(months(date(2020,1,1),date(2020,7,1)),6);self.assertEqual(months(date(2020,1,1),date(2020,6,30)),5)
 def test_scoring(self):
  r=self.check(synthetic(self.x));t={'years':[{'reference_year':y,'items':dict.fromkeys(ITEMS,40000)} for y in self.x['target_years']]}
  a=score_prediction(r,t,lambda _,y:2)
  self.assertEqual(a[0]['item_mae_real2023'],20000);self.assertEqual(a[0]['total_absolute_error_real2023'],240000)
if __name__=='__main__':unittest.main()
