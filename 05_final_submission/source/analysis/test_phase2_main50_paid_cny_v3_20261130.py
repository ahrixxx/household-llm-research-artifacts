"""No network: CNY concurrency, settlement, failure reservations, dispatch/auth guards."""
import json,socket,tempfile,threading,hashlib
from pathlib import Path
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from types import SimpleNamespace
import phase2_main50_budget_cny_20261130 as ledger
import phase2_main50_paid_v2_20261130 as paid
import phase2_main50_launch_v3_20261130 as launch
from phase2_main50_execution_v2_20261130 import DispatchControl

NOW=datetime(2026,11,30,10,0,tzinfo=timezone.utc)
class Clock:
 @staticmethod
 def now(tz):return NOW

def fail(fn,kind=Exception):
 try:fn()
 except kind:return
 raise AssertionError('expected rejection')
def main():
 socket.socket=lambda *a,**k:(_ for _ in ()).throw(AssertionError('NETWORK_FORBIDDEN'))
 old=launch.ROOT/'outputs/phase2_pilot16_live_20261108/budget.json';before=hashlib.sha256(old.read_bytes()).hexdigest()
 checks=[]
 assert ledger.amount(1000000,1000000,1000000)==Decimal('4.02')
 assert ledger.amount(1000000,1000000,0,True)==Decimal('10')
 assert ledger.safe_offpeak(NOW)
 assert not ledger.safe_offpeak(datetime(2026,11,30,0,49,tzinfo=timezone.utc))
 assert ledger.safe_offpeak(datetime(2026,11,30,0,48,59,tzinfo=timezone.utc))
 assert not ledger.offpeak(datetime(2026,11,30,1,0,tzinfo=timezone.utc))
 assert ledger.offpeak(datetime(2026,11,29,1,0,tzinfo=timezone.utc))
 checks.append('official_tariffs_and_660s_boundary')
 with tempfile.TemporaryDirectory()as td:
  p=Path(td)/'race.json';b=ledger.Budget(p,'.5');b.initialize()
  def reserve(i):
   try:ledger.Budget(p,'.5').reserve(str(i),100000);return True
   except RuntimeError:return False
  with ThreadPoolExecutor(max_workers=8)as pool:assert sum(pool.map(reserve,range(8)))==1
  s=json.loads(p.read_text());assert ledger.Budget.total(s)<=Decimal('.5')and len(s['requests'])==1
  k=next(iter(s['requests']));fail(lambda:b.reserve(k,100000));checks.append('8way_reservation_race_and_duplicate_block')
  result=dict(input_tokens=100,output_tokens=200,cache_hit_tokens=50,cache_miss_tokens=50)
  b.settle(k,result,NOW,NOW+timedelta(seconds=1));assert Decimal(b.snapshot()['total_cny'])==Decimal('.000851')
  fail(lambda:b.settle(k,result,NOW,NOW));checks.append('cache_settlement_no_reasoning_double_count')
  u=ledger.Budget(Path(td)/'unknown.json','2');u.initialize();u.reserve('unknown',100)
  reserved=u.snapshot()['total_cny'];fail(lambda:u.settle('unknown',{},NOW,NOW))
  assert u.snapshot()['halted']and u.snapshot()['total_cny']==reserved;checks.append('missing_usage_halt_retains_reservation')
  z=ledger.Budget(Path(td)/'over.json','2');z.initialize();z.reserve('over',10,10)
  fail(lambda:z.settle('over',dict(input_tokens=20,output_tokens=20),NOW,NOW))
  assert z.snapshot()['halted'];checks.append('usage_over_reservation_halts')
  paid.datetime=Clock;paid.disk_usage=lambda p:SimpleNamespace(free=20*1024**3)
  def make(name,transport):
   root=Path(td)/name;auth=dict(paid_execution=True,engine_version='v53_full_memory',root=str(root.resolve()),currency='CNY',scope='main50_4conditions_24months_repeat0',cap_cny='2',approval_reference='OFFLINE_TEST_ONLY')
   budget=ledger.Budget(root/'budget_cny.json','2');budget.initialize();ctl=DispatchControl()
   return paid.AuthorizedModel(root,dict(household='test',condition='C',repeat=0),transport,ctl,auth,launch.settings()),ctl,budget
  count=[]
  def transport(messages):count.append(1);return dict(result,text='{}',finish_reason='stop',model='deepseek-flash')
  req=dict(stage='plan',month=1,system='synthetic',context={})
  model,ctl,budget=make('ok',transport);assert model.generate('plan',req)=='{}'
  fail(lambda:model.generate('plan',req));assert len(count)==1
  checks.append('saved_response_and_no_duplicate_transport')
  model,ctl,budget=make('stop',transport);ctl.fail();fail(lambda:model.generate('plan',req));assert budget.snapshot()['requests']==0
  model,ctl,budget=make('disk',transport);paid.disk_usage=lambda p:SimpleNamespace(free=0)
  fail(lambda:model.generate('plan',req));assert budget.snapshot()['requests']==0
  paid.disk_usage=lambda p:SimpleNamespace(free=20*1024**3)
  checks.append('stop_and_low_disk_before_reservation')
  def broken(messages):raise RuntimeError('test failure')
  model,ctl,budget=make('failure',broken);fail(lambda:model.generate('plan',req))
  assert ctl.stop.is_set()and Decimal(budget.snapshot()['total_cny'])>0
  checks.append('transport_unknown_reserved_stop_dispatch')
  model,ctl,budget=make('peak',transport);paid.safe_offpeak=lambda now:False
  ctl.fail();fail(lambda:model.generate('plan',req));assert budget.snapshot()['requests']==0
  checks.append('peak_wait_stop_no_send')
 p=launch.verify_preparation()
 template=json.loads((launch.PREP/'authorization_TEMPLATE.json').read_text())
 fail(lambda:launch.check_authorization(template,p))
 fail(lambda:launch.execute(1))
 assert not (launch.LIVE/'budget_cny.json').exists()and not (launch.PREP/'authorization.json').exists()
 checks.append('template_not_authorization_no_live_budget_or_calls')
 assert hashlib.sha256(old.read_bytes()).hexdigest()==before
 report=dict(status='PASS_OFFLINE',checks=checks,paid_calls=0,old_budget_unchanged=True,new_live_budget_created=False,authorization_created=False,price_verified_date='2026-11-30')
 launch.run.atomic(launch.PREP/'validation.json',report);print(json.dumps(report))
if __name__=='__main__':main()
