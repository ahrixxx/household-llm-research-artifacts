"""Approved three-household debt exception; private inputs, no provider calls."""
import hashlib,json
from copy import deepcopy
from phase2_member_pension_adapter_20261117 import MemberPensionInputs,ROOT
DIRECTORY=ROOT/'outputs/phase2_debt3_connected_20261117'
SOURCES=['outputs/phase2_main700_frozen_20261112/roster_private.jsonl','outputs/phase2_debt3_exception_20261116/candidate_schedule_private.jsonl','outputs/phase2_debt700_yearly_audit_20261116/audit_private.jsonl']
def read(path):return [json.loads(x) for x in path.read_text().splitlines()]
def checked_rows():
 hs=read(ROOT/SOURCES[0]);rows=read(ROOT/SOURCES[1]);audits=read(ROOT/SOURCES[2])
 hmap={h['record_id']:h for h in hs};rmap={x['record_id']:x for x in rows};amap={x['record_id']:x for x in audits}
 if not len(hs)==len(rows)==len(audits)==len(hmap)==len(rmap)==len(amap)==700 or hmap.keys()!=rmap.keys() or hmap.keys()!=amap.keys():raise ValueError('Debt IDs missing/duplicate/unmatched')
 exceptions=0
 for rid,h in hmap.items():
  x=rmap[rid];a=amap[rid];old=h['debt_monthly_krw']
  selected=old*12>h['income']['before_loss_recurring_annual_krw']
  if type(x['exception']) is not bool or x['exception']!=selected:raise ValueError('Exception scope differs from approval')
  if a['old_fixed_payment_krw']!=old:raise ValueError('Historical debt mismatch')
  values=x['monthly_debt_krw']
  if not isinstance(values,list) or len(values)!=24 or any(type(v)is not int or v<0 for v in values):raise ValueError('Missing/invalid debt amount')
  expected=[a['years'][str(year)]['monthly_krw'] for year in [2023]*12+[2024]*12] if selected else [old]*24
  if values!=expected:raise ValueError('Debt differs from approved source/year or unchanged baseline')
  exceptions+=selected
 if exceptions!=3:raise ValueError('Expected exactly three exceptions')
 return rmap

def freeze():
 checked_rows();DIRECTORY.mkdir(parents=True,exist_ok=True)
 contract=dict(version='debt3_v19',households=700,exceptions=3,unchanged=697,months=24,conditions=['B','C','D0','D1'],payload_sha256={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES},assumption='Survey-time monthly amounts held within year; announced exogenous scenario, not causal or actual monthly repayment; no principal amortization',paid_calls=0)
 path=DIRECTORY/'contract.json'
 if path.exists() and json.loads(path.read_text())!=contract:raise ValueError('Frozen debt contract changed; create new version')
 path.write_text(json.dumps(contract,ensure_ascii=False,indent=2))

class Debt3Inputs(MemberPensionInputs):
 def __init__(self):
  super().__init__();self.debt_contract=json.loads((DIRECTORY/'contract.json').read_text())
  if set(self.debt_contract['payload_sha256'])!=set(SOURCES):raise ValueError('Incomplete debt provenance')
  for p,h in self.debt_contract['payload_sha256'].items():
   if hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h:raise ValueError('Debt source hash mismatch')
  self.debt_rows=checked_rows()
 def debt_schedule(self,rid):return deepcopy(self.debt_rows[rid]['monthly_debt_krw'])
 def environment(self,household,condition):
  from phase2_integrated_v19.environment import Environment
  p=self.policies[household['record_id']]
  return Environment(household,self.market,condition,p['ui_schedule'],p['payment_schedules_by_condition'][condition],p['expiry_D1'] if condition=='D1' else [None]*24,p['priority_caps'],self)
if __name__=='__main__':freeze();print('Approved debt3 source contract verified and frozen; paid calls: 0')
