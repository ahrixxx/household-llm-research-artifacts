"""Selected development medical errors: source amounts and supplied evidence only."""
import json
from pathlib import Path
import pandas as pd
import a152_baselines_20261020 as a
b=a.b
rows=b.read(a.RUN/'inputs.jsonl');xs={r['case_id']:r['model_input'] for r in rows}
selected=json.loads((a.RUN/'analysis_completed/medical_top3_private.json').read_text())
links={r['case_id']:r for r in b.read(b.ROOT/'outputs/phase1a_consumption12_cases_v1/private/linkage_and_quality.jsonl')}
checks=[]
for w in [26,27]:
 p=b.ROOT/f'data/raw/klips_1_27차_stata/klips{w}h.dta';col=f'h{w}2318'
 with pd.read_stata(p,iterator=True) as rd:label=rd.variable_labels()[col]
 df=pd.read_stata(p,columns=[f'hhid{w}',col],convert_categoricals=False).set_index(f'hhid{w}')
 for r in selected:
  hid=int(links[r['case_id']]['source_households'][str(w)]);value=float(df.loc[hid,col]);expected=r['baseline_nominal'] if w==26 else r['actual2023'];assert value*10000==expected
  checks.append({'label':r['label'],'year':w+1996,'source_value_times10000_matches':True})
 print('verified wave',w,'label',label)
for r in selected:
 x=xs[r['case_id']]
 r['input_2022_income']=x['past_2022']['income']
 r['review']={'direct_medical_event_supplied':False,'baseline_healthcare_correctly_cited':all(any(v['경로']=='/past_2022/consumption/items/보건의료비' and v['값']==r['baseline_nominal'] for v in j['관측근거']) for j in r['judgments']),'no_observed_household_state_changes':not x['목표연도 가구상태'][0]['기준과의 관측 차이']['관측값 차이'],'interpretation':'No direct treatment/recovery evidence. Repeated explanation connects missing change evidence to persistence; one draw applies unsupported numeric age adjustment. Actual causal reason for spending decline remains unknown.'}
b.save(a.RUN/'analysis_completed/medical_top3_private.json',selected)
summary={'scope':'Three development households selected for greatest LLM-minus-median-regression healthcare absolute-error gap, not largest LLM errors across all households. Three draws each. Outcome-selected exploratory review.','cases':3,'responses':9,'raw_amount_checks':len(checks),'raw_amount_checks_passed':all(c['source_value_times10000_matches'] for c in checks),'source_fields':['h262318','h272318'],'unit':'Source10,000 KRW monthly average; request nominal KRW monthly average; scoringreal2023','observed_patterns':{'nominal_maintain':6,'small_increase':3,'decrease':0,'actual_decrease_cases':3,'no_selected_household_state_changes_cases':3,'direct_health_treatment_inputs_cases':0},'interpretation':['Supplied prior amount/ages correctly read in reviewed rationale; not a demonstrated unit or arithmetic error.','Reasons repeatedly use absence of observed medical change to justify persistence.','Numerical age increases are assumptions, not estimated medical effects.','Missing medical-event evidence means actual decreases cannot be identified with certainty from supplied inputs.','Earlier high spending may be transient or persistent; source data alone here does not identify cause.','Regression closer on these selected cases is not evidence it knew treatment ended.','No households removed, no prompt changes or new calls.'], 'private_details':'outputs/phase1_evaluation_v1/v61_a152_20261020/analysis_completed/medical_top3_private.json'}
b.save(b.ROOT/'docs/evidence/medical_top3_review_2026_10_21.json',summary)
print('PASS6source checks,9rationales reviewed;no new calls')
