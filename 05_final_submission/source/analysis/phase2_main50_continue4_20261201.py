"""Continue the same frozen experiment through month four with review gates intact."""
import argparse,json,hashlib,tempfile,shutil
from pathlib import Path
import phase2_main50_reconnect_20261201 as recovery
launch=recovery.launch
LIVE=launch.LIVE;OUT=LIVE/'continue4_20261201'

def install():
 recovery.MonthlyEngine._call_once=recovery.call_once
 launch.AuthorizedModel=recovery.RetryModel

class NoCall:
 def __init__(self,identity):self.identity=identity
 def generate(self,*args):raise AssertionError('OFFLINE_REPLAY_MUST_NOT_CALL_PROVIDER')

def verify():
 launch.verify_preparation();install()
 original={str(p.relative_to(LIVE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in (LIVE/'records_prompt_v53_full_memory').glob('*/execution/*.json')}
 assert len(original)==200
 with tempfile.TemporaryDirectory()as td:
  root=Path(td);shutil.copytree(LIVE/'records_prompt_v53_full_memory',root/'records_prompt_v53_full_memory')
  ids={}
  for d in (root/'records_prompt_v53_full_memory').iterdir():
   j=json.loads((d/'config/run.json').read_text());ids[recovery.digest(j['namespace'])]=j['data']['model']
  paths=launch.run.build_paths(root,lambda ns:NoCall(ids[recovery.digest(ns)]))
  count=0
  for name,en,env in paths:
   assert en.step(env.observe(env.initial_state(),1))['status']=='COMPLETE';count+=1
  cp=launch.run.checkpoint(paths);saved=json.loads((LIVE/'first_month_checkpoint.json').read_text())
  assert cp['audit_sha256']==saved['audit_sha256'] and all(p['diagnostics']['technical_pass']for p in cp['paths'])
  for p,h in original.items():assert hashlib.sha256((root/p).read_bytes()).hexdigest()==h
 b=json.loads((LIVE/'budget_cny.json').read_text())
 # The two original requests are deliberately still reserved; their separately
 # authorized retry responses have already been received and are cached.
 for row in recovery.UNKNOWN:
  q=LIVE/row['request'];response=q.parent.parent/'response'/(q.stem+'_user_retry1.json')
  assert response.exists() and row['provider_key']in b['requests']
 report=dict(status='PASS_OFFLINE',replayed_cycles=count,executions_byte_identical=200,checkpoint_sha256=cp['audit_sha256'],paid_calls=0,approved_retry_responses_present=2,original_unknown_reservations_preserved=True,runtime_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
 launch.run.atomic(OUT/'validation.json',report);print(json.dumps(report))

def execute():
 v=json.loads((OUT/'validation.json').read_text());assert v['status']=='PASS_OFFLINE'
 assert v['runtime_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
 review=json.loads((LIVE/'first_month_review.json').read_text());assert review['decision']=='continue' and review['audit_sha256']==v['checkpoint_sha256']
 auth=json.loads((OUT/'authorization.json').read_text());assert auth['target_month']==4 and auth['households']==50 and auth['cap_cny']=='2500'
 install();return launch.execute(4)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--verify',action='store_true');p.add_argument('--execute',action='store_true');a=p.parse_args()
 if a.verify:verify()
 elif a.execute:print(execute(),flush=True)
