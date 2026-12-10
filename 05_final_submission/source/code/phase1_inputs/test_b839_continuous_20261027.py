import sys,tempfile,time,json,threading
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path.cwd()/'code/phase1_inputs'))
import run_b839_basic_continuous1_20261027 as r

def exercise(cap,allowed=True):
 with tempfile.TemporaryDirectory() as d:
  root=Path(d);bundle=root/'bundle';bundle.mkdir();live=root/'live'
  jobs=[dict(case_id=str(i),arm='llm',repeat=0,reserve_usd=.1,messages=[]) for i in range(12)]
  (bundle/'inputs_private.jsonl').write_text(''.join(json.dumps(dict(case_id=str(i),arm='llm',model_input={}))+'\n' for i in range(12)))
  state={'active':0,'maximum':0,'starts':[],'ends':[]};lock=threading.Lock()
  def fake(j,s,x):
   with lock:
    state['active']+=1;state['maximum']=max(state['maximum'],state['active']);state['starts'].append((j['case_id'],time.monotonic()))
   time.sleep(.25 if j['case_id']=='0' else .02)
   with lock:state['active']-=1;state['ends'].append((j['case_id'],time.monotonic()))
   return dict(case_id=j['case_id'],arm='llm',repeat=0,status='SCHEMA_FAILED' if j['case_id']=='1' else 'PARSED',finished_at=time.time())
  auth=dict(max_cost_usd=cap,preserved_result_digests=[])
  r.STOP=False
  with patch.object(r,'LIVE',live),patch.object(r,'BUNDLE',bundle),patch.object(r,'verify',return_value=(auth,jobs,{})),patch.object(r,'credential'),patch.object(r,'call',side_effect=fake),patch.object(r,'offpeak_ready',return_value=allowed):
   r.run()
  s=json.loads((live/'status.json').read_text())
  assert state['maximum']<=8
  if cap==23:
   assert s['completed']==12 and s['failed']==1
   assert dict(state['starts'])['8']<dict(state['ends'])['0'], 'must refill before slow first completes'
  else:assert s['dispatched']<=3 and s['status']=='STOPPED_BUDGET'
  print('PASS',cap,s['completed'],state['maximum'])
exercise(23);exercise(.31)
