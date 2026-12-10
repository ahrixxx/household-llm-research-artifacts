"""Input-only split composition and development-only senior household error audit."""
import json
from collections import Counter
import numpy as np
import a152_baselines_20261020 as a
b=a.b
GROUPS=['1인·65세 미만','1인·65세 이상','다인·미성년 있음','다인·고령 있음','다인·미성년+고령','다인·미성년/고령 관측 없음']
def main():
 src=b.ROOT/'outputs/phase1_inputs/phase1a_all_target_states_20261020'
 links={r['case_id']:r for role in ['training','development','evaluation'] for r in b.read(src/role/'state_linkage_private.jsonl')}
 train={r['case_id'] for r in b.read(a.AUG/'training_revised_inputs.jsonl')};qs=b.read(a.RUN/'inputs.jsonl');orig={r['case_id'] for r in qs if r['cohort']=='original98'};added={r['case_id'] for r in qs if r['cohort']=='education54'};ev={c for c,r in links.items() if r['role']=='evaluation'}
 roles={'training_revised':train,'development_original98':orig,'development_added54':added,'evaluation1000':ev};profile={}
 for role,ids in roles.items():
  cc=Counter(links[c]['classifications']['2023']['composition'] for c in ids)
  profile[role]={'n':len(ids),'counts':{g:cc[g] for g in GROUPS},'percent':{g:100*cc[g]/len(ids) for g in GROUPS},'age_unknown':sum(links[c]['classifications']['2023']['age_unknown'] for c in ids),'composition_changed':sum(links[c]['classifications']['2022']['composition']!=links[c]['classifications']['2023']['composition'] for c in ids)}
  assert sum(cc.values())==len(ids)
 Y={r['case_id']:np.array([r['observed_output']['years'][0]['items'][k] for k in b.ITEMS]) for r in b.read(a.RUN/'targets.jsonl')};A={r['case_id']:np.array([b.anchor(r['model_input'])['items'][b.ITEMS[k]]*b.factor(2022) for k in b.ITEMS]) for r in qs};M={r['case_id']:np.array(r['prediction_real2023']) for r in b.read(a.OUT/'median_l1/predictions_private.jsonl')};D={}
 for r in b.read(a.RUN/'recovery5/results.jsonl'):
  if r['status']=='PARSED':D.setdefault(r['case_id'],{})[r['repeat']]=np.array([r['parsed']['prediction']['2023'][k] for k in b.ITEMS])
 ids=sorted(c for c in orig if links[c]['classifications']['2023']['composition']=='다인·고령 있음');assert len(ids)==34
 y=np.array([Y[c] for c in ids]);anchor=np.array([A[c] for c in ids]);med=np.array([M[c] for c in ids]);llm=np.array([[D[c][j] for j in range(3)] for c in ids]);le=abs(llm-y[:,None,:]).mean(axis=1);me=abs(med-y);gap=le-me
 items={}
 for j,label in enumerate(b.ITEMS.values()):
  v=gap[:,j];order=np.argsort(-v);loss=le[:,j]
  items[label]={'llm_mae':float(le[:,j].mean()),'median_mae':float(me[:,j].mean()),'gap':float(v.mean()),'actual_zero_cases':int((y[:,j]==0).sum()),'actual_mean':float(y[:,j].mean()),'actual_median':float(np.median(y[:,j])),'actual_mean_change':float((y[:,j]-anchor[:,j]).mean()),'llm_mean_change':float((llm[:,:,j]-anchor[:,None,j]).mean()),'median_mean_change':float((med[:,j]-anchor[:,j]).mean()),'llm_bias':float((llm[:,:,j]-y[:,None,j]).mean()),'median_bias':float((med[:,j]-y[:,j]).mean()),'llm_worse_cases':int((v>0).sum()),'llm_better_cases':int((v<0).sum()),'top3_positive_gap_sum_over_net_gap':float(v[order[:3]].sum()/v.sum()) if v.sum()!=0 else None,'gap_without_top1_diagnostic':float(np.delete(v,order[0]).mean()),'gap_without_top3_diagnostic':float(v[order[3:]].mean())}
 report={'classification_year':2023,'profiles':profile,'senior_multi_original34':{'n':34,'item_mae_gap':float(gap.mean()),'items':items,'medical_share_of_net_item_gap':items['보건의료비']['gap']/sum(i['gap'] for i in items.values())},'test_consumption_labels_read':False,'limits':['Same pre-existing full-roster age classification, not cohabiting-only.','Descriptive differences; no representativeness significance test or sample reallocation.','All outcomes from development only; test state inputs only.','Top-error removal is diagnostic arithmetic only; all households retained in main scores.','Item contributions are arithmetic, not causal explanations.']}
 b.save(b.ROOT/'docs/evidence/a152_six_group_gap_2026_10_21.json',report)
 for g in GROUPS:print(g,[(k,v['counts'][g],round(v['percent'][g],1)) for k,v in profile.items()])
 print('senior medical',items['보건의료비']);print('medical share',report['senior_multi_original34']['medical_share_of_net_item_gap']);print('quality',{k:(v['age_unknown'],v['composition_changed']) for k,v in profile.items()})
if __name__=='__main__':main()
