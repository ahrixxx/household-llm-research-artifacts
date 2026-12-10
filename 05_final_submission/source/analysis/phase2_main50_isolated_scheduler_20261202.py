"""Isolate known response-contract failures; fail closed on every other error."""
from concurrent.futures import ThreadPoolExecutor,as_completed
import json,threading
from pathlib import Path
from phase2_main50_execution_v2_20261130 import atomic
from phase2_integrated_v53.engine import InvalidModelOutput
LEGACY_HOLDS={'main006_B':6,'main004_D0':6,'main005_C':8,'main003_B':10,'main004_B':13,'main003_D1':12,'main007_C':14,'main003_D0':21,'main007_D1':23,'main009_D0':12,'main012_D0':12}

def run_parallel(root,paths,control,*,months=24,workers=12):
 if type(workers)is not int or not 1<=workers<=12:raise ValueError('INVALID_WORKERS')
 root=Path(root);mutex=threading.Lock();errors={};active=set();max_active=0;groups={}
 names=[n for n,_,_ in paths]
 if len(set(names))!=len(names):raise ValueError('DUPLICATE_PATH')
 for n,en,env in paths:groups.setdefault(en.store.namespace['household'],[]).append((n,en,env))
 holdfile=root/'isolated_path_holds.json'
 holds=json.loads(holdfile.read_text()) if holdfile.exists() else {}
 for n,m in LEGACY_HOLDS.items():
  if n in names:holds.setdefault(n,dict(month=m,error_type='HELD_SCHEMA_EXTRA_APPROVAL_PENDING',origin='previous_explicit_hold'))
 if any(n not in names or type(v.get('month'))is not int or not 1<=v['month']<=24 for n,v in holds.items()):raise ValueError('INVALID_HOLD_REGISTRY')
 counts={n:dict(path=n,completed_months=len(en.store.list('execution')),completed_cycles=sum(r['id'].endswith('_complete') for r in en.store.list('event')))for n,en,_ in paths}
 def publish(status,changed=None):
  if changed:
   n,en=changed;counts[n]=dict(path=n,completed_months=len(en.store.list('execution')),completed_cycles=sum(r['id'].endswith('_complete') for r in en.store.list('event')))
  atomic(root/'progress.json',dict(status=status,paths=[dict(counts[n])for n,_,_ in paths],blocked={**{n:v for n,v in holds.items()if v['month']<=months},**errors},active_households=sorted(active),max_active_households=max_active,runner='v53_isolated_schema_errors',active_records='records_prompt_v53_full_memory'))
 def household(h,items):
  nonlocal max_active
  try:
   with mutex:
    if h in active:raise RuntimeError('DUPLICATE_ACTIVE_HOUSEHOLD')
    active.add(h);max_active=max(max_active,len(active));publish('DRAINING'if control.stop.is_set()else'RUNNING')
   for month in range(1,months+1):
    for name,en,env in items:
     if control.stop.is_set():return
     if name in holds and month>=holds[name]['month']:continue
     try:
      previous=env.initial_state()if month==1 else en.store.get('state',f'm{month-1:03d}_close')['data']
      result=en.step(env.observe(previous,month))
      if result['status']!='COMPLETE':raise RuntimeError(result['status'])
     except InvalidModelOutput as exc:
      with mutex:
       holds[name]=dict(month=month,error_type='HELD_INVALID_MODEL_OUTPUT',message=str(exc)[:240],automatic_retry=False,origin='isolated_scheduler',requires_review=True)
       atomic(holdfile,holds)
       publish('DRAINING'if control.stop.is_set()else'RUNNING',(name,en))
      continue
     except Exception as exc:
      control.fail()
      with mutex:
       errors[name]=dict(month=month,error_type=type(exc).__name__,message=str(exc)[:240]);publish('DRAINING',(name,en))
       atomic(root/'stopped.json',dict(runner='v53_isolated_schema_errors',errors=dict(errors),automatic_retry=False,inflight_responses='draining',reason='non_schema_error_fail_closed'))
      return
     with mutex:publish('DRAINING'if control.stop.is_set()else'RUNNING',(name,en))
  except BaseException:
   control.fail();raise
  finally:
   with mutex:active.discard(h);publish('DRAINING'if control.stop.is_set()else'RUNNING')
 with ThreadPoolExecutor(max_workers=workers)as pool:
  futures=[pool.submit(household,h,items)for h,items in groups.items()]
  for f in as_completed(futures):
   try:f.result()
   except BaseException:control.fail();raise
 with mutex:
  finished=not errors and not control.stop.is_set()and all(v['completed_cycles']==months for v in counts.values())
  status='STOPPED'if errors or control.stop.is_set()else('FINISHED'if finished else'PARTIAL_FINISHED_HELD')
  publish(status);progress=json.loads((root/'progress.json').read_text())
  atomic(root/'summary.json',dict(finished=finished,status=status,runner='v53_isolated_schema_errors',paths=progress['paths'],blocked=progress['blocked'],max_active_households=max_active,missing_filled_as_zero=False))
 return status
