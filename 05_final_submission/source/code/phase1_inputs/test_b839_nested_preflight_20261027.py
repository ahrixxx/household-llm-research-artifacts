import unittest,tempfile,json
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
import run_b839_nested_20261027 as r
from household_decision_v2 import parse,synthetic
from prepare_b839_nested_20261027 import OUT,read
class Preflight(unittest.TestCase):
 def test_peak_and_boundary(self):
  at=lambda h,m:datetime(2026,10,27,h,m,tzinfo=timezone.utc)
  self.assertFalse(r.offpeak_ready(at(1,0)))
  self.assertFalse(r.offpeak_ready(at(0,50)))
  self.assertTrue(r.offpeak_ready(at(4,0)))
  self.assertFalse(r.offpeak_ready(at(5,50)))
  self.assertTrue(r.offpeak_ready(at(10,0)))
  self.assertTrue(r.offpeak_ready(datetime(2026,10,25,1,tzinfo=timezone.utc)))
 def test_launch_locked(self):
  with tempfile.TemporaryDirectory() as d,patch.object(r,'OUT',Path(d)):
   with self.assertRaisesRegex(RuntimeError,'Launch locked'):r.verify()
 def test_unknown_reservation(self):
  s={'case_id':'synthetic','arm':'llm','repeat':0,'reserve_usd':.1}
  self.assertEqual(r.accounted([s],[]),.1)
  self.assertEqual(r.accounted([s],[dict(s,status='TRANSPORT_UNKNOWN')]),.1)
  u=dict(s,provider={'response':{'input_tokens':1000,'output_tokens':1000}})
  self.assertAlmostEqual(r.accounted([s],[u]),.00075)
 def test_family_folds(self):
  rows=read(OUT/'folds_private.jsonl');self.assertEqual(len(rows),839)
  fs={}
  for row in rows:fs.setdefault(row['family'],set()).add(row['fold'])
  self.assertEqual(len(fs),745);self.assertTrue(all(len(v)==1 for v in fs.values()))
  self.assertEqual([sum(f=={i} for f in fs.values()) for i in range(5)],[149]*5)
 def test_bad_output_rejected(self):
  x=read(OUT/'inputs_private.jsonl')[0]['model_input'];o=synthetic(x)
  y=next(iter(o['항목별판단']));k=next(iter(o['항목별판단'][y]));o['항목별판단'][y][k]['최종소비추정액']=-1
  with self.assertRaises(ValueError):parse(json.dumps(o),x)
  o=synthetic(x);o['項目']='extra'
  with self.assertRaises(ValueError):parse(json.dumps(o),x)
 def test_single_worker_unknown_no_retry(self):
  from unittest.mock import MagicMock
  with tempfile.TemporaryDirectory() as d:
   live=Path(d);(live/'workers').mkdir()
   proc=MagicMock();proc.pid=123;proc.communicate.return_value=('not-json','')
   job={'case_id':'synthetic','arm':'llm','repeat':0,'messages':[]}
   with patch.object(r,'LIVE',live),patch.object(r.subprocess,'Popen',return_value=proc) as launch:
    result=r.call(job,{},{});self.assertEqual(result['status'],'TRANSPORT_UNKNOWN');self.assertEqual(launch.call_count,1)
 def test_scorer_family_weight_and_missing(self):
  from score_b839_20261027 import score_case_predictions
  roles=[{'case_id':c,'family':f} for c,f in [('a','one'),('b','one'),('c','two')]]
  targets={c:{2020:[0]*12} for c in 'abc'}
  predictions={'m':{c:{2020:[v]*12} for c,v in zip('abc',[0,0,12])}}
  out,_=score_case_predictions(roles,targets,predictions)
  self.assertEqual(out['models']['m']['family_weighted']['item_mae'],6)
  self.assertEqual(out['models']['m']['event_weighted']['item_mae'],4)
  predictions['second']={'a':{2020:[0]*12},'b':{2020:[0]*12}}
  out,_=score_case_predictions(roles,targets,predictions)
  self.assertEqual(out['matched_events'],2);self.assertEqual(out['unmatched_events'],1)
if __name__=='__main__':unittest.main()
