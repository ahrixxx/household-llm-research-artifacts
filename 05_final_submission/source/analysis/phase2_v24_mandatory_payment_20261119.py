"""Offline/injected shared factory; no provider or paid launch interface."""
from pathlib import Path
import json
from phase2_housing_adapter_20261117 import HousingInputs,ROOT
from phase2_integrated_v24.environment import Environment
from phase2_integrated_v24.engine import MonthlyEngine,EngineConfig

def environments():
 inputs=HousingInputs()
 read=lambda p:[json.loads(x) for x in p.read_text().splitlines()]
 households={h['record_id']:h for h in read(ROOT/'outputs/phase2_main700_frozen_20261112/roster_private.jsonl')}
 for profile in read(ROOT/'outputs/phase2_mini8_preflight_20261112/profiles_private.jsonl'):
  h=households[profile['record_id']];p=inputs.policies[h['record_id']]
  for c in ['B','C','D0','D1']:
   e=Environment(h,inputs.market,c,p['ui_schedule'],p['payment_schedules_by_condition'][c],p['expiry_D1'] if c=='D1' else [None]*24,p['priority_caps'],inputs)
   yield profile['pilot_id'],c,profile['profile'],e

def build_paths(root,model_factory):
 """Inject a synthetic model for verification; does not approve a paid experiment."""
 paths=[]
 for pid,c,pf,e in environments():
  ns=dict(household=pid,condition=c,repeat=0)
  model=model_factory(ns)
  engine=MonthlyEngine(Path(root)/'records_v24',ns,pf,e.initial_state(),EngineConfig.study(24),e,model)
  paths.append((pid,c,engine,e))
 return paths
