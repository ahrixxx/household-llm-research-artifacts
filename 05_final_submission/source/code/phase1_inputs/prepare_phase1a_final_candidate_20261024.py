"""Offline A1000 candidate only. Never reads final targets, calls APIs, or fits models."""
import json, hashlib
from pathlib import Path
from copy import deepcopy
from collections import Counter
import numpy as np
import pandas as pd
import joblib
import a152_baselines_20261020 as a
from prepare_a152_v61_20261020 import korean_view,differences
from household_decision_v2 import messages,synthetic,parse,ITEMS
from kr_consumption_validation_data import Groups,digest
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'outputs/phase1_evaluation_v1/final_a1000_candidate_20261024'
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def lines(p,x):p.write_text(''.join(json.dumps(v,ensure_ascii=False,allow_nan=False)+'\n' for v in x))
def main():
 assert not OUT.exists(),'Preserve existing candidate'
 state=ROOT/'outputs/phase1_inputs/phase1a_all_target_states_20261020/evaluation/enriched_inputs.jsonl'
 rawpath=ROOT/'outputs/phase1a_consumption12_cases_v2_member_earnings/evaluation/inputs.jsonl'
 devpath=a.RUN/'inputs.jsonl';splitpath=a.OUT/'split_private.jsonl'
 state_rows=read(state);raw={r['case_id']:r['model_input'] for r in read(rawpath)};dev=read(devpath);roles=read(splitpath)
 assert len(state_rows)==len(raw)==1000 and {r['case_id'] for r in state_rows}==set(raw)
 assert not set(raw)&{r['case_id'] for r in roles}
 # Rebuild full27-wave family connectivity from ID columns only, same algorithm as saved training audit.
 groups=Groups();first={};nodes=set()
 for w in range(1,28):
  s=f'{w:02}';hp=ROOT/f'data/raw/klips_1_27차_stata/klips{s}h.dta';pp=ROOT/f'data/raw/klips_1_27차_stata/klips{s}p.dta'
  with pd.read_stata(hp,iterator=True) as rd:cols=[c for c in rd.variable_labels() if c.startswith('hhid') and c[4:].isdigit()]
  for r in pd.read_stata(hp,columns=cols,convert_categoricals=False).to_dict('records'):
   hid=r.get(f'hhid{s}')
   if pd.isna(hid) or hid<=0:continue
   n=f'{s}:{int(hid)}';groups.root(n)
   if w==27:nodes.add(n)
   for c in cols:
    if pd.notna(r[c]) and r[c]>0:groups.join(n,f'{c[4:]}:{int(r[c])}')
  for r in pd.read_stata(pp,columns=['pid',f'hhid{s}'],convert_categoricals=False).to_dict('records'):
   pid,hid=r['pid'],r[f'hhid{s}']
   if pd.notna(pid) and pid>0 and pd.notna(hid) and hid>0:
    n=f'{s}:{int(hid)}';groups.join(n,first.setdefault(int(pid),n))
 fm={digest(n):groups.root(n) for n in nodes};linkpath=ROOT/'outputs/phase1a_consumption12_cases_v1/private/linkage_and_quality.jsonl'
 links={r['case_id']:r for r in read(linkpath)};family={c:fm[v['record_id']] for c,v in links.items()}
 for r in roles:assert family[r['case_id']]==r['family']
 evalfamilies={family[c] for c in raw};trainfamilies={r['family'] for r in roles if r['role']=='training'};devfamilies={r['family'] for r in roles if r['role']=='query'}
 assert len(evalfamilies)==1000 and not evalfamilies&(trainfamilies|devfamilies)
 refpath=ROOT/'data/reference/klips_input_labels_20261020.json';ref=json.loads(refpath.read_text());template=dev[0]['model_input']['household_at_2022_interview']['members'][0]['education_at_interview']
 def migrate(c,source):
  x=deepcopy(raw[c]);members={m['member_index']:m for m in source['household_at_2022_interview']['members']}
  for m in x['household_at_2022_interview']['members']:
   e=deepcopy(members[m['member_index']]['education_at_interview'])
   for k in ['observation_timing','interpretation']:e[k]=template[k]
   m['education_at_interview']=e
  x=korean_view(x,ref);x['목표연도 가구상태']=deepcopy(source['목표연도 가구상태']);before=deepcopy(x['household_at_2022_interview'])
  for m in before['members']:m['occupation']=m.get('occupation',m.get('occupation_ksco7'))
  x['목표연도 가구상태'][0]['기준과의 관측 차이']=differences(before,x['목표연도 가구상태'][0]['관측상태'])
  return x
 inputs=[dict(case_id=r['case_id'],model_input=migrate(r['case_id'],r['model_input'])) for r in state_rows]
 promptpath=Path(__file__).with_name('household_decision_1a_v3_uncertainty.txt');addpath=Path(__file__).with_name('household_decision_1a_catboost_addendum_v1.txt')
 prompt=promptpath.read_text();addition=addpath.read_text();modelpath=a.OUT/'catboost_mae/model_private.joblib'
 model=joblib.load(modelpath)
 # Reproduce all saved development predictions before applying model to candidate inputs.
 old=read(a.OUT/'catboost_mae/predictions_private.jsonl');oldmap={r['case_id']:r['prediction_real2023'] for r in old}
 dp=np.maximum(model.predict([a.feature(r['model_input'],2023) for r in dev])*10000,0)
 assert np.allclose(dp,np.array([oldmap[r['case_id']] for r in dev]),rtol=0,atol=1e-6)
 pred=np.maximum(model.predict([a.feature(r['model_input'],2023) for r in inputs])*10000,0)
 assert pred.shape==(1000,12) and np.isfinite(pred).all()
 bundles={k:[] for k in ['llm_v61','catboost_llm']}
 for r,values in zip(inputs,pred):
  for arm in bundles:
   x=deepcopy(r['model_input'])
   if arm=='catboost_llm':x['통계모형예측']={'모형':'CatBoost','평가연도':2023,'단위':'2023년 명목 원/월평균 (2023년 실질가격과 동일)','의미':'관측값이나 정답이 아닌 별도 학습자료 기반 예측','항목별예측액':dict(zip(ITEMS.values(),values.tolist()))}
   ms=messages(x);ms[0]['content']=prompt+('\n'+addition if arm=='catboost_llm' else '')
   check=parse(json.dumps(synthetic(x),ensure_ascii=False),x)
   assert all(check['facts_match'].values()) and not check['reference_errors'] and not check['judgment_structure_errors']
   assert all(all(v for k,v in t.items() if k not in ['year','item']) for t in check['direction_amount_checks'])
   bundles[arm].append(dict(case_id=r['case_id'],arm=arm,messages=ms))
 # No repeats/reserves/runner settings: these are request templates, not executable jobs.
 OUT.mkdir();lines(OUT/'inputs.jsonl',inputs)
 for arm,rs in bundles.items():lines(OUT/f'{arm}_request_templates_private.jsonl',rs)
 lines(OUT/'catboost_predictions_private.jsonl',[dict(case_id=r['case_id'],prediction_real2023=v.tolist()) for r,v in zip(inputs,pred)])
 lines(OUT/'family_audit_private.jsonl',[dict(case_id=c,family=family[c],role='candidate_evaluation') for c in raw])
 sources=[state,rawpath,devpath,splitpath,linkpath,refpath,promptpath,addpath,modelpath,a.OUT/'catboost_mae/fit_report.json',Path(__file__)]
 report={'status':'INPUT_AND_TEMPLATE_CANDIDATE_PASSED_NOT_LAUNCH_READY','candidate_cases':1000,'candidate_families':1000,'training_cases':sum(r['role']=='training' for r in roles),'training_families':len(trainfamilies),'development_cases':len(dev),'evaluation_training_family_overlap':0,'evaluation_development_family_overlap':0,'family_connectivity_waves':27,'final_targets_opened':False,'model_refit':False,'development_catboost_predictions_reproduced':152,'synthetic_requests_checked':2000,'synthetic_item_checks':24000,'llm_arms':['llm_v61','catboost_llm'],'repeats':None,'request_counts_options':{'3':6000,'5':10000},'api_calls':0,'launch_authorized':False,'remaining':['User repetition choice and final sample confirmation','Full historical cross-task label exposure and phase2 family audit; historical A26/B-training exception must remain visible','Other fixed statistical baselines inference and synthetic scorer integration','Saved model/provider version and current pricing check before budget proposal','Freeze missing-response/common-case plus all-available scoring, multiplicity and semantic-review sampling','Explicit launch approval after final manifest and cost are reviewable'],'sources':{str(p.relative_to(ROOT)):sha(p) for p in sources},'files':{p.name:sha(p) for p in OUT.iterdir()}}
 save(OUT/'manifest.json',report);save(ROOT/'docs/evidence/phase1a_final_candidate_2026_10_24.json',report)
 print(json.dumps({k:v for k,v in report.items() if k not in ['sources','files']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
