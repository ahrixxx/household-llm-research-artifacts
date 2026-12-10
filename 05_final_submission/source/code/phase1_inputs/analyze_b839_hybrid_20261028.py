"""Frozen post-collection analysis requested by user; no model fitting or API calls."""
import json,collections
import numpy as np
from prepare_b839_nested_20261027 import OUT,ROOT,read,save,sha,b,ITEMS
from household_decision_v2 import anchor
from score_b839_20261027 import score_case_predictions

def main():
 prep=json.loads((OUT/'preparation.json').read_text())
 for n,h in prep['files'].items():assert sha(OUT/n)==h
 roles=read(OUT/'folds_private.jsonl');fam={r['case_id']:r['family'] for r in roles}
 xs={r['case_id']:r['model_input'] for r in read(OUT/'inputs_private.jsonl')}
 targets={r['case_id']:{int(y['reference_year']):[y['items'][k]*b.factor(y['reference_year']) for k in ITEMS] for y in r['observed_output']['years']} for r in read(OUT/'targets_private.jsonl')}
 live=OUT/'basic_continuous1';audit=json.loads((live/'collection_completion_audit.json').read_text());assert sha(live/'results.jsonl')==audit['source_results_sha256']
 rows=read(live/'results.jsonl');valid=[r for r in rows if r['status']=='PARSED']
 preds={'llm':{r['case_id']:{int(y):[v[k]*b.factor(int(y)) for k in ITEMS] for y,v in r['parsed']['prediction'].items()} for r in valid}}
 hybrid=OUT/'hybrid_recovery2';ha=json.loads((hybrid/'collection_completion_audit.json').read_text());assert sha(hybrid/'results.jsonl')==ha['results_sha256']
 hr=read(hybrid/'results.jsonl');hv=[r for r in hr if r['status']=='PARSED']
 preds['hybrid']={r['case_id']:{int(y):[v[k]*b.factor(int(y)) for k in ITEMS] for y,v in r['parsed']['prediction'].items()} for r in hv}
 hashes={};incomplete=[]
 for name in ['ridge','lasso','median_l1','rf_mse','rf_mae','gbm_mae','catboost_mae']:
  p=OUT/name
  if not (p/'complete.json').exists():incomplete.append(name);continue
  comp=json.loads((p/'complete.json').read_text());assert sha(p/'predictions_private.jsonl')==comp['prediction_sha256'];hashes[name]=comp['prediction_sha256']
  pp={}
  for r in read(p/'predictions_private.jsonl'):
   assert r['family']==fam[r['case_id']]
   pp.setdefault(r['case_id'],{})[r['year']]=r['prediction_real2023']
  preds[name]=pp
 preds['past_consumption_real_unchanged']={c:{y:[anchor(x)['items'][label]*b.factor(anchor(x)['reference_year']) for label in ITEMS.values()] for y in targets[c]} for c,x in xs.items()}
 report,loss=score_case_predictions(roles,targets,preds)
 report['all_available_baselines'],_=score_case_predictions(roles,targets,{k:v for k,v in preds.items() if k not in ['llm','hybrid']})
 fs=sorted(loss['llm']);rng=np.random.default_rng(20261028);boot=rng.integers(0,len(fs),size=(10000,len(fs)))
 report['llm_minus_baseline_item_mae']={}
 for name in preds:
  if name=='llm':continue
  dif=np.array([loss['llm'][f]-loss[name][f] for f in fs]);vals=dif[boot].mean(1)
  report['llm_minus_baseline_item_mae'][name]={'difference':float(dif.mean()),'family_bootstrap_95ci':np.quantile(vals,[.025,.975]).tolist(),'llm_lower_error_family_fraction':float((dif<0).mean())}
 report['hybrid_minus_comparator_item_mae']={}
 for name in preds:
  if name=='hybrid':continue
  dif=np.array([loss['hybrid'][f]-loss[name][f] for f in fs]);vals=dif[boot].mean(1)
  report['hybrid_minus_comparator_item_mae'][name]={'difference':float(dif.mean()),'family_bootstrap_95ci':np.quantile(vals,[.025,.975]).tolist(),'hybrid_lower_error_family_fraction':float((dif<0).mean())}
 report['pairwise_hybrid_sensitivity']={}
 for name in ['llm','catboost_mae']:
  report['pairwise_hybrid_sensitivity'][name],_=score_case_predictions(roles,targets,{k:preds[k] for k in ['hybrid',name]})
 common=sorted(c for c in targets if all(c in arm and set(arm[c])==set(targets[c]) for arm in preds.values()));details={}
 for name in preds:
  ff=collections.defaultdict(list)
  for c in common:
   e=np.array([np.array(preds[name][c][y])-targets[c][y] for y in targets[c]])
   ff[fam[c]].append(np.abs(e).mean(0))
  details[name]=dict(zip(ITEMS.values(),np.mean([np.mean(v,axis=0) for v in ff.values()],axis=0).tolist()))
 report.update(item_mae=details,uncompleted_models=incomplete,unit='2023-price KRW/month',status_counts=dict(collections.Counter(r['status'] for r in rows)),source_prediction_hashes=hashes,source_results_sha256=sha(live/'results.jsonl'),bootstrap_repetitions=10000,bootstrap_note='family paired bootstrap, descriptive unadjusted 95% intervals; no multiplicity adjustment',diagnostics={'facts_mismatch_events':sum(not all(r['parsed']['facts_match'].values()) for r in valid),'reference_error_events':sum(bool(r['parsed']['reference_errors']) for r in valid),'judgment_structure_error_events':sum(bool(r['parsed']['judgment_structure_errors']) for r in valid),'direction_amount_error_events':sum(any(not all(v for k,v in z.items() if k not in ['year','item']) for z in r['parsed']['direction_amount_checks']) for r in valid)},hybrid_status_counts=dict(collections.Counter(r['status'] for r in hr)),hybrid_results_sha256=sha(hybrid/'results.jsonl'),limitations=['Completed models only','One draw per event','Conditional on supplied realized income and household state; not causal job-loss or UBI effects','Complete-case matched comparison excludes failed LLM events','Family-disjoint nested CV, not untouched external sample'])
 save(ROOT/'docs/evidence/b839_hybrid_analysis_20261028.json',report)
 print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
