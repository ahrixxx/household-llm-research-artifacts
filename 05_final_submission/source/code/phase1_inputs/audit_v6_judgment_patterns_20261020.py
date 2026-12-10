"""Post-hoc output-pattern audit; keywords are not semantic or causal verdicts. Private rows stay outputs."""
import sys,json,hashlib
from pathlib import Path
from collections import Counter
import numpy as np
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'code/phase1_inputs'))
from household_decision_v2 import anchor,ITEMS
from v6_format_recovery2_20261020 import parse
p=root/'outputs/phase1_evaluation_v1/v6_b120_20261020'
def read(n):return [json.loads(l) for l in (p/n).read_text().splitlines()]
xs={r['case_id']:r['model_input'] for r in read('inputs.jsonl')};ys={r['case_id']:r['observed_output'] for r in read('targets.jsonl')}
jobs=read('jobs.jsonl');systems={j['messages'][0]['content'] for j in jobs};prompt=(root/'code/phase1_inputs/household_decision_1b_v2_target_state.txt').read_text();print('prompt_match',len(systems),all(s.strip()==prompt.strip() for s in systems))
cpi=json.loads((root/'data/reference/cpi_annual_national_2020base_2005_2023.json').read_text())['index_by_year'];f=lambda y:cpi['2023']/cpi[str(y)]
rows=[r for d in ['live','recovery1','recovery2'] for r in read(d+'/results.jsonl')]
parsed={(r['case_id'],r['repeat']):parse(r['provider']['response']['text'],xs[r['case_id']]) for r in rows}
counts=Counter();themes=Counter();peritem={v:Counter() for v in ITEMS.values()};records=[];examples=[]
for cid,x in xs.items():
 a=anchor(x);by=a['reference_year'];inc=next(v['income']['total_krw'] for v in x['past_observations'] if v['reference_year']==by)
 for y in x['target_years']:
  act=next(v['items'] for v in ys[cid]['years'] if v['reference_year']==y)
  income=next(v['total_krw'] for v in x['supplied_realized_household_income'] if v['reference_year']==y)
  base=sum(a['items'].values()); predictions=[]
  for rep in range(3):
   its=parsed[cid,rep]['reported_judgments'][str(y)];total=0
   for k,label in ITEMS.items():
    z=its[label];b=a['items'][label];v=parsed[cid,rep]['prediction'][str(y)][k];total+=v
    direction='decrease' if v<b else 'increase' if v>b else 'maintain'
    counts[direction]+=1;peritem[label][direction]+=1
    counts['total']+=1
    if b==0:
     counts['base_zero']+=1;counts['base_zero_prediction_zero']+=v==0
     counts['base_zero_actual_positive']+=act[k]>0
     counts['base_zero_actual_positive_prediction_zero']+=(act[k]>0 and v==0)
    if v==b and v*f(y)<b*f(by):counts['nominal_maintain_real_decrease']+=1
    reason=str(z.get('방향판단근거',''))+' '+str(z.get('크기판단근거',''))
    for name,terms in {'jobloss':['퇴직','실직','미취업'], 'uncertainty':['불확실','미확인'], 'assumed':['가정','판단'], 'essential':['필수'], 'discretionary':['재량','선택적'], 'prices':['물가','인플레이션','가격 상승'], 'assets':['예금','자산','저축'], 'no_evidence':['근거가 없','근거는 없','근거가 제한','근거는 제한','근거가 부족','근거는 부족']}.items():
     if any(t in reason for t in terms):themes[name]+=1
    if rep==0:
     examples.append({'case_id':cid,'year':y,'item':label,'base':b,'pred':v,'actual':act[k],'reason':reason,'income_ratio':income/inc if inc else None})
   predictions.append(total)
  records.append({'case_id':cid,'year':y,'income_real_direction':np.sign(income*f(y)-inc*f(by)).item(), 'pred_real_delta':float(np.mean(predictions)*f(y)-base*f(by)), 'actual_real_delta':sum(act.values())*f(y)-base*f(by),'nominal_pred_delta':float(np.mean(predictions)-base),'inflation_hold_delta':base*(f(y)-f(by))})
report={'prompt_system_exact_match':all(s.strip()==prompt.strip() for s in systems),'counts':dict(counts),'item_directions':{k:dict(v) for k,v in peritem.items()},'reason_keyword_presence_NOT_semantic_verdict':dict(themes),'caseyears':len(records)}
for d in [-1,0,1]:
 rs=[r for r in records if r['income_real_direction']==d];report['income_direction_'+str(d)]={'records':len(rs),'pred_decrease':sum(r['pred_real_delta']<0 for r in rs),'actual_increase':sum(r['actual_real_delta']>0 for r in rs)}
for key in ['pred_real_delta','actual_real_delta','inflation_hold_delta']:
 report['family_weighted_'+key]=float(np.mean([np.mean([r[key] for r in records if r['case_id']==cid]) for cid in xs]))
print(json.dumps(report,ensure_ascii=False,indent=2))
(p/'analysis/reasoning_audit_private.json').write_text(json.dumps({'aggregate':report,'records':records,'examples':examples},ensure_ascii=False,indent=2))
(root/'docs/evidence/v6_reasoning_audit_2026_10_20.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
