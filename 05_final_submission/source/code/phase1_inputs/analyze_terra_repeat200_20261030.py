"""Frozen repeat plan analysis authorized by user after completion. No API or fitting."""
import json,collections
import numpy as np
from prepare_b839_nested_20261027 import OUT,ROOT,read,save,sha,b,ITEMS
from score_b839_20261027 import score_case_predictions

def main():
 p=OUT/'terra_repeat200_20261030';m=json.loads((p/'manifest.json').read_text());audit=json.loads((p/'collection_audit.json').read_text())
 assert sha(p/'results_private.jsonl')==audit['results_sha256']
 assert sha(p/'roster_private.jsonl')==m['roster_sha256']
 for path,h in m['source_hashes'].items():assert sha(OUT/path)==h
 prep=json.loads((OUT/'preparation.json').read_text())
 for path,h in prep['files'].items():assert sha(OUT/path)==h
 roster=read(p/'roster_private.jsonl');ids={r['case_id'] for r in roster};assert len(ids)==len({r['family'] for r in roster})==200
 prior=read(OUT/'terra_flex_recovery4_20261030/results_private.jsonl')+read(OUT/'terra_basic_pilot10_20261030/results_private.jsonl')
 extra=read(p/'results_private.jsonl');rows=[r for r in prior if r['case_id'] in ids]+extra
 assert len(rows)==1200 and len({(r['case_id'],r['arm'],r['repeat']) for r in rows})==1200
 targets={r['case_id']:{int(y['reference_year']):[y['items'][k]*b.factor(y['reference_year']) for k in ITEMS] for y in r['observed_output']['years']} for r in read(OUT/'targets_private.jsonl') if r['case_id'] in ids}
 preds={}
 for arm,label in [('llm','basic'),('catboost_llm','hybrid')]:
  for rep in [1,2,3]:preds[f'{label}_{rep}']={r['case_id']:{int(y):[v[k]*b.factor(int(y)) for k in ITEMS] for y,v in r['parsed']['prediction'].items()} for r in rows if r['arm']==arm and r['repeat']==rep and r['status']=='PARSED'}
 cp=OUT/'catboost_mae';c=json.loads((cp/'complete.json').read_text());assert sha(cp/'predictions_private.jsonl')==c['prediction_sha256'];cat={}
 for r in read(cp/'predictions_private.jsonl'):
  if r['case_id'] in ids:cat.setdefault(r['case_id'],{})[r['year']]=r['prediction_real2023']
 preds['catboost']=cat
 for label in ['basic','hybrid']:
  common=set.intersection(*(set(preds[f'{label}_{r}']) for r in [1,2,3]))
  preds[label+'_mean3']={c:{y:np.mean([preds[f'{label}_{r}'][c][y] for r in [1,2,3]],axis=0).tolist() for y in targets[c]} for c in common}
 report,loss=score_case_predictions(roster,targets,preds)
 common=sorted(set.intersection(*(set(v) for v in preds.values())));assert len(common)==195
 rng=np.random.default_rng(20261030);fs=sorted(loss['catboost']);boot=rng.integers(0,len(fs),(10000,len(fs)))
 report['paired_item_mae']={}
 for a,z in [(f'hybrid_{r}',f'basic_{r}') for r in [1,2,3]]+[(f'hybrid_{r}','catboost') for r in [1,2,3]]+[('hybrid_mean3','basic_mean3'),('hybrid_mean3','catboost'),('basic_mean3','basic_1'),('hybrid_mean3','hybrid_1')]:
  d=np.array([loss[a][f]-loss[z][f] for f in fs]);report['paired_item_mae'][a+' minus '+z]=dict(difference=float(d.mean()),family_bootstrap_95ci=np.quantile(d[boot].mean(1),[.025,.975]).tolist(),lower_error_fraction=float((d<0).mean()))
 report['generation_variability']={}
 for label in ['basic','hybrid']:
  std=[];total_std=[]
  for c in common:
   arr=np.array([[preds[f'{label}_{rep}'][c][y] for y in sorted(targets[c])] for rep in [1,2,3]])
   std.append(arr.std(axis=0,ddof=1).mean());total_std.append(arr.sum(axis=2).std(axis=0,ddof=1).mean())
  report['generation_variability'][label]=dict(mean_within_case_year_item_sd=float(np.mean(std)),median_case_mean_item_sd=float(np.median(std)),mean_within_case_year_total_sd=float(np.mean(total_std)))
 report['all_available_sensitivity']={}
 for label in ['basic','hybrid']:
  av={c:{y:np.mean([preds[f'{label}_{r}'][c][y] for r in [1,2,3] if c in preds[f'{label}_{r}']],axis=0).tolist() for y in targets[c]} for c in ids}
  report['all_available_sensitivity'][label]=score_case_predictions(roster,targets,{label+'_available_mean':av,'catboost':cat})[0]
 report['single_repeat_available']={k:score_case_predictions(roster,targets,{k:v,'catboost':cat})[0] for k,v in preds.items() if k!='catboost'}
 report.update(unit='2023 real KRW/month',status_counts={a:dict(collections.Counter(r['status'] for r in rows if r['arm']==a)) for a in ['llm','catboost_llm']},limitations=['200 selected families conditional on both first responses parsed; primary complete-case 195 families','Single fixed sample; three responses do not establish population-wide model superiority','Family bootstrap descriptive, unadjusted for multiplicity; does not fully capture generation uncertainty','3-response mean combines predictions before scoring, not mean of MAEs','Conditional consumption prediction, not causal UBI or job-loss effects'],results_sha256=sha(p/'results_private.jsonl'))
 save(ROOT/'docs/evidence/terra_repeat200_analysis_20261030.json',report)
 print(json.dumps({k:report[k] for k in ['matched_events','models','paired_item_mae','generation_variability','all_available_sensitivity']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
