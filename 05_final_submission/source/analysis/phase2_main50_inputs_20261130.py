"""Offline/injected shared factory; no provider or paid launch interface."""
from pathlib import Path
import json
from phase2_housing_adapter_20261117 import HousingInputs,ROOT
from phase2_integrated_v24.environment import Environment as BaseEnvironment
from phase2_integrated_v53.environment import Environment
from phase2_etf_bridge_20261119 import Information

def environments():
 inputs=HousingInputs()
 read=lambda p:[json.loads(x) for x in p.read_text().splitlines()]
 households={h['record_id']:h for h in read(ROOT/'outputs/phase2_main700_frozen_20261112/roster_private.jsonl')}
 for profile in read(ROOT/'outputs/phase2_main50_inputs_20261130/profiles_private.jsonl'):
  h=households[profile['record_id']];p=inputs.policies[h['record_id']]
  for c in ['B','C','D0','D1']:
   e=BaseEnvironment(h,inputs.market,c,p['ui_schedule'],p['payment_schedules_by_condition'][c],p['expiry_D1'] if c=='D1' else [None]*24,p['priority_caps'],inputs)
   e=Environment.wrap(e,Information())
   yield profile['pilot_id'],c,e.public_profile(profile['profile']),e

