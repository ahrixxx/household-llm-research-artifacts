"""Month-major pilot runner. No live CLI; paid transport is explicitly injected.
Existing $25 shared budget is immutable. No API credentials read by this module.
"""
import fcntl,json,os,tempfile
from contextlib import contextmanager
from pathlib import Path
from phase2_integrated_v22.store import digest
from phase2_integrated_v22.engine import MonthlyEngine,EngineConfig,InvalidModelOutput
from phase2_integrated_v22.environment import Environment
from phase2_housing_adapter_20261117 import HousingInputs as FrozenInputs,ROOT
from phase2_v22_diagnostics_20261117 import audit_store
from phase2_v22_review_20261117 import checkpoint_entry
from phase2_pilot.provider import BudgetedModel
from phase2_pilot.budget import Budget


def atomic(path,data):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 fd,tmp=tempfile.mkstemp(dir=path.parent)
 try:
  with os.fdopen(fd,'w') as f:
   json.dump(data,f,ensure_ascii=False,sort_keys=True);f.flush();os.fsync(f.fileno())
  os.replace(tmp,path)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)

@contextmanager
def run_lock(root):
 root=Path(root);root.mkdir(parents=True,exist_ok=True)
 with (root/'execution.lock').open('a') as f:
  try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:raise RuntimeError('ALREADY_RUNNING') from None
  try:yield
  finally:fcntl.flock(f,fcntl.LOCK_UN)

class PaidModel(BudgetedModel):
 def __init__(self,root,namespace,transport,*,authorization=None):
  # Authorization is an explicit deployment artifact, not inferred from a key.
  if not authorization or authorization.get('paid_execution') is not True:
   raise RuntimeError('PAID_EXECUTION_NOT_AUTHORIZED')
  budget_path=ROOT/'outputs/phase2_pilot16_live_20261108/budget.json'
  if authorization.get('budget_path')!=str(budget_path) or authorization.get('cap_usd')!='25':
   raise RuntimeError('UNAPPROVED_BUDGET')
  if not budget_path.exists():raise RuntimeError('SHARED_BUDGET_MISSING')
  super().__init__(Path(root),namespace,transport,
   lambda messages:sum(len(x['content'].encode('utf-8'))+128 for x in messages),live_enabled=True)
  self.budget=Budget(budget_path)
  self.identity['execution_authorization_sha256']=digest(authorization)


def build_paths(root,model_factory):
 a=FrozenInputs();profiles=[json.loads(x)for x in (ROOT/'outputs/phase2_mini8_preflight_20261112/profiles_private.jsonl').read_text().splitlines()]
 hs={h['record_id']:h for h in map(json.loads,(ROOT/'outputs/phase2_main700_frozen_20261112/roster_private.jsonl').read_text().splitlines())}
 paths=[]
 for pf in profiles:
  h=hs[pf['record_id']];p=a.policies[h['record_id']]
  for c in ['B','C','D0','D1']:
   ns=dict(household=pf['pilot_id'],condition=c,repeat=0)
   e=Environment(h,a.market,c,p['ui_schedule'],p['payment_schedules_by_condition'][c],p['expiry_D1'] if c=='D1' else [None]*24,p['priority_caps'],a)
   model=model_factory(ns)
   engine=MonthlyEngine(Path(root)/'records_prompt_v22',ns,pf['profile'],e.initial_state(),EngineConfig.study(24),e,model)
   paths.append((f'{pf["pilot_id"]}_{c}',engine,e))
 return paths


class FirstMonthView:
 def __init__(self,store):self.store=store;self.namespace=store.namespace
 def list(self,kind):return [r for r in self.store.list(kind) if r['month']<=1]
 def get(self,kind,key):
  r=self.store.get(kind,key)
  return r if r is None or r['month']<=1 else None

def checkpoint(paths):
 body=[checkpoint_entry(name,engine.store) for name,engine,e in paths]
 return dict(audit_sha256=digest(body),paths=body)


def run(root,model_factory,*,stop_after_month=24):
 root=Path(root)
 with run_lock(root):
  paths=build_paths(root,model_factory)
  blocked={};status=[]
  for month in range(1,min(stop_after_month,24)+1):
   if month==2:
    cp=checkpoint(paths);atomic(root/'first_month_checkpoint.json',cp)
    file=root/'first_month_review.json';review=json.loads(file.read_text()) if file.exists() else {}
    if not all(p['diagnostics']['technical_pass'] for p in cp['paths']):
     atomic(root/'progress.json',dict(status='BLOCKED_FIRST_MONTH_TECHNICAL',month=1))
     return 'BLOCKED_FIRST_MONTH_TECHNICAL'
    if review.get('decision')!='continue' or review.get('audit_sha256')!=cp['audit_sha256'] or not review.get('reviewer') or not review.get('rationale'):
     atomic(root/'progress.json',dict(status='WAITING_FIRST_MONTH_REVIEW',month=1,blocked=blocked))
     return 'WAITING_FIRST_MONTH_REVIEW'
   for name,engine,e in paths:
    if name in blocked:continue
    try:
     prev=e.initial_state() if month==1 else engine.store.get('state',f'm{month-1:03d}_close')['data']
     result=engine.step(e.observe(prev,month))
     if result['status']!='COMPLETE':blocked[name]=dict(month=month,status=result['status'])
    except InvalidModelOutput:
     blocked[name]=dict(month=month,status='BLOCKED_SCHEMA')
     atomic(root/(name+'_technical_stop.json'),blocked[name])
    except Exception as exc:
     # Unknown/technical faults stop dispatch globally. Preserve records; never retry here.
     atomic(root/'stopped.json',dict(path=name,month=month,error_type=type(exc).__name__,automatic_retry=False))
     raise
    status=[dict(path=n,completed_months=len(en.store.list('execution'))) for n,en,_ in paths]
    atomic(root/'progress.json',dict(status='RUNNING',month=month,paths=status,blocked=blocked))
   if month==1:atomic(root/'first_month_checkpoint.json',checkpoint(paths))
  finished=stop_after_month>=24
  atomic(root/'summary.json',dict(finished=finished,status='FINISHED' if finished else 'CHECKPOINT_ONLY',paths=status,blocked=blocked,missing_filled_as_zero=False))
  return 'FINISHED' if finished else 'CHECKPOINT_ONLY'
