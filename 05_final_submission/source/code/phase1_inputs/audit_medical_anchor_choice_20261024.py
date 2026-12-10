"""Offline medical revision audit; descriptive thresholds, no calls or fitting."""
import json, hashlib
from pathlib import Path
from collections import Counter
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'outputs/phase1_evaluation_v1/catboost_llm_a98_20261021'
DEST=OUT/'medical_anchor_audit_20261024'
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
def stats(v):
 a=np.asarray(v,float)
 return dict(mean=float(a.mean()),sd=float(a.std(ddof=1)) if len(a)>1 else None,median=float(np.median(a)),maximum=float(a.max())) if len(a) else None
def outcome(v):return 'improved' if v < -1 else 'worsened' if v>1 else 'unchanged'
def position(c,a,l):
 if abs(a-c)<=1:return 'anchors_coincide'
 if abs(l-c)<=1:return 'catboost_equal'
 if abs(l-a)<=1:return 'prior_equal'
 t=(l-c)/(a-c)
 return 'away_from_prior' if t<0 else 'between_cat_side' if t<.5 else 'between_prior_side' if t<=1 else 'beyond_prior'
def main():
 DEST.mkdir(exist_ok=True)
 prior=json.loads((OUT/'revision_audit_20261024/summary.json').read_text())
 for p,h in prior['hashes'].items():assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h
 rows=read(OUT/'revision_audit_20261024/cells_private.jsonl'); cells=[r for r in rows if r['item_key']=='healthcare'];ids=list(dict.fromkeys(r['case_id'] for r in cells));assert len(cells)==292 and len(ids)==98
 inputs={r['case_id']:r['model_input'] for r in read(OUT/'inputs.jsonl')}
 targets={r['case_id']:r['observed_output']['years'][0]['items']['healthcare'] for r in read(OUT/'targets.jsonl')}
 originals={(r['case_id'],r['repeat']):r['parsed']['prediction']['2023']['healthcare'] for r in read(OUT/'recovery3/results.jsonl') if r['status']=='PARSED'}
 for r in cells:
  x=inputs[r['case_id']]
  assert r['prediction']==originals[r['case_id'],r['repeat']]
  assert r['target']==targets[r['case_id']]
  assert r['anchor_nominal']==x['past_2022']['consumption']['items']['보건의료비']
  assert r['catboost']==x['통계모형예측']['항목별예측액']['보건의료비']
 for r in cells:
  c,a,l=r['catboost'],r['anchor_nominal'],r['prediction'];r.update(gap=abs(a-c),position=position(c,a,l),relative_position=None if abs(a-c)<=1 else (l-c)/(a-c),closer='prior' if abs(l-a)+1<abs(l-c) else 'catboost' if abs(l-c)+1<abs(l-a) else 'tie')
  r['large_toward_prior']=bool(abs(l-c)>=50000 and abs(l-a)<abs(c-a)-1 and abs(a-c)>1 and (l-c)/(a-c)>=.5)
 hh=[]
 for c in ids:
  z=[r for r in cells if r['case_id']==c];q=z[0];pred=[r['prediction'] for r in z];loss=[r['loss_delta'] for r in z]
  hh.append(dict(case_id=c,gap=q['gap'],prior=q['anchor_nominal'],catboost=q['catboost'],target=q['target'],repeats=len(z),mean_prediction=float(np.mean(pred)),repeat_sd=float(np.std(pred,ddof=1)),repeat_range=max(pred)-min(pred),loss_delta=float(np.mean(loss)),catboost_error=q['error_before'],assisted_error=float(np.mean([r['error_after'] for r in z])),prior_error=abs(q['anchor_nominal']-q['target']),ever_large_toward=any(r['large_toward_prior'] for r in z),all_large_toward=all(r['large_toward_prior'] for r in z),switch_closer=len({r['closer'] for r in z if r['closer']!='tie'})>1))
 def summary(hs):
  selected={r['case_id'] for r in hs};z=[r for r in cells if r['case_id'] in selected];w=sum(r['weight'] for r in z)
  if not hs:return {'households':0,'responses':0}
  return dict(households=len(hs),responses=len(z),catboost_mae=float(np.mean([r['catboost_error'] for r in hs])),assisted_mae=float(np.mean([r['assisted_error'] for r in hs])),prior_nominal_mae=float(np.mean([r['prior_error'] for r in hs])),delta=stats([r['loss_delta'] for r in hs]),household_outcomes=dict(Counter(outcome(r['loss_delta']) for r in hs)),positions=dict(Counter(r['position'] for r in z)),closer_raw_counts=dict(Counter(r['closer'] for r in z)),closer_household_weighted_fractions={k:sum(r['weight'] for r in z if r['closer']==k)/w for k in ['prior','catboost','tie']},repeat_sd=stats([r['repeat_sd'] for r in hs]),switch_closer_households=sum(r['switch_closer'] for r in hs),large_toward_draws=sum(r['large_toward_prior'] for r in z),ever_large_toward_households=sum(r['ever_large_toward'] for r in hs))
 report={'scope':'98 development households/292 available medical predictions; no exclusions, no paid calls; mean per-draw loss with equal household weighting','definitions':{'gap':'Absolute CatBoost minus 2022 nominal observed medical spending; matches model-facing decision anchor, not CPI-adjusted persistence benchmark','large_gap':'100000 KRW/month; also report >=50000 and >=200000; descriptive, not validated cutoffs','large_toward':'revision >=50000 KRW; distance to prior reduced >1 KRW; normalized position >=0.5 from CatBoost toward prior; overshoot allowed only if closer to prior than CatBoost was','position':'(LLM-CatBoost)/(prior-CatBoost): 0=CatBoost,1=prior; no ratio if gap<=1','outcome':'mean per-response absolute-error difference with ±1 KRW equivalence','repeat_sd':'Within-household sample SD of medical predictions; report distribution across households. Not between-household spending SD','limits':'Selection categories based on generated choices are descriptive, not causal. Prior maintenance is not itself a semantic error. No population inference.'},'all98':summary(hh),'complete96':summary([h for h in hh if h['repeats']==3]),'gap_bins':{},'gap_threshold_sensitivity':{},'choice_groups':{},'large_gap_choice_groups':{}}
 for name,lo,hi in [('under_10000',0,10000),('10000_to_50000',10000,50000),('50000_to_100000',50000,100000),('at_least_100000',100000,float('inf'))]:report['gap_bins'][name]=summary([h for h in hh if lo<=h['gap']<hi])
 for threshold in [50000,100000,200000]:report['gap_threshold_sensitivity'][str(threshold)]=summary([h for h in hh if h['gap']>=threshold])
 for name,pred in [('ever_large_toward',lambda h:h['ever_large_toward']),('never_large_toward',lambda h:not h['ever_large_toward']),('all_repeats_large_toward',lambda h:h['all_large_toward']),('some_repeats_large_toward',lambda h:h['ever_large_toward'] and not h['all_large_toward'])]:
  report['choice_groups'][name]=summary([h for h in hh if pred(h)])
  report['large_gap_choice_groups'][name]=summary([h for h in hh if pred(h) and h['gap']>=100000])
 z=[r for r in cells if r['large_toward_prior']];w=sum(r['weight'] for r in z)
 report['large_toward_response_outcomes']={'responses':len(z),'counts':dict(Counter(outcome(r['loss_delta']) for r in z)),'weighted_delta_conditional':sum(r['weight']*r['loss_delta'] for r in z)/w,'contribution_to_all98_medical_delta':sum(r['weight']*r['loss_delta'] for r in z)/98}
 sortedhh=sorted(hh,key=lambda r:r['loss_delta']);report['tail_contributions']={'largest_improvement_to_overall':sortedhh[0]['loss_delta']/98,'largest_deterioration_to_overall':sortedhh[-1]['loss_delta']/98,'all_other_households_to_overall':sum(r['loss_delta'] for r in sortedhh[1:-1])/98,'note':'Additive decomposition only; all households kept in official score'}
 assert np.isclose(report['all98']['assisted_mae'],prior['by_item']['보건의료비']['assisted_mae'])
 assert sum(v['households'] for v in report['gap_bins'].values())==98
 assert np.isclose(sum(v['delta']['mean']*v['households'] for v in report['gap_bins'].values())/98,report['all98']['delta']['mean'])
 assert np.isclose(sum(report['tail_contributions'][k] for k in ['largest_improvement_to_overall','largest_deterioration_to_overall','all_other_households_to_overall']),report['all98']['delta']['mean'])
 for name,data in [('cells_private',cells),('households_private',hh)]: (DEST/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
 text=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n';(DEST/'summary.json').write_text(text);(ROOT/'docs/evidence/medical_anchor_choice_2026_10_24.json').write_text(text)
 print(text)
if __name__=='__main__':main()
