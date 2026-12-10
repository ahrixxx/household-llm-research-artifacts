"""Upgrade all852 current requests, preserve household inputs and targets exactly."""
from pathlib import Path
import hashlib,json,shutil
from korean_direction_amount_v1 import messages,facts,parse,synthetic,score_prediction
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'outputs/phase1_inputs/fullpool_wage_korean_v3_review_excluded_20261020'
OUT=ROOT/'outputs/phase1_inputs/fullpool_wage_korean_v4_direction_amount_20261020'
PUBLIC=ROOT/'docs/evidence/fullpool_wage_korean_v4_direction_amount_2026_10_20.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def main():
 if OUT.exists() or PUBLIC.exists():raise FileExistsError('Immutable version')
 prior=json.loads((SOURCE/'manifest.json').read_text())
 for n,h in prior['files'].items():assert sha(SOURCE/n)==h
 xs=read(SOURCE/'korean_inputs.jsonl');ts={r['case_id']:r['observed_output'] for r in read(SOURCE/'targets.jsonl')};keys={r['case_id']:r['expected_facts'] for r in read(SOURCE/'fact_grading_keys.jsonl')}
 requests=[];itemchecks=0;yearchecks=0
 for r in xs:
  cid=r['case_id'];x=r['model_input'];assert facts(x)==keys[cid]
  ms=messages(x);assert json.loads(ms[1]['content'])['가구입력']==x
  assert all(s not in ms[0]['content'] for s in ['지출확률','양수지출평균','소비중앙값'])
  pred=parse(json.dumps(synthetic(x),ensure_ascii=False),x)
  assert all(pred['facts_match'].values()) and not pred['reference_errors'] and not pred['judgment_structure_errors']
  assert all(all(v for k,v in c.items() if k not in ['year','item']) for c in pred['direction_amount_checks'])
  sc=score_prediction(pred,ts[cid],lambda _,y:1)
  yearchecks+=len(sc);itemchecks+=len(pred['direction_amount_checks']);requests.append({'case_id':cid,'messages':ms})
 assert len(requests)==852 and yearchecks==1037 and itemchecks==12444
 OUT.mkdir()
 names=['internal_inputs.jsonl','korean_inputs.jsonl','targets.jsonl','fact_grading_keys.jsonl','private_linkage.jsonl','excluded_case_ids_private.json']
 for n in names:shutil.copyfile(SOURCE/n,OUT/n);assert sha(SOURCE/n)==sha(OUT/n)
 (OUT/'requests.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in requests))
 sources={str(SOURCE/n):sha(SOURCE/n) for n in names+['requests.jsonl','manifest.json']}
 for n in ['korean_direction_amount_v1.py','korean_direction_amount_system_v1.txt','korean_contract_v2.py','korean_household_v2.py','prepare_direction_amount_v4_20261020.py']:
  p=Path(__file__).with_name(n);sources[str(p)]=sha(p)
 report={'status':'DIRECTION_AMOUNT_POINT_ESTIMATE_PREPARED_NO_API','families':757,'events':852,'target_years':1037,'item_year_checks':12444,'household_inputs_and_targets_byte_identical':True,'output':'One final point amount per item/year, structured facts/uncertainty/direction/reason/signed change/reason/anchor','removed_output_fields':['지출확률','양수지출평균','소비중앙값','통합 짧은설명'],'facts_fields':17,'api_calls':0,'split_assigned':False,'repetitions_assigned':False,'repeat_aggregation':'Descriptive mean/median/SD helper only; no primary repeat aggregation choice changed.','sources':sources,'files':{p.name:sha(p) for p in OUT.iterdir()},'limitations':['Not isolated CoT effect: distributional output request also changed.','Brief structured judgments, not proof of private reasoning or factual information use.','Nominal direction/change relative to Y-1; real CPI-adjusted change can differ.','Diagnostic mismatches retained, not repaired or automatically retried.']}
 for p,h in sources.items():assert sha(Path(p))==h
 (OUT/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');PUBLIC.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({k:v for k,v in report.items() if k not in ['sources','files']},ensure_ascii=False))
if __name__=='__main__':main()
