"""Reproducible completed-pilot analysis. Real2023, equal family/case weights."""
from pathlib import Path
from collections import Counter
import json,hashlib,sys
import numpy as np
from household_decision_v2 import anchor,ITEMS
from v6_format_recovery2_20261020 import parse
ROOT=Path(__file__).resolve().parents[2];RUN=ROOT/'outputs/phase1_evaluation_v1/v6_b120_20261020';OUT=RUN/'analysis'
def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert json.loads((RUN/'recovery2/status.json').read_text())['status']=='COMPLETE'
 m=json.loads((RUN/'manifest.json').read_text())
 for n,h in m['files'].items():assert sha(RUN/n)==h
 xs={r['case_id']:r['model_input'] for r in read(RUN/'inputs.jsonl')};ys={r['case_id']:r['observed_output'] for r in read(RUN/'targets.jsonl')}
 rows=sum((read(RUN/d/'results.jsonl') for d in ['live','recovery1','recovery2']),[]);jobs=read(RUN/'jobs.jsonl')
 assert len(rows)==120 and len({(r['case_id'],r['repeat']) for r in rows})==120
 assert {(r['case_id'],r['repeat']) for r in rows}=={(j['case_id'],j['repeat']) for j in jobs}
 dispatch=sum((read(RUN/d/'dispatch.jsonl') for d in ['live','recovery1','recovery2']),[]);ji={(j['case_id'],j['repeat']):j for j in jobs}
 for d in dispatch:assert d['request_sha256']==hashlib.sha256(json.dumps(ji[d['case_id'],d['repeat']],sort_keys=True).encode()).hexdigest()
 cpi=json.loads((ROOT/'data/reference/cpi_annual_national_2020base_2005_2023.json').read_text())['index_by_year'];fac=lambda y:cpi['2023']/cpi[str(y)]
 parsed={};diag=Counter();facterrors=Counter();structure=Counter();normal=Counter();claimbad=[];cost=0;token=Counter();providers=Counter();factexamples=[]
 for r in rows:
  u=r['provider']['response'];assert u['finish_reason']=='stop';providers[u['model']]+=1
  p=parse(u['text'],xs[r['case_id']]);parsed[r['case_id'],r['repeat']]=p
  diag['responses']+=1;diag['first_format_compliant']+=p['first_format_compliant'];diag['responses_normalized']+=bool(p['format_normalizations']);normal.update(p['format_normalizations'])
  for k,v in p['facts_match'].items():
   diag['fact_fields']+=1;diag['fact_fields_matched']+=v
   if not v:facterrors[k]+=1;factexamples.append({'case_id':r['case_id'],'repeat':r['repeat'],'field':k})
  diag['responses_all_facts_matched']+=all(p['facts_match'].values());diag['reference_errors']+=len(p['reference_errors']);diag['responses_reference_errors']+=bool(p['reference_errors']);diag['responses_structure_errors']+=bool(p['judgment_structure_errors']);structure.update(q['error'] for q in p['judgment_structure_errors'])
  for its in p['reported_judgments'].values():
   for row in its.values():diag['references']+=len(row.get('관측근거',[])) if isinstance(row.get('관측근거'),list) else 0
  for q in p['direction_amount_checks']:
   diag['item_year_draw_checks']+=1
   for k,v in q.items():
    if k not in ['year','item']:
     diag[k+'_pass']+=v
     if not v:claimbad.append({'case_id':r['case_id'],'repeat':r['repeat'],**q})
  token['input']+=u['input_tokens'];token['output']+=u['output_tokens'];token['cache_hit']+=u.get('cache_hit_tokens') or 0
  cost+=u['input_tokens']*.3/1e6+u['output_tokens']*1.2/1e6
 ids=sorted(xs);vectors=[];records=[];percase=[]
 for cid in ids:
  x=xs[cid];a=anchor(x);anc=np.array([a['items'][label] for label in ITEMS.values()]);obs={q['reference_year']:q for q in ys[cid]['years']};local=[]
  for y in x['target_years']:
   actual=np.array([obs[y]['items'][k] for k in ITEMS]);pred=np.array([[parsed[cid,r]['prediction'][str(y)][k] for k in ITEMS] for r in range(3)])
   ar=actual*fac(y);pr=pred*fac(y);base=anc*fac(a['reference_year']);err=pr-ar
   rec={'case_id':cid,'year':y,'horizon':y-a['reference_year'],'llm_mae':float(abs(err).mean()),'nominal_mae':float(abs(pred-actual).mean()),'persistence_mae':float(abs(base-ar).mean()),'total_mae':float(abs(err.sum(axis=1)).mean()),'persistence_total_mae':float(abs((base-ar).sum())),'bias':float(err.mean()),'actual_total':float(ar.sum()),'predicted_total':float(pr.sum(axis=1).mean()),'delta_actual':float((ar-base).sum()),'delta_pred':float((pr-base).sum(axis=1).mean()),'repetition_item_sd':float(pr.std(axis=0,ddof=1).mean()),'repeat_mean_mae':float(abs(pr.mean(axis=0)-ar).mean()),'repeat_median_mae':float(abs(np.median(pr,axis=0)-ar).mean())}
   records.append(rec);local.append(rec);vectors.append({'case_id':cid,'year':y,'actual':ar,'pred':pr,'anchor':base,'error':err})
  percase.append({k:float(np.mean([q[k] for q in local])) for k in local[0] if k not in ['case_id','year','horizon']})
 fields=list(percase[0]);overall={k:float(np.mean([q[k] for q in percase])) for k in fields};delta=np.array([q['llm_mae']-q['persistence_mae'] for q in percase]);rng=np.random.default_rng(20261020);boot=delta[rng.integers(0,40,size=(10000,40))].mean(axis=1)
 overall.update(improvement_percent=(1-overall['llm_mae']/overall['persistence_mae'])*100,difference_ci95=np.quantile(boot,[.025,.975]).tolist(),cases_better=int((delta<0).sum()),cases_worse=int((delta>0).sum()))
 item=[]
 for j,(key,label) in enumerate(ITEMS.items()):
  e=[];b=[];bias=[]
  for cid in ids:
   vs=[v for v in vectors if v['case_id']==cid];e.append(np.mean([abs(v['error'][:,j]).mean() for v in vs]));b.append(np.mean([abs(v['anchor'][j]-v['actual'][j]) for v in vs]));bias.append(np.mean([v['error'][:,j].mean() for v in vs]))
  item.append({'item':label,'llm_mae':float(np.mean(e)),'persistence_mae':float(np.mean(b)),'bias':float(np.mean(bias))})
 def groups(field):
  out=[]
  for g in sorted({r[field] for r in records}):
   rr=[r for r in records if r[field]==g];out.append({field:g,'records':len(rr),'families':len({r['case_id'] for r in rr}),**{k:float(np.mean([r[k] for r in rr])) for k in ['llm_mae','nominal_mae','persistence_mae','bias','repetition_item_sd']}})
  return out
 # Direction/dispersion: within-case average selected years, then equal families; also year/horizon groups.
 actual=np.array([np.mean([v['actual']-v['anchor'] for v in vectors if v['case_id']==cid],axis=0) for cid in ids]);pred=np.array([np.mean([v['pred']-v['anchor'] for v in vectors if v['case_id']==cid],axis=0) for cid in ids])
 changes={'weighting':'Each family averages its selected years; sample SD across40families per repetition then average. Not a fixed single-year population.','actual_total_mean_change':float(actual.sum(axis=1).mean()),'pred_total_mean_change':float(pred.sum(axis=2).mean()),'actual_total_change_sd':float(actual.sum(axis=1).std(ddof=1)),'pred_total_change_sd':float(pred.sum(axis=2).std(axis=0,ddof=1).mean()),'items':[{'item':label,'actual_mean':float(actual[:,j].mean()),'pred_mean':float(pred[:,:,j].mean()),'actual_sd':float(actual[:,j].std(ddof=1)),'pred_sd':float(pred[:,:,j].std(axis=0,ddof=1).mean())} for j,label in enumerate(ITEMS.values())]}
 assert abs(overall['llm_mae']-json.loads((RUN/'initial_scores.json').read_text())['item_mae_real2023'])<1e-6
 OUT.mkdir(exist_ok=True);dump(OUT/'case_year_metrics_private.json',records);dump(OUT/'fact_errors_private.json',factexamples);dump(OUT/'judgment_mismatches_private.json',claimbad)
 report={'status':'COMPLETED_NUMERIC_ANALYSIS','responses':120,'families':40,'event_year_records':len(records),'overall':overall,'items':item,'by_year':groups('year'),'by_horizon':groups('horizon'),'changes':changes,'diagnostics':dict(diag),'fact_error_fields':dict(facterrors),'structure_error_types':dict(structure),'normalization_types':dict(normal),'tokens':dict(token),'peak_no_cache_cost_upper_estimate_usd':cost,'provider_models':dict(providers),'limitations':['Input-stratified development sample30changed/10comparison; not representative population.','No matched v5 control or newly trained regression/RF.','Historical A/B results not a matched comparison.','Factual and structural checks are not semantic audit.','Bootstrap exploratory,40 independent selected families; multiple outcomes not multiplicity-adjusted.'],'sources':{str(p):sha(p) for p in [RUN/'manifest.json',RUN/'jobs.jsonl',RUN/'inputs.jsonl',RUN/'targets.jsonl']+[RUN/d/'results.jsonl' for d in ['live','recovery1','recovery2']]}}
 dump(OUT/'summary.json',report);dump(ROOT/'docs/evidence/v6_b120_results_2026_10_20.json',report)
 print(json.dumps({k:report[k] for k in ['overall','by_horizon','diagnostics','fact_error_fields','structure_error_types','peak_no_cache_cost_upper_estimate_usd']},ensure_ascii=False,indent=2))
 # Input/outcome-blind semantic sample by fixed ID hash, first repeat only; no targets or metrics.
 sample=sorted(ids,key=lambda cid:hashlib.sha256(('semantic20261020:'+cid).encode()).hexdigest())[:8]
 dump(OUT/'semantic_sample_private.json',[{'case_id':cid,'input':xs[cid],'judgments':parsed[cid,0]['reported_judgments']} for cid in sample])
if __name__=='__main__':main()
