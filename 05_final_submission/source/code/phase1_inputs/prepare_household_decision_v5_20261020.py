"""Offline A/B decision-role requests. Never calls an API or changes old bundles."""
from pathlib import Path
import json,hashlib,shutil
from household_decision_v1 import messages,facts,synthetic,parse
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'outputs/phase1_inputs/household_decision_v5_20261020'
B=ROOT/'outputs/phase1_inputs/fullpool_wage_korean_v4_direction_amount_20261020'
A=ROOT/'outputs/phase1_inputs/korean_view_v1_20261020/1a_household_views.jsonl'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def main():
 if OUT.exists():raise FileExistsError('Immutable bundle')
 sources={str(A):sha(A),**{str(p):sha(p) for p in B.iterdir() if p.is_file()}}
 for p in Path(__file__).parent.glob('household_decision*'):sources[str(p.resolve())]=sha(p)
 sources[str(Path(__file__).resolve())]=sha(Path(__file__))
 rows={'1a':[{'case_id':r['key'],'model_input':r['household_input']} for r in map(json.loads,A.read_text().splitlines())],'1b':list(map(json.loads,(B/'korean_inputs.jsonl').read_text().splitlines()))}
 report={}
 OUT.mkdir()
 for task,rs in rows.items():
  dest=OUT/task;dest.mkdir();req=[];keys=[];checks=0
  for r in rs:
   x=r['model_input'];ms=messages(x);assert json.loads(ms[1]['content'])['가구입력']==x
   assert ms[0]['content'].startswith('당신은 아래 가구의 전체 소비 의사결정을 대리')
   pred=parse(json.dumps(synthetic(x),ensure_ascii=False),x)
   assert all(pred['facts_match'].values()) and not pred['reference_errors'] and not pred['judgment_structure_errors']
   assert all(all(v for k,v in c.items() if k not in ['year','item']) for c in pred['direction_amount_checks'])
   checks+=len(pred['direction_amount_checks'])
   req.append({'case_id':r['case_id'],'messages':ms});keys.append({'case_id':r['case_id'],'expected_facts':facts(x)})
  for name,data in [('requests',req),('korean_inputs',rs),('fact_grading_keys',keys)]:
   (dest/f'{name}.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in data))
  report[task]={'requests':len(req),'synthetic_item_checks':checks,'fact_fields':len(facts(rs[0]['model_input']))}
 assert report['1a']['requests']==98 and report['1b']['requests']==852
 for n in ['targets.jsonl','internal_inputs.jsonl','private_linkage.jsonl','excluded_case_ids_private.json']:
  shutil.copyfile(B/n,OUT/'1b'/n);assert sha(B/n)==sha(OUT/'1b'/n)
 assert sha(B/'korean_inputs.jsonl')==sha(OUT/'1b/korean_inputs.jsonl')
 for p,h in sources.items():assert sha(Path(p))==h
 result={'status':'OFFLINE_PREPARED_USER_HOLD_NO_API','tasks':report,'sources':sources,'api_calls':0,'split_assigned':False,'repetitions_assigned':False,'notes':['Both tasks use household-wide decision proxy and conditional realized-information framing.','A: existing98 development Korean views, one target year; no new final sample or targets read/copied.','B: unchanged852 event inputs/targets from v4; Y-1 anchor.','A output upgraded from historical distribution contract to point/direction/amount; not isolated role-effect comparison.','B output contract unchanged; source citation wording clarified.','Synthetic checks verify contract only, not actual LLM performance.'],'files':{str(p.relative_to(OUT)):sha(p) for p in OUT.rglob('*') if p.is_file()}}
 dump(OUT/'manifest.json',result);dump(ROOT/'docs/evidence/household_decision_v5_2026_10_20.json',result)
 print(json.dumps({'tasks':report,'api_calls':0},ensure_ascii=False))
if __name__=='__main__':main()
