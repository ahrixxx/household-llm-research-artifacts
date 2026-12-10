"""User-approved two-request retry; preserve original outcomes and reservations."""
import json,hashlib,shutil,argparse
from pathlib import Path
import phase2_main50_launch_v3_20261130 as launch
from phase2_integrated_v53.store import digest
from phase2_integrated_v53.engine import MonthlyEngine
LIVE=launch.LIVE;OUT=LIVE/'reconnect_20261201'
REPORT=json.loads((OUT/'validation.json').read_text())
PENDING=REPORT['pending'];UNKNOWN=[r for r in PENDING if r['provider_present']]
assert REPORT['status']=='PASS_OFFLINE' and len(UNKNOWN)==2
ORIGINAL=MonthlyEngine._call_once
MODEL=launch.AuthorizedModel

def call_once(self,stage,key,month,payload):
 matches=[r for r in UNKNOWN if r['namespace']==self.store.namespace and Path(r['request']).stem==key]
 if matches:
  row=matches[0];newkey=key+'_user_retry1'
  self.store.put('audit',key+'_user_retry_authorization',month,dict(original_request_id='request/'+key,retry_request_id='request/'+newkey,approval='User explicitly authorized each of these two requests once',original_reservation_preserved=True))
  return ORIGINAL(self,stage,newkey,month,payload)
 return ORIGINAL(self,stage,key,month,payload)

class RetryModel(MODEL):
 def generate(self,stage,request):
  original_hash=digest(dict(namespace=self.ns,request=request,authorization=self.identity['execution_authorization_sha256']))
  match=[r for r in UNKNOWN if r['namespace']==self.ns and r['provider_key']==original_hash]
  if not match:return super().generate(stage,request)
  previous=self.identity['execution_authorization_sha256']
  self.identity['execution_authorization_sha256']=digest(dict(original_authorization=previous,original_provider_key=original_hash,user_retry=1))
  try:return super().generate(stage,request)
  finally:self.identity['execution_authorization_sha256']=previous

def apply():
 launch.verify_preparation()
 with launch.run.run_lock(LIVE):
  if (OUT/'applied.json').exists():return
  b=json.loads((LIVE/'budget_cny.json').read_text())
  for r in PENDING:
   q=LIVE/r['request'];assert hashlib.sha256(q.read_bytes()).hexdigest()==r['sha256']
   if r['provider_present']:
    assert r['provider_key'] in b['requests'];continue
   assert r['provider_key'] not in b['requests']
   assert not list((LIVE/'provider_journal').glob('*/request/'+r['provider_key']+'.json'))
   for f in [q,q.parent.parent/'failure'/q.name]:
    if f.exists():
     dst=OUT/'epoch'/f.relative_to(LIVE);dst.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(f),str(dst))
  for name in ['progress.json','summary.json','stopped.json']:
   if (LIVE/name).exists():shutil.copy2(LIVE/name,OUT/('before_'+name))
  launch.run.atomic(OUT/'applied.json',dict(unsent_archived=4,unknown_originals_preserved=2,runtime_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))

def execute():
 auth=json.loads((OUT/'retry_authorization.json').read_text());assert auth['approved_provider_keys']==sorted(r['provider_key']for r in UNKNOWN) and auth['attempts_each']==1
 apply();MonthlyEngine._call_once=call_once;launch.AuthorizedModel=RetryModel
 return launch.execute(1)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');a=p.parse_args()
 if a.execute:print(execute(),flush=True)
