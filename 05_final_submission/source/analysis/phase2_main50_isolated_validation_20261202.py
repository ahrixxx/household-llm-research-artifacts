"""No provider access: temporal order, local isolation, durable holds, fatal stops."""
import tempfile,json,time,threading
from pathlib import Path
from types import SimpleNamespace
import phase2_main50_isolated_scheduler_20261202 as s
from phase2_main50_execution_v2_20261130 import DispatchControl
from phase2_integrated_v53.engine import InvalidModelOutput,UnknownCallOutcome

def test():
 rows=[]
 for mode in ['local','fatal','budget','unknown','storage','user_stop']:
  control=DispatchControl();calls=[];active=set();lock=threading.Lock()
  class Store:
   def __init__(self,h):self.namespace={'household':h};self.months=[]
   def list(self,k):return [{'id':f'm{m:03d}_complete'}for m in self.months]if k=='event'else self.months
   def get(self,k,key):
    m=int(key[1:4]);assert m in self.months;return {'data':m}
  class Engine:
   def __init__(self,h,c):self.name=h+'_'+c;self.store=Store(h)
   def step(self,m):
    if m in self.store.months:return {'status':'COMPLETE'}
    h=self.store.namespace['household']
    with lock:assert h not in active;active.add(h);calls.append((self.name,m));assert m==len(self.store.months)+1
    try:
     if self.name=='mock001_B'and m==3:
      if mode in ['local','storage']:raise InvalidModelOutput('missing alternative_action')
      if mode=='fatal':raise ValueError('ledger mismatch')
      if mode=='budget':raise RuntimeError('BUDGET_LIMIT_BEFORE_SEND')
      if mode=='unknown':raise UnknownCallOutcome('outcome unknown')
      control.fail()
     time.sleep(.0003);self.store.months.append(m);return {'status':'COMPLETE'}
    finally:
     with lock:active.remove(h)
  env=SimpleNamespace(initial_state=lambda:0,observe=lambda state,m:m if state==m-1 else (_ for _ in ()).throw(AssertionError('future state')))
  with tempfile.TemporaryDirectory()as td:
   paths=[(f'mock{i:03d}_{c}',Engine(f'mock{i:03d}',c),env)for i in range(1,51)for c in ('B','C','D0','D1')]
   original=s.atomic
   if mode=='storage':
    def broken(path,data):
     if Path(path).name=='isolated_path_holds.json':raise OSError('disk failure')
     return original(path,data)
    s.atomic=broken
   try:status=s.run_parallel(Path(td),paths,control,months=24,workers=12)
   except OSError:assert mode=='storage'and control.stop.is_set();status='STORAGE_FAILED_CLOSED'
   finally:s.atomic=original
   assert not active and len(calls)==len(set(calls))
   if mode=='local':
    assert status=='PARTIAL_FINISHED_HELD'and not control.stop.is_set()
    for n,e,_ in paths:assert e.store.months==list(range(1,3 if n=='mock001_B' else 25))
    before=list(calls);assert s.run_parallel(Path(td),paths,DispatchControl(),months=24,workers=12)=='PARTIAL_FINISHED_HELD';assert calls==before
    summary=json.loads((Path(td)/'summary.json').read_text());assert not summary['finished']and len(summary['blocked'])==1
   elif mode in ['fatal','budget','unknown','user_stop']:assert status=='STOPPED'and control.stop.is_set()and len(calls)<4800
   rows.append(dict(case=mode,status=status,unique_new_steps=len(calls),all_inflight_drained=True))
 out=dict(status='PASS_OFFLINE',workers=12,paths=200,months=24,cases=rows,paid_calls=0,scope='only InvalidModelOutput is isolated; network,budget,ledger,storage,unknown errors fail closed')
 root=Path(__file__).resolve().parents[1]/'outputs/phase2_isolated_scheduler_validation_20261202';root.mkdir(exist_ok=True);(root/'validation.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
if __name__=='__main__':test()
