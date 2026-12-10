"""User-requested post-pilot analysis. No API or fitting."""
import json,collections
import numpy as np
from prepare_b839_nested_20261027 import OUT,ROOT,read,save,sha,b,ITEMS
from score_b839_20261027 import score_case_predictions
P=OUT/'terra_basic_pilot10_20261030'
rows=read(P/'results_private.jsonl');a=json.loads((P/'completion_audit.json').read_text());assert sha(P/'results_private.jsonl')==a['results_sha256']
ids={r['case_id'] for r in rows};roles=[r for r in read(OUT/'folds_private.jsonl') if r['case_id'] in ids];fam={r['case_id']:r['family'] for r in roles}
targets={r['case_id']:{int(y['reference_year']):[y['items'][k]*b.factor(y['reference_year']) for k in ITEMS] for y in r['observed_output']['years']} for r in read(OUT/'targets_private.jsonl') if r['case_id'] in ids}
def pred(rs):return {r['case_id']:{int(y):[v[k]*b.factor(int(y)) for k in ITEMS] for y,v in r['parsed']['prediction'].items()} for r in rs if r['case_id'] in ids and r['status']=='PARSED'}
preds={'terra':pred(rows)};diags={}
for name,folder in [('deepseek_basic','basic_continuous1'),('deepseek_hybrid','hybrid_recovery2')]:
 rr=[r for r in read(OUT/folder/'results.jsonl') if r['case_id'] in ids];preds[name]=pred(rr);diags[name]={'status_counts':dict(collections.Counter(r['status'] for r in rr))}
for name in ['catboost_mae','ridge','lasso','median_l1','rf_mse','rf_mae','gbm_mae']:
 comp=json.loads((OUT/name/'complete.json').read_text());assert sha(OUT/name/'predictions_private.jsonl')==comp['prediction_sha256']
 pp={}
 for r in read(OUT/name/'predictions_private.jsonl'):
  if r['case_id'] in ids:pp.setdefault(r['case_id'],{})[r['year']]=r['prediction_real2023']
 preds[name]=pp
report,loss=score_case_predictions(roles,targets,preds)
report['pairwise']={}
for name in preds:
 if name=='terra':continue
 rr,ll=score_case_predictions(roles,targets,{k:preds[k] for k in ['terra',name]})
 dif=np.array([ll['terra'][f]-ll[name][f] for f in ll['terra']]);rr['terra_lower_error_families']=int((dif<0).sum());rr['terra_minus_other_item_mae']=float(dif.mean());report['pairwise'][name]=rr
common=[c for c in targets if all(c in p for p in preds.values())]
report['item_mae']={}
for name,pr in preds.items():
 ff=collections.defaultdict(list)
 for c in common:ff[fam[c]].append(np.abs(np.array([pr[c][y] for y in targets[c]])-np.array(list(targets[c].values()))).mean(0))
 report['item_mae'][name]=dict(zip(ITEMS.values(),np.mean([np.mean(v,axis=0) for v in ff.values()],axis=0).tolist()))
for name,rr in [('terra',rows),('deepseek_basic',[r for r in read(OUT/'basic_continuous1/results.jsonl') if r['case_id'] in ids])]:
 valid=[r['parsed'] for r in rr if r['status']=='PARSED']
 diags.setdefault(name,{}).update(parsed=len(valid),facts_literal_mismatch_events=sum(not all(v['facts_match'].values()) for v in valid),reference_error_events=sum(bool(v['reference_errors']) for v in valid),structure_error_events=sum(bool(v['judgment_structure_errors']) for v in valid),direction_error_events=sum(any(not all(vv for k,vv in z.items() if k not in ['year','item']) for z in v['direction_amount_checks']) for v in valid))
report.update(diagnostics=diags,cost=a,unit='2023 real KRW/month',limitations=['10 hash-selected pilot events; single draw; not sufficient for population ranking','Matched events only; report pairwise missingness','Literal fact checks are not semantic error rates','Conditional consumption prediction, not causal policy response'])
save(P/'analysis.json',report)
print(json.dumps(report,ensure_ascii=False,indent=2))
