"""New pension input adapter. Old frozen inputs and live launchers remain untouched."""
import json,hashlib
from copy import deepcopy
from phase2_frozen_adapter_20261112 import FrozenInputs,ROOT
class MemberPensionInputs(FrozenInputs):
 def __init__(self):
  super().__init__()
  d=ROOT/'outputs/phase2_pension700_member_inputs_20261117'
  self.pension_contract=json.loads((d/'contract.json').read_text())
  for n,h in self.pension_contract['payload_sha256'].items():
   if hashlib.sha256((d/n).read_bytes()).hexdigest()!=h:raise ValueError('Pension hash mismatch')
  self.rows={(r['record_id'],r['month']):r for r in map(json.loads,(d/'monthly_insurance_private.jsonl').read_text().splitlines())}
  self.household_pension_audits={r['record_id']:r for r in map(json.loads,(d/'household_audit_private.jsonl').read_text().splitlines())}
  assert len(self.rows)==700*24
 def get(self,rid,month,condition):
  if type(month)is not int or not 1<=month<=24 or condition not in ['B','C','D0','D1']:raise ValueError('Unsupported month/condition')
  return deepcopy(self.rows[rid,month])
 def environment(self,household,condition):
  from phase2_integrated_v18.environment import Environment
  p=self.policies[household['record_id']]
  return Environment(household,self.market,condition,p['ui_schedule'],p['payment_schedules_by_condition'][condition],p['expiry_D1']if condition=='D1'else[None]*24,p['priority_caps'],self)
