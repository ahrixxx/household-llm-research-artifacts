import json,sys,unittest
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from target_household_state_v1 import differences
import household_decision_v2 as contract
ROOT=Path(__file__).resolve().parents[3]
class Tests(unittest.TestCase):
 def test_missing_is_not_change(self):
  a={'interview_year':2022,'reported_household_size':2,'housing_tenure':None,'housing_type':'아파트','members':[]};b={**a,'interview_year':2023,'housing_tenure':'월세'}
  d=differences(a,b);self.assertEqual(d['관측값 차이'],[]);self.assertEqual(len(d['확인 불가 차이']),1)
 def test_roster_not_event(self):
  a={'interview_year':2022,'members':[{'member_index':1}]};b={'interview_year':2023,'members':[{'member_index':2}]};d=differences(a,b)
  self.assertEqual(d['기준명부에만 있는 가구원번호'],[1]);self.assertEqual(d['목표명부에만 있는 가구원번호'],[2]);self.assertIn('확정하지',d['주의'])
 def test_new_fact_mismatch_retains_prediction(self):
  for task in ['1a','1b']:
   p=ROOT/f'outputs/phase1_inputs/household_decision_v6_target_state_20261020/{task}/korean_inputs.jsonl'
   with p.open() as f:x=json.loads(next(f))['model_input']
   o=contract.synthetic(x);o['사실확인']['목표연도 가구상태 확인'][0]['관측연도']=9999
   v=contract.parse(json.dumps(o),x);self.assertFalse(v['facts_match']['목표연도 가구상태 확인']);self.assertTrue(v['prediction'])
 def test_target_pointer_can_be_cited(self):
  for task in ['1a','1b']:
   p=ROOT/f'outputs/phase1_inputs/household_decision_v6_target_state_20261020/{task}/korean_inputs.jsonl'
   with p.open() as f:x=json.loads(next(f))['model_input']
   o=contract.synthetic(x);row=next(iter(o['항목별판단'].values()))['식비']
   row['관측근거']=[{'경로':'/목표연도 가구상태/0/관측상태/reported_household_size','값':x['목표연도 가구상태'][0]['관측상태']['reported_household_size']}]
   self.assertFalse(contract.parse(json.dumps(o),x)['reference_errors'])
if __name__=='__main__':unittest.main()
