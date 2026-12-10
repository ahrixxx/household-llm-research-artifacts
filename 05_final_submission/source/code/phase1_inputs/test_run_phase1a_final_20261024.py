import unittest,tempfile,json
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
import run_phase1a_final_20261024 as r

class FinalRunnerTests(unittest.TestCase):
 def test_time_boundaries(self):
  def t(s):return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
  self.assertTrue(r.safe_window(t('2026-10-24T02:00:00')))
  self.assertFalse(r.safe_window(t('2026-10-26T00:50:00')))
  self.assertFalse(r.safe_window(t('2026-10-26T03:59:59')))
  self.assertTrue(r.safe_window(t('2026-10-26T04:00:00')))
  self.assertFalse(r.safe_window(t('2026-10-26T05:50:00')))
 def test_accounting_unknown_and_duplicate(self):
  s=dict(case_id='synthetic',arm='llm_v61',repeat=0,reserve_usd=.03)
  self.assertEqual(r.accounted([s],[]),.03)
  result={**s,'provider':{'response':{'input_tokens':10000,'output_tokens':10000}}}
  self.assertAlmostEqual(r.accounted([s],[result]),.0075)
  with self.assertRaises(AssertionError):r.accounted([s,s],[])
  with self.assertRaises(AssertionError):r.accounted([s],[result,result])
 def test_resume_and_stop(self):
  for failure in [False,True]:
   with self.subTest(failure=failure),tempfile.TemporaryDirectory() as td:
    root=Path(td);prep=root/'prep';prep.mkdir();live=root/'live'
    (root/'launch_manifest_20261024.json').write_text(json.dumps({'max_cost_usd':110,'launch_authorized':True,'dependencies':{}}))
    (prep/'settings_proposed.json').write_text('{}')
    jobs=[dict(case_id='synthetic',arm=a,repeat=k,conservative_peak_reservation_usd=.06) for k in range(4) for a in ['llm_v61','catboost_llm']]
    messages={a:{'synthetic':[]} for a in ['llm_v61','catboost_llm']}
    calls=[]
    def fake(j,*args):
     calls.append(r.key(j));row={k:j[k] for k in ['case_id','arm','repeat']}
     if failure and j['repeat']==0 and j['arm']=='llm_v61':return {**row,'status':'TRANSPORT_UNKNOWN'}
     return {**row,'status':'PARSED','provider':{'response':{'input_tokens':100,'output_tokens':100}}}
    with patch.multiple(r,OUT=root,PREP=prep,LIVE=live),patch.object(r,'verify',return_value=(jobs,{'synthetic':{}},messages)),patch.object(r,'credential'),patch.object(r,'safe_window',return_value=True),patch.object(r.subprocess,'Popen'),patch.object(r,'call',side_effect=fake):
     r.run()
     self.assertEqual(len(calls),4 if failure else 8)
     if failure:
      with self.assertRaises(AssertionError):r.run()
     else:r.run()
     self.assertEqual(len(calls),len(set(calls)))
     # Durable dispatch without result must block restart, not resend.
     if not failure:
      lines=(live/'results.jsonl').read_text().splitlines();(live/'results.jsonl').write_text('\n'.join(lines[:-1])+'\n')
      with self.assertRaises(AssertionError):r.run()
if __name__=='__main__':unittest.main()
