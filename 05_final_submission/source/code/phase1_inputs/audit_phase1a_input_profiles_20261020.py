"""Input-only descriptive audit of existing A split; no target reads/reallocation."""
from pathlib import Path
import json,hashlib
from collections import Counter
import numpy as np
ROOT=Path(__file__).resolve().parents[2];SRC=ROOT/'outputs/phase1a_consumption12_cases_v1'
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
links={r['case_id']:r for r in read(SRC/'private/linkage_and_quality.jsonl')}
cpi=json.loads((ROOT/'data/reference/cpi_annual_national_2020base_2005_2023.json').read_text())['index_by_year'];infl=cpi['2023']/cpi['2022']
def label(v):return v.get('label') if isinstance(v,dict) else None
def q(v):
 v=[z for z in v if z is not None];return {'n':len(v),'p10':float(np.quantile(v,.1)),'median':float(np.median(v)),'p90':float(np.quantile(v,.9))} if v else {'n':0}
def profile(rows):
 count=Counter();sizes=Counter();tenure=Counter();heads=Counter();headjobs=Counter();zero=Counter();vals={k:[] for k in ['head_age','income2022','income2023','consumption2022','deposit','income_change_real_percent']}
 for row in rows:
  x=row['model_input'];h=x['household_at_2022_interview'];members=h['members'];n=h['reported_household_size'];sizes[str(n)]+=1
  count['records']+=1;count['single_person']+=n==1
  ages=[m['age'] for m in members if m.get('age') is not None]
  count['has_under18']+=any(a<18 for a in ages);count['has_65plus']+=any(a>=65 for a in ages)
  count['no_observed_employed_member']+=not any(label(m.get('employment_status'))=='취업자' for m in members)
  head=[m for m in members if label(m.get('relationship_to_head'))=='가구주']
  if len(head)==1:
   m=head[0];vals['head_age'].append(m.get('age'));heads[label(m.get('employment_status')) or '미확인']+=1;headjobs[label(m.get('employment_position')) or '해당없음/미확인']+=1
  tenure[label(h.get('housing_tenure')) or '미확인']+=1
  for asset in ['bank_deposit','stocks_bonds_trusts']:
   a=h['assets'][asset]['amount_krw'];count[asset+'_missing']+=a is None;count[asset+'_zero']+=a==0
   if asset=='bank_deposit':vals['deposit'].append(a)
  i=x['past_2022']['income']['total_krw'];j=x['realized_2023_income']['total_krw']
  vals['income2022'].append(i);vals['income2023'].append(j)
  count['income2022_zero']+=i==0;count['income2023_zero']+=j==0
  if i>0:
   change=(j/(i*infl)-1)*100;vals['income_change_real_percent'].append(change)
   count['real_income_fall_over20pct']+=change< -20;count['real_income_rise_over20pct']+=change>20
  its=x['past_2022']['consumption']['items'];vals['consumption2022'].append(sum(its.values()));zero.update(k for k,v in its.items() if v==0)
  count['nonlabor_income2023_positive']+=any(v>0 for k,v in x['realized_2023_income']['components_krw'].items() if k!='labor')
 return {'counts':dict(count),'families':len({links[r['case_id']]['family'] for r in rows}), 'household_size':dict(sizes),'housing_tenure':dict(tenure),'head_employment':dict(heads),'head_position':dict(headjobs),'baseline_zero_by_item':dict(zero),'quantiles':{k:q(v) for k,v in vals.items()}}
profiles={};ids={};hashes={}
for role in ['training','development','evaluation']:
 p=SRC/role/'inputs.jsonl';rows=read(p);profiles[role]=profile(rows);ids[role]={r['case_id'] for r in rows};hashes[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
rag=read(SRC/'rag/general_cases.jsonl');ragids={r['case_id'] for r in rag}
report={'status':'INPUT_ONLY_DESCRIPTIVE_AUDIT','unit':'record-weighted, not survey-weighted or family-weighted; baseline amounts nominal2022', 'profiles':profiles,'rag_records':len(rag),'rag_case_ids_exact_training_match':ragids==ids['training'],'source_hashes':hashes,'target_files_read':False,'limitations':['Existing split, not final reallocation.','Baseline roster is interview2022; current v6 target-state enrichment exists for development98 only.','No observed employed member does not prove every member is unemployed.','Repeated linked-family households in training are not independent.','No full-pool jobloss event audit or historical exposure enumeration performed.']}
out=ROOT/'docs/evidence/phase1a_input_profiles_2026_10_20.json';out.write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps(report,ensure_ascii=False,indent=2))
