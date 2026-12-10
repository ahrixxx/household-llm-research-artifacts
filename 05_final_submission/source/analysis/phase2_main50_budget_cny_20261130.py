"""Independent CNY ledger: atomic shared reservations; no automatic unknown retry."""
import json,fcntl,os,tempfile
from pathlib import Path
from contextlib import contextmanager
from decimal import Decimal
from datetime import timedelta,timezone
RATES={'offpeak':('0.02','1','4'),'peak':('0.04','2','8')}
def offpeak(now):
 if now.tzinfo is None:raise ValueError('timezone required')
 t=now.astimezone(timezone.utc)
 return not(t.weekday()<5 and (1<=t.hour<4 or 6<=t.hour<10))
def safe_offpeak(now):return all(offpeak(now+timedelta(seconds=i)) for i in range(661))
def amount(inp,out,hit=0,peak=False):
 if any(type(v)is not int or v<0 for v in (inp,out,hit))or hit>inp:raise ValueError('invalid token usage')
 h,m,o=map(Decimal,RATES['peak'if peak else'offpeak'])
 return (hit*h+(inp-hit)*m+out*o)/Decimal(1000000)
def atomic(path,data):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.pending-')
 try:
  with os.fdopen(fd,'w')as f:json.dump(data,f,sort_keys=True);f.flush();os.fsync(f.fileno())
  os.replace(tmp,path)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
class Budget:
 def __init__(self,path,cap_cny):
  self.path=Path(path);self.cap=Decimal(str(cap_cny))
  if not self.cap.is_finite()or self.cap<=0:raise ValueError('positive cap required')
 def initialize(self):
  self.path.parent.mkdir(parents=True,exist_ok=True)
  with self.path.with_suffix('.lock').open('a')as f:
   fcntl.flock(f,fcntl.LOCK_EX)
   if self.path.exists():self._read();return
   atomic(self.path,dict(currency='CNY',cap_cny=str(self.cap),past_spending_included=False,halted=False,requests={}))
 def _read(self):
  s=json.loads(self.path.read_text())
  if s['currency']!='CNY'or Decimal(s['cap_cny'])!=self.cap or s['past_spending_included']is not False:raise ValueError('budget identity changed')
  return s
 @contextmanager
 def locked(self):
  with self.path.with_suffix('.lock').open('a')as f:
   fcntl.flock(f,fcntl.LOCK_EX);s=self._read()
   yield s
   atomic(self.path,s)
 @staticmethod
 def total(s):return sum((Decimal(r['charge_or_reservation_cny'])for r in s['requests'].values()),Decimal(0))
 def snapshot(self):
  with self.locked()as s:return dict(total_cny=str(self.total(s)),cap_cny=str(self.cap),requests=len(s['requests']),halted=s['halted'])
 def reserve(self,key,upper,max_output=32768):
  reserve=amount(upper,max_output,peak=True)
  with self.locked()as s:
   if s['halted']:raise RuntimeError('BUDGET_HALTED')
   if key in s['requests']:raise RuntimeError('DUPLICATE_OR_UNKNOWN_REQUEST')
   if self.total(s)+reserve>self.cap:raise RuntimeError('BUDGET_LIMIT_BEFORE_SEND')
   s['requests'][key]=dict(status='RESERVED_OR_UNKNOWN',reserved_cny=str(reserve),charge_or_reservation_cny=str(reserve),input_upper=upper,max_output=max_output)
  return reserve
 def settle(self,key,result,started,finished):
  inp,out=result.get('input_tokens'),result.get('output_tokens');hit=result.get('cache_hit_tokens');miss=result.get('cache_miss_tokens')
  valid=all(type(v)is int and v>=0 for v in (inp,out))
  cache_ok=valid and type(hit)is int and type(miss)is int and hit>=0 and miss>=0 and hit+miss==inp
  problem=None
  with self.locked()as s:
   r=s['requests'][key]
   if r['status']!='RESERVED_OR_UNKNOWN':raise RuntimeError('ALREADY_SETTLED')
   if not valid:
    s['halted']=True;r['status']='USAGE_UNKNOWN_RESERVED';problem='MISSING_USAGE_RESERVATION_RETAINED'
   else:
    peak=not(safe_offpeak(started)and offpeak(finished)and (finished-started).total_seconds()<=660)
    bill=amount(inp,out,hit if cache_ok else 0,peak)
    r.update(status='SETTLED',charge_or_reservation_cny=str(bill),input_tokens=inp,output_tokens=out,cache_hit_used=hit if cache_ok else 0,cache_usage_verified=cache_ok,tariff='peak'if peak else'offpeak')
    if bill>Decimal(r['reserved_cny'])or inp>r['input_upper']or out>r['max_output']or self.total(s)>self.cap:
     s['halted']=True;problem='USAGE_EXCEEDED_RESERVATION_STOP'
  if problem:raise RuntimeError(problem)
