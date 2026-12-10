"""Hash-checked approved household schedules plus unchanged actual24 inputs."""
import json,hashlib
from phase2_actual24_adapter_20261112 import Actual24Inputs,ROOT
class FrozenInputs(Actual24Inputs):
 def __init__(self):
  super().__init__()
  self.policy_directory=ROOT/'outputs/phase2_policy700_frozen_20261112'
  self.policy_contract=json.loads((self.policy_directory/'contract.json').read_text())
  for n,d in self.policy_contract['payload_sha256'].items():
   if hashlib.sha256((self.policy_directory/n).read_bytes()).hexdigest()!=d:raise ValueError('Frozen policy hash mismatch')
  self.policies={r['record_id']:r for r in map(json.loads,(self.policy_directory/'policy_private.jsonl').read_text().splitlines())}
  assert len(self.policies)==700
 def environment(self,household,condition):
  return super().environment(household,condition,reviewed_policy=self.policies[household['record_id']])
