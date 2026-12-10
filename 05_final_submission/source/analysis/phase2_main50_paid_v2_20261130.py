"""Official transport injection only, independent CNY budget, strict dispatch guards."""
from datetime import datetime,timezone
from pathlib import Path
from shutil import disk_usage
from phase2_main50_budget_cny_20261130 import Budget,safe_offpeak
from phase2_integrated_v53.store import RecordStore,canonical,digest
class AuthorizedModel:
 def __init__(self,root,namespace,transport,control,auth,settings):
  root=Path(root).resolve()
  expected=dict(paid_execution=True,engine_version='v53_full_memory',root=str(root),currency='CNY',scope='main50_4conditions_24months_repeat0')
  if not auth or any(auth.get(k)!=v for k,v in expected.items())or not auth.get('approval_reference'):raise RuntimeError('EXPLICIT_EXECUTION_AUTHORIZATION_REQUIRED')
  if namespace['repeat']!=0:raise ValueError('REPEAT_NOT_AUTHORIZED')
  self.root=root;self.ns=namespace;self.transport=transport;self.control=control
  self.budget=Budget(root/'budget_cny.json',auth['cap_cny'])
  self.store=RecordStore(root/'provider_journal',namespace)
  self.identity=dict(settings,paid_execution_enabled=True,execution_authorization_sha256=digest(auth),budget_currency='CNY',budget_path=str(self.budget.path))
 def generate(self,stage,request):
  while not safe_offpeak(datetime.now(timezone.utc)):
   if self.control.stop.wait(5):raise RuntimeError('STOPPED_BEFORE_DISPATCH')
  messages=[dict(role='system',content=request['system']),dict(role='user',content=canonical({k:v for k,v in request.items()if k!='system'}))]
  upper=sum(len(m['content'].encode())+128 for m in messages)
  if upper+32768>1000000:raise RuntimeError('CONSERVATIVE_CONTEXT_LIMIT')
  key=digest(dict(namespace=self.ns,request=request,authorization=self.identity['execution_authorization_sha256']))
  with self.store.lock():
   with self.control.mutex:
    if self.control.stop.is_set():raise RuntimeError('STOPPED_BEFORE_DISPATCH')
    if disk_usage(self.root).free<2*1024**3:raise RuntimeError('LOW_DISK_BEFORE_RESERVATION')
    started=datetime.now(timezone.utc)
    if not safe_offpeak(started):raise RuntimeError('OFFPEAK_WINDOW_CLOSED_UNSENT')
    self.budget.reserve(key,upper)
    self.store.put('request',key,request['month'],dict(messages=messages,input_upper=upper,dispatch_utc=started.isoformat()))
   try:
    result=self.transport(messages);finished=datetime.now(timezone.utc)
    self.store.put('response',key,request['month'],result)
    self.budget.settle(key,result,started,finished)
    if result.get('finish_reason')!='stop'or not isinstance(result.get('text'),str):raise RuntimeError('INCOMPLETE_OUTPUT_SAVED_NO_RETRY')
    if result.get('model') != 'deepseek-flash':raise RuntimeError('UNEXPECTED_MODEL_SAVED_STOP_FOR_REVIEW')
    return result['text']
   except BaseException as exc:
    self.control.fail()
    self.store.put('failure',key,request['month'],getattr(exc,'safe_details',dict(exception_type=type(exc).__name__,outcome='inspect_saved_response_and_budget_before_any_recovery')))
    raise
