"""Six pre-existing 2023 composition groups, development outcomes only."""
import json
from pathlib import Path
from collections import Counter
import numpy as np
import a152_baselines_20261020 as a
b=a.b
GROUPS=['1인·65세 미만','1인·65세 이상','다인·미성년 있음','다인·고령 있음','다인·미성년+고령','다인·미성년/고령 관측 없음']
def main():
 qs=b.read(a.RUN/'inputs.jsonl');ids={r['case_id'] for r in qs};src=b.ROOT/'outputs/phase1_inputs/phase1a_all_target_states_20261020'
 links={r['case_id']:r for role in ['training','development'] for r in b.read(src/role/'state_linkage_private.jsonl') if r['case_id'] in ids};assert set(links)==ids
 Y={r['case_id']:np.array([r['observed_output']['years'][0]['items'][k] for k in b.ITEMS]) for r in b.read(a.RUN/'targets.jsonl')}
 A={r['case_id']:np.array([b.anchor(r['model_input'])['items'][b.ITEMS[k]]*b.factor(2022) for k in b.ITEMS]) for r in qs};D={}
 for r in b.read(a.RUN/'recovery5/results.jsonl'):
  if r['status']=='PARSED':D.setdefault(r['case_id'],{})[r['repeat']]=np.array([r['parsed']['prediction']['2023'][k] for k in b.ITEMS])
 P={'persistence':A}
 for n in a.MODELS:
  if (a.OUT/n/'fit_report.json').exists():P[n]={r['case_id']:np.array(r['prediction_real2023']) for r in b.read(a.OUT/n/'predictions_private.jsonl')}
 report={'grouping_year':2023,'grouping':'Existing classifications, unchanged; age from household roster, not restricted to cohabiting members. Household size from reported size.','cohorts':{},'limits':['Development outcomes only; no test consumption labels read.','Original98 and purposefully added54 reported separately.','Main metrics use complete3 cases; missing case counts retained.','Small groups exploratory; no population or causal claims.','Below18 minor,65+ senior. Last group means neither observed, not verified absence if age missing.']}
 for co in ['original98','education54']:
  base=[r['case_id'] for r in qs if r['cohort']==co];out={}
  for g in GROUPS:
   selected=[c for c in base if links[c]['classifications']['2023']['composition']==g];complete=[c for c in selected if len(D.get(c,{}))==3];n=len(complete)
   z={'planned':len(selected),'complete3':n,'age_unknown':sum(links[c]['classifications']['2023']['age_unknown'] for c in selected),'changed_group_from2022':sum(links[c]['classifications']['2022']['composition']!=g for c in selected),'models':{}}
   if n:
    y=np.array([Y[c] for c in complete]);anchor=np.array([A[c] for c in complete]);actual=(y-anchor).sum(axis=1)
    z.update(actual_mean_total=float(y.sum(axis=1).mean()),actual_mean_change=float(actual.mean()),actual_change_sd=float(actual.std(ddof=1)) if n>1 else None)
    for name,pr in {**P,'llm_v61':None}.items():
     x=np.array([[D[c][j] for j in range(3)] for c in complete]) if pr is None else np.array([pr[c] for c in complete])[:,None,:];e=x-y[:,None,:];delta=(x-anchor[:,None,:]).sum(axis=2)
     z['models'][name]=dict(item_mae=float(abs(e).mean()),total_mae=float(abs(e.sum(axis=2)).mean()),mean_change=float(delta.mean()),change_sd=float(delta.std(axis=0,ddof=1).mean()) if n>1 else None,item_maes=dict(zip(b.ITEMS.values(),abs(e).mean(axis=(0,1)).tolist())))
   out[g]=z
  assert sum(v['planned'] for v in out.values())==len(base)
  report['cohorts'][co]=out
 # Check group aggregation exactly reproduces pooled matched metrics.
 summary=json.loads((b.ROOT/'docs/evidence/a152_v61_analysis_2026_10_21.json').read_text())
 for co,groups in report['cohorts'].items():
  pooled=sum(v['complete3']*v['models']['llm_v61']['item_mae'] for v in groups.values() if v['complete3'])/sum(v['complete3'] for v in groups.values())
  assert np.isclose(pooled,summary['cohorts'][co]['models']['llm_v61']['item_mae'])
 b.save(b.ROOT/'docs/evidence/a152_six_groups_2026_10_21.json',report)
 for co,groups in report['cohorts'].items():
  print(co)
  for g,v in groups.items():
   if not v['complete3']:print(g,v['planned'],0);continue
   m=v['models'];best=min(m,key=lambda n:m[n]['item_mae']);print(g,'n',v['planned'],v['complete3'],'actualchange',round(v['actual_mean_change']),'llmchange',round(m['llm_v61']['mean_change']),'mae LLM/median/persist',*[round(m[n]['item_mae']) for n in ['llm_v61','median_l1','persistence']],'best',best,round(m[best]['item_mae']),'unknown',v['age_unknown'])
if __name__=='__main__':main()
