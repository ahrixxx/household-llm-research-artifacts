"""User-authorized event-level exclusion, no family-wide removal or model calls."""
from pathlib import Path
import json,hashlib
from korean_contract_v2 import facts,parse,synthetic
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'outputs/phase1_inputs/fullpool_wage_korean_v2_20261020'
OUT=ROOT/'outputs/phase1_inputs/fullpool_wage_korean_v3_review_excluded_20261020'
PUBLIC=ROOT/'docs/evidence/fullpool_wage_korean_v3_review_excluded_2026_10_20.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def main():
 if OUT.exists() or PUBLIC.exists():raise FileExistsError('Preserve version')
 manifest=json.loads((SOURCE/'manifest.json').read_text())
 for n,h in manifest['files'].items():assert sha(SOURCE/n)==h
 review=SOURCE/'review_case_ids_private.json';excluded=set(json.loads(review.read_text()));assert len(excluded)==110
 names=['internal_inputs','korean_inputs','requests','targets','fact_grading_keys','private_linkage']
 original={n:read(SOURCE/(n+'.jsonl')) for n in names}
 allids={r['case_id'] for r in original['korean_inputs']};assert len(allids)==962 and excluded<=allids
 kept=allids-excluded;assert len(kept)==852
 result={}
 for n,rows in original.items():
  assert len(rows)==len({r['case_id'] for r in rows})==962 and {r['case_id'] for r in rows}==allids
  result[n]=[r for r in rows if r['case_id'] in kept]
  assert len(result[n])==852
 targets={r['case_id']:r for r in result['targets']};requests={r['case_id']:r for r in result['requests']};keys={r['case_id']:r for r in result['fact_grading_keys']}
 for r in result['korean_inputs']:
  cid=r['case_id'];x=r['model_input'];assert x['입력 완비 상태']['검토 항목']==[]
  assert '미확인(분류명 확인 필요)' not in json.dumps(x,ensure_ascii=False)
  assert json.loads(requests[cid]['messages'][1]['content'])['가구입력']==x
  assert keys[cid]['expected_facts']==facts(x)
  assert {b['reference_year'] for b in targets[cid]['observed_output']['years']}==set(x['target_years'])
  check=parse(json.dumps(synthetic(x),ensure_ascii=False),x);assert all(check['facts_match'].values()) and not check['reference_errors']
 def counts(rows):return {'events':len(rows),'family_groups':len({r['family'] for r in rows}),'target_year_records':sum(len(r['selected_target_years']) for r in rows),'unique_family_target_years':len({(r['family'],y) for r in rows for y in r['selected_target_years']})}
 before=counts(original['private_linkage']);after=counts(result['private_linkage']);removed=counts([r for r in original['private_linkage'] if r['case_id'] in excluded]);shared=len({r['family'] for r in original['private_linkage'] if r['case_id'] in excluded}&{r['family'] for r in result['private_linkage']})
 OUT.mkdir()
 for n,rows in result.items():(OUT/(n+'.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in rows))
 (OUT/'excluded_case_ids_private.json').write_text(json.dumps(sorted(excluded))+'\n')
 sources={str(SOURCE/(n+'.jsonl')):sha(SOURCE/(n+'.jsonl')) for n in names};sources.update({str(review):sha(review),str(SOURCE/'manifest.json'):sha(SOURCE/'manifest.json'),str(Path(__file__)):sha(Path(__file__))})
 report={'status':'USER_APPROVED_110_EVENT_EXCLUSION_COMPLETE','before':before,'after':after,'removed':removed,'families_with_both_removed_and_kept_events':shared,'source_hashes':sources,'files':{p.name:sha(p) for p in OUT.iterdir()},'synthetic_checks':852,'api_calls':0,'original_unchanged':True,'splits_assigned':False,'repeats_assigned':False,'rule':'Exclude exactly110 reviewed event IDs, all associated targets; retain other events from same family. No outcomes used in exclusion.','scope_note':'These three input-quality issues removed; not blanket certification of all fields or final allocation boundaries.'}
 (OUT/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');PUBLIC.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 for p,h in sources.items():assert sha(Path(p))==h
 print(json.dumps({k:report[k] for k in ['before','after','removed','families_with_both_removed_and_kept_events','synthetic_checks','api_calls']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
