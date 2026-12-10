"""Offline integration: full numeric inputs, restored reasons, immutable actions."""
import json,socket,tempfile
from pathlib import Path
from test_phase2_v50_action_patch_20261124 import SameModel,calls,hashes,no_network,ROOT
from phase2_integrated_v51.compact_input import expand_request
import phase2_v51_execution_20261124 as old
import phase2_v53_execution_20261130 as new
import phase2_v53_cognition_gate_20261130 as gate
import phase2_v53_freeze_20261130 as freeze

requests={};checked=0
def logical(x):
 if isinstance(x,dict):return {k:logical(v) for k,v in x.items() if k!='created_at'}
 if isinstance(x,list):return [logical(v) for v in x]
 return x
class Reference(SameModel):
 def generate(self,stage,request):
  full=expand_request(request)
  requests[json.dumps(self.ns,sort_keys=True),stage,request['month']]=full
  return super().generate(stage,full)
class Full(SameModel):
 def generate(self,stage,request):
  global checked
  assert 'input_encoding' not in request
  assert '"$context_ref"' not in json.dumps(request)
  assert logical(request)==logical(requests[json.dumps(self.ns,sort_keys=True),stage,request['month']])
  for r in request['context']['sources']:
   if r['kind']=='plan':assert 'reason' in r['data'] and 'reason_role' in r['data']
  checked+=1
  return super().generate(stage,request)

def main():
 socket.socket=no_network;socket.create_connection=no_network
 before=hashes();freeze.verify()
 with tempfile.TemporaryDirectory() as td:
  left=old.build_paths(Path(td)/'ref',lambda ns:Reference(ns,True))
  root=Path(td)/'full';right=new.build_paths(root,lambda ns:Full(ns,True))
  for (name,l,le),(name2,r,re) in zip(left,right):
   assert name==name2
   for month in range(1,5):
    for en,env in [(l,le),(r,re)]:
     prev=en.store.get('state','initial' if month==1 else f'm{month-1:03d}_close')['data']
     assert en.step(env.observe(prev,month))['status']=='COMPLETE'
    a=l.store.get('execution',f'm{month:03d}')['data'];b=r.store.get('execution',f'm{month:03d}')['data']
    assert a==b and b['calculation']['liquid_asset_identity_residual_krw']==0
   print(name+' full4 PASS',flush=True)
  ev=gate.evidence(root)
  assert ev['technical_pass'] and not gate.continuation_approved(root,ev)
  assert gate.execute(root,lambda ns:Full(ns,True),target=24)=='WAITING_COGNITION_REVIEW'
  count=len(calls)
  for _,en,env in right:en.step(env.observe(en.store.get('state','m003_close')['data'],4))
  assert len(calls)==count
  assert new.execute(root,lambda ns:Full(ns,True),months=4)=='WAITING_FIRST_MONTH_REVIEW'
  assert len(calls)==count
 original=freeze.sha
 try:
  freeze.sha=lambda p:'tampered'
  try:freeze.verify()
  except ValueError:pass
  else:raise AssertionError('source mutation accepted')
 finally:freeze.sha=original
 assert hashes()==before;freeze.verify()
 result=dict(status='PASS_OFFLINE',paired_executions=128,paths=32,logical_requests_equal_excluding_record_timestamps=checked,
     plan_reason_preserved=True,reflection_month3_to4=True,independent_ledger_residual_zero=True,
     first_month_missing_review_blocked=True,four_month_missing_review_blocked=True,
     cache_extra_calls=0,source_mutation_blocked=True,preserved_files=len(before),paid_calls=0,
     actual_llm_behavior_certified=False,main50_input_binding_verified=False)
 (freeze.OUT/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
