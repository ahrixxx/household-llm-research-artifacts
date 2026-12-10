"""Immutable 24-month inputs; unresolved policy cannot launch accidentally."""
import json,hashlib
from copy import deepcopy
from pathlib import Path
from phase2_integrated_v2.environment import Environment
ROOT=Path(__file__).resolve().parents[1]
DEFAULT=ROOT/'outputs/phase2_actual24_inputs_20261112'
class Actual24Inputs:
 def __init__(self,directory=DEFAULT):
  self.directory=Path(directory);self.manifest=json.loads((self.directory/'manifest.json').read_text())
  for name,digest in self.manifest['payload_sha256'].items():
   if hashlib.sha256((self.directory/name).read_bytes()).hexdigest()!=digest:raise ValueError('Input hash mismatch: '+name)
  self.rows={}
  for line in (self.directory/'monthly_insurance_private.jsonl').read_text().splitlines():
   r=json.loads(line);k=(r['record_id'],r['month'])
   if k in self.rows:raise ValueError('Duplicate insurance row')
   self.rows[k]=r
  self.market=json.loads((self.directory/'market.json').read_text())
  self.policies={r['record_id']:r for r in map(json.loads,(self.directory/'policy_candidates_private.jsonl').read_text().splitlines())}
  assert len(self.rows)==700*24
 def get(self,rid,month,condition):
  if type(month)is not int or not 1<=month<=24 or condition not in ['B','C','D0','D1']:raise ValueError('Unsupported month/condition')
  return deepcopy(self.rows[rid,month])
 def environment(self,household,condition,*,reviewed_policy):
  # Explicit signed-off policy required; a candidate file is not a live contract.
  if reviewed_policy.get('record_id')!=household['record_id'] or reviewed_policy.get('status')!='REVIEWED':raise ValueError('Reviewed household policy required')
  return Environment(household,self.market,condition,reviewed_policy['ui_schedule'],[0]*24 if condition=='B' else reviewed_policy['payment_schedule'],reviewed_policy['expiry_D1'] if condition=='D1' else [None]*24,reviewed_policy['priority_caps'],self)
