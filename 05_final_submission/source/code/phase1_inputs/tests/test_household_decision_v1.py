"""Exercise shared numeric/diagnostic contract on both task schemas."""
import json
from pathlib import Path
import test_direction_amount_v1 as previous
import household_decision_v1 as current
for name in ['parse','synthetic','describe_repeats','ITEMS','score_prediction']:
 setattr(previous,name,getattr(current,name))
class TaskB(previous.Tests):
 pass
class TaskA(previous.Tests):
 @classmethod
 def setUpClass(cls):
  p=Path(__file__).resolve().parents[3]/'outputs/phase1_inputs/korean_view_v1_20261020/1a_household_views.jsonl'
  with p.open() as f:cls.x=json.loads(f.readline())['household_input']
