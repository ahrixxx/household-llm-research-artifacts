"""Versioned v53_full_memory execution adapter. No network CLI or automatic authorization.
Offline orchestration and injected transport only; existing results are untouched.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json, threading
from pathlib import Path
from phase2_mini8_prompt_v22_base_20261117 import atomic,run_lock
from phase2_v24_mandatory_payment_20261119 import ROOT
from phase2_main50_inputs_20261130 import environments
from phase2_integrated_v53.engine import MonthlyEngine,EngineConfig
from phase2_integrated_v53.store import digest
from phase2_etf_bridge_20261119 import Information

class DispatchControl:
 def __init__(self):self.stop=threading.Event();self.mutex=threading.Lock()
 def fail(self):
  with self.mutex:self.stop.set()


def build_paths(root,model_factory,*,repeat=0):
 if type(repeat)is not int or repeat!=0:raise ValueError('INVALID_REPEAT')
 from phase2_main50_freeze_v2_20261130 import verify
 verify()
 paths=[]
 for pid,c,profile,env in environments():
  ns=dict(household=pid,condition=c,repeat=repeat)
  engine=MonthlyEngine(Path(root)/'records_prompt_v53_full_memory',ns,profile,env.initial_state(),EngineConfig.study(24),env,model_factory(ns))
  paths.append((f'{pid}_{c}',engine,env))
 if len(paths)!=200:raise ValueError('ONLY_FROZEN_FIFTY_FOUR_CONDITIONS')
 return paths


def checkpoint(paths):
 rows=[]
 for name,en,env in paths:
  ex=en.store.get('execution','m001');initial=en.store.get('state','initial')
  checks=dict(execution_present=ex is not None,shared_information=env.contract()['shared_etf_information']==Information().payload())
  diagnostic=None
  if ex:
   obs=env.observe(initial['data'],1);op=env.open_month(initial['data'],1,obs)
   replay=env.preview(op,obs,ex['data']['requested_action'])
   checks.update(replay_action=replay['action']==ex['data']['action'],replay_state=replay['closing_state']==ex['data']['closing_state'],
                 ledger_identity=replay['calculation']['liquid_asset_identity_residual_krw']==0)
   diagnostic=en.store.get('audit','m001_a000')
  rows.append(dict(path=name,diagnostics=dict(technical_pass=all(checks.values()),checks=checks,first_choice_audit=diagnostic),
    initial=initial,execution=ex,run_manifest=en.store.get('config','run')))
 core=dict(version='v53_full_memory_first_month_review',paths=rows,shared_information=Information().hashes)
 return dict(core,audit_sha256=digest(core))


def run_parallel(root,paths,control,*,months=24,workers=8):
 """Caller owns the live execution lock. Workers share no household engine."""
 root=Path(root);mutex=threading.Lock();errors={};active=set();max_active=0
 groups={}
 for name,engine,env in paths:groups.setdefault(engine.store.namespace['household'],[]).append((name,engine,env))
 counts={n:dict(path=n,completed_months=len(en.store.list('execution')),
             completed_cycles=sum(r['id'].endswith('_complete') for r in en.store.list('event')))
         for n,en,_ in paths}
 def publish(status,changed=None):
  if changed is not None:
   n,en=changed
   counts[n]=dict(path=n,completed_months=len(en.store.list('execution')),
       completed_cycles=sum(r['id'].endswith('_complete') for r in en.store.list('event')))
  rows=[dict(counts[n]) for n,_,_ in paths]
  atomic(root/'progress.json',dict(status=status,paths=rows,blocked=dict(errors),
      active_households=sorted(active),max_active_households=max_active,
      runner='v53_full_memory_offline_ready',active_records='records_prompt_v53_full_memory'))
 def household(h,items):
  nonlocal max_active
  with mutex:
   assert h not in active;active.add(h);max_active=max(max_active,len(active));publish('RUNNING')
  try:
   for month in range(1,months+1):
    for name,en,env in items:
     if control.stop.is_set():return
     try:
      previous=env.initial_state() if month==1 else en.store.get('state',f'm{month-1:03d}_close')['data']
      result=en.step(env.observe(previous,month))
      if result['status']!='COMPLETE':raise RuntimeError(result['status'])
     except Exception as exc:
      control.fail()
      with mutex:
       errors[name]=dict(month=month,error_type=type(exc).__name__,message=str(exc)[:240])
       publish('DRAINING',(name,en))
       atomic(root/'stopped.json',dict(runner='v53_full_memory_offline_ready',errors=dict(errors),automatic_retry=False,inflight_responses='draining'))
      return
     with mutex:publish('DRAINING' if control.stop.is_set() else 'RUNNING',(name,en))
  finally:
   with mutex:active.remove(h);publish('DRAINING' if control.stop.is_set() else 'RUNNING')
 with ThreadPoolExecutor(max_workers=workers) as pool:
  futures=[pool.submit(household,h,items) for h,items in groups.items()]
  for f in as_completed(futures):f.result()
 with mutex:
  status='STOPPED' if errors or control.stop.is_set() else 'FINISHED';publish(status)
  progress=json.loads((root/'progress.json').read_text())
  finished=not errors and all(r['completed_cycles']==months for r in progress['paths'])
  atomic(root/'summary.json',dict(finished=finished,status=status,runner='v53_full_memory_offline_ready',
              paths=progress['paths'],blocked=errors,max_active_households=max_active,
              missing_filled_as_zero=False))
 return status


def execute(root,model_factory,*,repeat=0,months=24,workers=8,control=None):
 """Always run/replay first month then require a fresh exact v53_full_memory review.
 Does not manufacture approval, load secrets, or select a network transport.
 """
 if type(months) is not int or not 1<=months<=24:raise ValueError('INVALID_MONTHS')
 if type(workers) is not int or not 1<=workers<=8:raise ValueError('INVALID_WORKERS')
 root=Path(root)
 with run_lock(root):
  paths=build_paths(root,model_factory,repeat=repeat)
  control=control or DispatchControl()
  first=run_parallel(root,paths,control,months=1,workers=workers)
  if first=='STOPPED':return first
  cp=checkpoint(paths);atomic(root/'first_month_checkpoint.json',cp)
  review_path=root/'first_month_review.json'
  review=json.loads(review_path.read_text()) if review_path.exists() else {}
  approved=(all(p['diagnostics']['technical_pass'] for p in cp['paths']) and
    review.get('decision')=='continue' and review.get('audit_sha256')==cp['audit_sha256'] and
    bool(review.get('reviewer')) and bool(review.get('rationale')))
  if months==1 or not approved:
   status='CHECKPOINT_ONLY' if months==1 else 'WAITING_FIRST_MONTH_REVIEW'
   atomic(root/'summary.json',dict(finished=False,status=status,requested_months=months,checkpoint_sha256=cp['audit_sha256']))
   return status
  return run_parallel(root,paths,control,months=months,workers=workers)


def retry_audit(paths):
 """Read-only provenance; a reanswer is a new choice, never a repaired amount."""
 rows=[]
 for name,en,_ in paths:
  for record in en.store.list('audit'):
   if record['id'].endswith('_response_origin'):
    data=record['data'];final=data['final_response_id'].split('/',1)[1]
    original=final.removesuffix('_schema_retry1')
    rows.append(dict(path=name,month=record['month'],schema_reanswered=data['schema_reanswered'],
      original_response_id=original,final_response_id=final,
      original_preserved=en.store.get('response',original) is not None,
      final_preserved=en.store.get('response',final) is not None,
      interpretation='new_response_not_amount_repair' if data['schema_reanswered'] else 'first_response'))
 return rows
