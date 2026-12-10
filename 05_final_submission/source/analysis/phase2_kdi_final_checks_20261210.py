"""Offline composition, classification sensitivity and descriptive rank associations."""
from pathlib import Path
import json,hashlib,statistics as st
R=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ranks(x):
 return [1+sum(y<v for y in x)+(sum(y==v for y in x)-1)/2 for v in x]
def corr(a,b):return st.correlation(ranks(a),ranks(b))
def stats(x):return {'mean':st.mean(x),'median':st.median(x),'min':min(x),'max':max(x)}
def main():
 sources={k:R/p for k,p in {'groups':'outputs/phase2_main50_kdi_outcomes_20261210/summary.json','strata':'outputs/phase2_kdi590_vulnerability_20261210/rows_private.json','roster':'outputs/phase2_main50_frozen_20261130/roster_private.json','paths':'outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json'}.items()}
 hashes={k:sha(p) for k,p in sources.items()};data={k:json.loads(p.read_text()) for k,p in sources.items()}
 for k,p in data['groups']['source_paths'].items():assert sha(Path(p))==data['groups']['source_sha256'][k]
 meta={r['record_id']:r for r in data['strata']};ps={(p['household'],p['condition']):p for p in data['paths']};rows=[]
 for s in data['roster']:
  m=meta[s['record_id']];h=s['sample_id'];r={**m,'sample_id':h,'household_size':s['household_size'],'monthly_payment':sum(t['payment'] for t in ps[h,'C']['months'])/24,'initial_deposit':s['initial_liquid_krw'],'remaining_income':s['net_regular_monthly_krw'],'debt':s['debt'],'rent':s['rent']}
  for a,b in [('B','C'),('C','D1'),('D0','D1')]:
   r[b+'-'+a+'_consumption']=(sum(t['real_consumption'] for t in ps[h,b]['months'])-sum(t['real_consumption'] for t in ps[h,a]['months']))/240000
   r[b+'-'+a+'_assets']=(ps[h,b]['months'][-1]['financial_assets_end']-ps[h,a]['months'][-1]['financial_assets_end'])/10000
  rows.append(r)
 composition={}
 for g in ['high','below_cutoff','missing_score']:
  rr=[r for r in rows if r['representative_band']==g]
  composition[g]={'n':len(rr),'continuous':{k:stats([r[k] for r in rr]) for k in ['household_size','monthly_payment','initial_deposit','remaining_income','income_share']},'counts':{k:sum(r[k] for r in rr) for k in ['no_income','no_deposit','deposit_under3','debt','rent']}}
 rr=[r for r in rows if r['score'] is not None];assert len(rr)==48
 metrics=[p+'_'+m for p in ['C-B','D1-C','D1-D0'] for m in ['consumption','assets']]
 correlations={}
 for k in metrics:
  a=[r['score'] for r in rr];b=[r[k] for r in rr];loo=[corr(a[:i]+a[i+1:],b[:i]+b[i+1:]) for i in range(48)]
  correlations[k]={'spearman':corr(a,b),'leave_one_out_min':min(loo),'leave_one_out_max':max(loo)}
 sensitivities={g:data['groups']['groups'][g] for g in ['representative_high','representative_below_cutoff','robust_high','robust_lower']}
 assert all(sha(p)==hashes[k] for k,p in sources.items())
 out=R/'outputs/phase2_kdi_final_checks_20261210';out.mkdir(exist_ok=True)
 (out/'summary.json').write_text(json.dumps({'paid_calls':0,'source_unchanged':True,'source_paths':{k:str(p) for k,p in sources.items()},'source_sha256':hashes,'composition':composition,'classification_sensitivity':sensitivities,'continuous_analysis':{'n':48,'unique_scores':len(set(r['score'] for r in rr)),'rank_associations':correlations,'interpretation':'Descriptive tied-rank correlations, no p-values or causal estimates. Same occupation shares score; selected small sample. LOO range is not confidence interval.'}},ensure_ascii=False,indent=2))
 (out/'points_private.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
 print(json.dumps({'composition':composition,'correlations':correlations,'unique_scores':len(set(r['score'] for r in rr))},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
