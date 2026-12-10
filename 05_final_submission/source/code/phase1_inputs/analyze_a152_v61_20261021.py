"""Offline matched A152 analysis; raw responses stay local; no API calls."""
import json,hashlib
from pathlib import Path
from collections import Counter
import numpy as np
import a152_baselines_20261020 as a
b=a.b;RUN=a.RUN;OUT=RUN/'analysis_completed';OUT.mkdir(exist_ok=True)
def analyze():
 qs=b.read(RUN/'inputs.jsonl');rs=b.read(RUN/'recovery5/results.jsonl');jobs=b.read(RUN/'jobs.jsonl');ds=b.read(RUN/'recovery5/dispatch.jsonl');key=lambda z:(z['case_id'],z['repeat']);jm={key(j):j for j in jobs}
 assert len(rs)==len(ds)==len(jm)==456 and len({key(z) for z in rs})==456 and {key(z) for z in rs}==set(jm)
 for z in ds:assert z['request_sha256']==hashlib.sha256(json.dumps(jm[key(z)],sort_keys=True).encode()).hexdigest()
 ys={r['case_id']:np.array([r['observed_output']['years'][0]['items'][k] for k in b.ITEMS]) for r in b.read(RUN/'targets.jsonl')}
 anchors={r['case_id']:np.array([b.anchor(r['model_input'])['items'][b.ITEMS[k]]*b.factor(2022) for k in b.ITEMS]) for r in qs}
 draws={}
 for r in rs:
  if r['status']=='PARSED':draws.setdefault(r['case_id'],{})[r['repeat']]=np.array([r['parsed']['prediction']['2023'][k] for k in b.ITEMS])
 predictions={'persistence':anchors};used=[]
 for n in a.MODELS:
  p=a.OUT/n/'predictions_private.jsonl'
  if (a.OUT/n/'fit_report.json').exists():
   predictions[n]={r['case_id']:np.array(r['prediction_real2023']) for r in b.read(p)};used.append(p)
 cohorts={};private={}
 for co in ['original98','education54']:
  allids=[r['case_id'] for r in qs if r['cohort']==co];ids=[c for c in allids if len(draws.get(c,{}))==3]
  Y=np.array([ys[c] for c in ids]);A=np.array([anchors[c] for c in ids]);L=np.array([[draws[c][j] for j in range(3)] for c in ids]);actual_delta=Y-A
  llmloss=abs(L-Y[:,None,:]).mean(axis=(1,2));rng=np.random.default_rng(20261021);boots=rng.integers(0,len(ids),size=(10000,len(ids)))
  cr={'planned_cases':len(allids),'complete3_cases':len(ids),'usable_responses':sum(len(draws.get(c,{})) for c in allids),'actual_mean_total_change':float(actual_delta.sum(axis=1).mean()),'actual_total_change_sd':float(actual_delta.sum(axis=1).std(ddof=1)),'models':{}}
  for name,P in {**predictions,'llm_v61':None}.items():
   X=L if P is None else np.array([P[c] for c in ids])[:,None,:];E=X-Y[:,None,:];loss=abs(E).mean(axis=(1,2));total=abs(E.sum(axis=2)).mean(axis=1);D=X-A[:,None,:]
   v={'item_mae':float(loss.mean()),'total_mae':float(total.mean()),'total_bias':float(E.sum(axis=2).mean()),'pred_mean_total_change':float(D.sum(axis=2).mean()),'pred_total_change_sd':float(D.sum(axis=2).std(axis=0,ddof=1).mean()),'item_maes':dict(zip(b.ITEMS.values(),abs(E).mean(axis=(0,1)).tolist())),'item_biases':dict(zip(b.ITEMS.values(),E.mean(axis=(0,1)).tolist()))}
   if name!='llm_v61':
    diff=loss-llmloss;v['model_minus_llm_item_mae_ci95']=np.quantile(diff[boots].mean(axis=1),[.025,.975]).tolist();v['llm_better_cases']=int((diff>0).sum())
   else:
    v['repeat_item_sd_mean']=float(X.std(axis=1,ddof=1).mean());v['repeat_total_sd_mean']=float(X.sum(axis=2).std(axis=1,ddof=1).mean());v['per_repeat_item_mae']=abs(E).mean(axis=(0,2)).tolist()
    v['actual_total_direction_counts']=dict(Counter(map(str,np.sign(actual_delta.sum(axis=1)).astype(int))))
    v['predicted_total_direction_counts_across_draws']=dict(Counter(map(str,np.sign(D.sum(axis=2)).astype(int).ravel())))
   cr['models'][name]=v
  cr['available_draw_sensitivity']={'cases':len(allids),'item_mae':float(np.mean([np.abs(np.array(list(draws[c].values()))-ys[c]).mean() for c in allids])),'total_mae':float(np.mean([np.abs((np.array(list(draws[c].values()))-ys[c]).sum(axis=1)).mean() for c in allids]))}
  cohorts[co]=cr;private[co]=[{'case_id':c,'llm_item_mae':float(llmloss[i])} for i,c in enumerate(ids)]
 report={'status':('COMPLETE_WITH_LLM_FAILURE' if all(n in predictions for n in a.MODELS) else 'LLM_COMPLETE_BASELINES_PARTIAL'),'unit':'real2023 KRW/month','responses':456,'valid':455,'failed':1,'source':'recovery5/results.jsonl','cohorts':cohorts,'completed_baselines':list(predictions),'pending_baselines':[n for n in a.MODELS if n not in predictions],'scope':['Development only. Original98 and purposive education54 separate.','Matched main analysis uses complete3 households; sensitivity uses available draws within each household.','Each draw error scored before averaging. Equal household and item weights.','Paired household bootstrap10000, exploratory no multiplicity adjustment.','Direction counts use mathematical sign of real total change, not a practical stability threshold or adopted Macro-F1.','Annual national CPI for all items; target2023 already in evaluation units.','No causal attribution to prompt change; derived state summaries also corrected.'],'hashes':{str(p.relative_to(b.ROOT)):b.sha(p) for p in [RUN/'recovery5/results.jsonl',RUN/'targets.jsonl',RUN/'inputs.jsonl',*used]}}
 b.save(OUT/'comparison.json',report);b.save(OUT/'household_losses_private.json',private);b.save(b.ROOT/'docs/evidence/a152_v61_analysis_2026_10_21.json',report)
 original=json.loads((RUN/'initial_scores.json').read_text())['cohorts']
 for co in cohorts:assert np.isclose(cohorts[co]['available_draw_sensitivity']['item_mae'],original[co]['item_mae'])
 for co,c in cohorts.items():
  print(co,'n',c['complete3_cases'],'actual mean/sd',round(c['actual_mean_total_change']),round(c['actual_total_change_sd']))
  for n,m in c['models'].items():print(n,{k:([round(x) for x in v] if isinstance(v,list) else round(v)) for k,v in m.items() if k in ['item_mae','total_mae','total_bias','pred_mean_total_change','pred_total_change_sd','model_minus_llm_item_mae_ci95','repeat_item_sd_mean','repeat_total_sd_mean']})
  print('LLM items',c['models']['llm_v61']['item_maes']);print('sensitivity',c['available_draw_sensitivity'])
if __name__=='__main__':analyze()
