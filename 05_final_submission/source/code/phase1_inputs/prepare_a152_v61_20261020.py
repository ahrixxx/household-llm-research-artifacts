"""Immutable A152 current-input migration + one-rule clarification, no API."""
from pathlib import Path
from copy import deepcopy
import json,hashlib,math
from household_decision_v2 import messages,synthetic,facts,score_prediction
from v6_format_recovery2_20261020 import parse
from korean_household_v2 import korean_view
from target_household_state_v1 import differences
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'outputs/phase1_evaluation_v1/v61_a152_20261020'
AUG=ROOT/'outputs/phase1_inputs/phase1a_education_development_augmented_20261020'
BASE=ROOT/'outputs/phase1a_consumption12_cases_v2_member_earnings'
V6=ROOT/'outputs/phase1_inputs/household_decision_v6_target_state_20261020/1a/korean_inputs.jsonl'
PROMPT=Path(__file__).with_name('household_decision_1a_v3_uncertainty.txt')
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def lines(p,rs):p.write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in rs))
def cid(r):return r['case_id']['case_id'] if isinstance(r['case_id'],dict) else r['case_id']
def main():
 if OUT.exists():raise FileExistsError('Immutable bundle')
 aug=read(AUG/'development_combined_inputs.jsonl');ids={r['case_id'] for r in aug};assert len(ids)==len(aug)==152
 old={cid(r):r['model_input'] for r in read(V6)};assert len(old)==98
 raw={r['case_id']:r['model_input'] for role in ['training','development'] for r in read(BASE/role/'inputs.jsonl') if r['case_id'] in ids};assert set(raw)==ids
 ref=json.loads((ROOT/'data/reference/klips_input_labels_20261020.json').read_text())
 # Normalize wording of baseline education to the already-run v6 contract.
 template=next(iter(old.values()))['household_at_2022_interview']['members'][0]['education_at_interview']
 inputs=[];jobs=[];keys=[];matched=0;summary_corrected=0
 new_prompt=PROMPT.read_text();old_prompt=PROMPT.with_name('household_decision_1a_v2_target_state.txt').read_text()
 addition='- 목표연도 지출은 예측 대상이므로 실제 발생 여부가 제공되지 않는 것이 정상이다. 직접적인 발생 정보의 부재만으로 지출 미발생을 단정하지 말고, 제공된 정보를 종합해 판단하라.\n'
 assert new_prompt.replace(addition,'',1)==old_prompt
 for r in aug:
  c=r['case_id'];source=r['model_input'];x=deepcopy(raw[c]);enriched={m['member_index']:m for m in source['household_at_2022_interview']['members']}
  for m in x['household_at_2022_interview']['members']:
   e=deepcopy(enriched[m['member_index']]['education_at_interview'])
   for k in ['observation_timing','interpretation']:e[k]=template[k]
   m['education_at_interview']=e
  x=korean_view(x,ref);x['목표연도 가구상태']=deepcopy(source['목표연도 가구상태'])
  before=deepcopy(x['household_at_2022_interview'])
  for member in before['members']:member['occupation']=member.get('occupation',member.get('occupation_ksco7'))
  x['목표연도 가구상태'][0]['기준과의 관측 차이']=differences(before,x['목표연도 가구상태'][0]['관측상태'])
  if c in old:
   left,right=deepcopy(x),deepcopy(old[c])
   summary_corrected+=left['목표연도 가구상태'][0]['기준과의 관측 차이']!=right['목표연도 가구상태'][0]['기준과의 관측 차이']
   for obj in [left,right]:del obj['목표연도 가구상태'][0]['기준과의 관측 차이']
   assert left==right, 'Latest v6 A98 observation mismatch';matched+=1
  assert x['target_year']==2023 and x['past_2022']['consumption']['reference_year']==2022
  def check(v):
   if isinstance(v,dict):
    assert not set(v)&{'pid','hhid','case_id','family','code','observed_output'}
    for z in v.values():check(z)
   elif isinstance(v,list):
    for z in v:check(z)
  check(x)
  ms=messages(x);ms[0]['content']=new_prompt
  assert json.loads(ms[1]['content'])['가구입력']==x
  p=parse(json.dumps(synthetic(x),ensure_ascii=False),x)
  assert all(p['facts_match'].values()) and not p['reference_errors'] and not p['judgment_structure_errors']
  assert all(all(v for k,v in z.items() if k not in ['year','item']) for z in p['direction_amount_checks'])
  inputs.append({'case_id':c,'cohort':'original98' if c in old else 'education54','model_input':x})
  keys.append({'case_id':c,'expected_facts':facts(x)})
  reserve=(len(json.dumps(ms,ensure_ascii=False).encode())+2048)*.3/1e6+32768*1.2/1e6
  jobs.append({'case_id':c,'messages':ms,'reserve':reserve})
 # Interleave original/added in initial4 so format gate covers both; fixed input-only hash.
 ordered=sorted(jobs,key=lambda j:hashlib.sha256(('a152-v61:'+j['case_id']).encode()).hexdigest())
 a=[j for j in ordered if j['case_id'] in old];b=[j for j in ordered if j['case_id'] not in old]
 first=[a[0],b[0],a[1],b[1]];firstids={j['case_id'] for j in first};ordered=first+[j for j in ordered if j['case_id'] not in firstids]
 jobs=[dict(j,repeat=rep) for rep in range(3) for j in ordered];assert len(jobs)==456
 targets=[{'case_id':r['case_id'],'observed_output':{'years':[r['observed_output']]}} for role in ['training','development'] for r in read(BASE/role/'targets.jsonl') if r['case_id'] in ids]
 assert {r['case_id'] for r in targets}==ids
 # Synthetic exact-label scoring checks locally, never inserted into requests.
 xs={r['case_id']:r['model_input'] for r in inputs}
 for r in targets:
  p={'prediction':{'2023':r['observed_output']['years'][0]['items']}}
  assert score_prediction(p,r['observed_output'],lambda _,y:1)[0]['item_mae_real2023']==0
 bound=sum(j['reserve'] for j in jobs);cap=math.ceil(bound)
 settings=dict(provider='deepseek',base_url='https://api.deepseek.com',model='deepseek-flash',temperature=None,max_output_tokens=32768,timeout_seconds=600,response_format='json_object',thinking_mode='enabled',reasoning_effort='high',max_calls=456,max_cost_usd=cap)
 OUT.mkdir();lines(OUT/'inputs.jsonl',inputs);lines(OUT/'targets.jsonl',targets);lines(OUT/'jobs.jsonl',jobs);lines(OUT/'fact_grading_keys.jsonl',keys);write(OUT/'settings.json',settings)
 sources=[AUG/'manifest.json',V6,PROMPT,BASE/'training/inputs.jsonl',BASE/'development/inputs.jsonl',BASE/'training/targets.jsonl',BASE/'development/targets.jsonl',Path(__file__)]
 report={'status':'PREFLIGHT_PASSED','version':'v6.1_A152','cases':152,'original_cases':98,'added_cases':54,'repetitions':3,'planned_calls':456,'reused_responses':0,'original98_observations_exact_v6_match':matched,'original98_derived_summaries_corrected':summary_corrected,'synthetic_item_checks':152*12,'synthetic_scoring_cases':152,'peak_no_cache_reservation_usd':bound,'cost_cap_usd':cap,'offpeak_no_cache_reservation_usd':bound/2,'price_source':'https://api-docs.deepseek.com/quick_start/pricing/','provider_version_documented':'DeepSeek-V4.1-Flash-1017','automatic_retries':0,'concurrency':4,'initial_gate':4,'cohort_scores_separate':True,'prompt_change':'One missing-evidence clarification only; output schema unchanged','sources':{str(p):sha(p) for p in sources},'files':{p.name:sha(p) for p in OUT.iterdir() if p.is_file()},'api_calls':0}
 write(OUT/'manifest.json',report);write(ROOT/'docs/evidence/v61_a152_preflight_2026_10_20.json',report);print(json.dumps({k:v for k,v in report.items() if k not in ['sources','files']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
