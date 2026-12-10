"""User-authorized post-collection comparison; no fitting, API, or prediction edits."""
import json, collections
import numpy as np
from prepare_b839_nested_20261027 import OUT,ROOT,read,save,sha,b,ITEMS
from score_b839_20261027 import score_case_predictions
from household_decision_v2 import anchor

def main():
 prep=json.loads((OUT/'preparation.json').read_text())
 for n,h in prep['files'].items():assert sha(OUT/n)==h
 roles=read(OUT/'folds_private.jsonl');fam={r['case_id']:r['family'] for r in roles}
 targets={r['case_id']:{int(y['reference_year']):[y['items'][k]*b.factor(y['reference_year']) for k in ITEMS] for y in r['observed_output']['years']} for r in read(OUT/'targets_private.jsonl')}
 preds={};hashes={};counts={}
 def add(name,rows):
  assert len({r['case_id'] for r in rows})==len(rows)
  counts[name]=dict(collections.Counter(r['status'] for r in rows))
  preds[name]={r['case_id']:{int(y):[v[k]*b.factor(int(y)) for k in ITEMS] for y,v in r['parsed']['prediction'].items()} for r in rows if r['status']=='PARSED'}
 p=OUT/'terra_flex_recovery4_20261030';audit=json.loads((p/'collection_audit.json').read_text());assert sha(p/'results_private.jsonl')==audit['results_sha256']
 pilot=OUT/'terra_basic_pilot10_20261030';pa=json.loads((pilot/'completion_audit.json').read_text());assert sha(pilot/'results_private.jsonl')==pa['results_sha256']
 tr=read(p/'results_private.jsonl')+read(pilot/'results_private.jsonl')
 assert len(tr)==1678
 for arm,name in [('llm','terra_basic'),('catboost_llm','terra_hybrid')]:add(name,[r for r in tr if r['arm']==arm])
 for name,folder,field in [('deepseek_basic','basic_continuous1','source_results_sha256'),('deepseek_hybrid','hybrid_recovery2','results_sha256')]:
  p=OUT/folder;a=json.loads((p/'collection_completion_audit.json').read_text());assert sha(p/'results.jsonl')==a[field];add(name,read(p/'results.jsonl'));hashes[name]=sha(p/'results.jsonl')
 for name in ['catboost_mae','ridge','lasso','median_l1','rf_mse','rf_mae','gbm_mae']:
  p=OUT/name;c=json.loads((p/'complete.json').read_text());assert sha(p/'predictions_private.jsonl')==c['prediction_sha256'];hashes[name]=c['prediction_sha256'];pp={}
  for r in read(p/'predictions_private.jsonl'):
   assert r['family']==fam[r['case_id']];pp.setdefault(r['case_id'],{})[r['year']]=r['prediction_real2023']
  preds[name]=pp
 xs={r['case_id']:r['model_input'] for r in read(OUT/'inputs_private.jsonl')}
 preds['past_consumption_real_unchanged']={c:{y:[anchor(x)['items'][label]*b.factor(anchor(x)['reference_year']) for label in ITEMS.values()] for y in targets[c]} for c,x in xs.items()}
 report,loss=score_case_predictions(roles,targets,preds)
 report['all_available']={n:score_case_predictions(roles,targets,{n:p})[0] for n,p in preds.items()}
 report['paired_comparisons']={}
 for a,z in [('terra_hybrid','terra_basic'),('terra_basic','deepseek_basic'),('terra_hybrid','deepseek_hybrid'),('terra_basic','catboost_mae'),('terra_hybrid','catboost_mae'),('terra_hybrid','ridge'),('terra_hybrid','rf_mae')]:
  rr,ll=score_case_predictions(roles,targets,{n:preds[n] for n in [a,z]});fs=sorted(ll[a]);d=np.array([ll[a][f]-ll[z][f] for f in fs]);rng=np.random.default_rng(20261030);vals=np.array([d[rng.integers(0,len(d),len(d))].mean() for _ in range(10000)])
  report['paired_comparisons'][a+' minus '+z]=dict(matched=rr,difference=float(d.mean()),family_bootstrap_95ci=np.quantile(vals,[.025,.975]).tolist(),lower_error_family_fraction=float((d<0).mean()))
 common=[c for c in targets if all(c in pr and set(pr[c])==set(targets[c]) for pr in preds.values())]
 report['item_mae']={}
 for n,pr in preds.items():
  ff=collections.defaultdict(list)
  for c in common:ff[fam[c]].append(np.abs(np.array([pr[c][y] for y in targets[c]])-np.array(list(targets[c].values()))).mean(0))
  report['item_mae'][n]=dict(zip(ITEMS.values(),np.mean([np.mean(v,axis=0) for v in ff.values()],axis=0).tolist()))
 report.update(status_counts=counts,source_hashes=hashes,unit='2023 real KRW/month',limitations=['One response per event; generation variability unmeasured','Family-weighted paired comparison; bootstrap intervals descriptive and unadjusted for multiple comparisons','Complete-case comparison excludes failed responses; all-available sensitivity reported separately','Family-disjoint nested CV; not untouched external sample','Conditional on realized income and state; not causal unemployment or UBI effects','Terra basic includes 10 standard-tier pilot responses; remainder Flex'])
 save(ROOT/'docs/evidence/terra_b839_analysis_20261030.json',report)
 print(json.dumps({k:report[k] for k in ['matched_events','models','status_counts','paired_comparisons']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
