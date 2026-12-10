"""Offline repeat sensitivity on frozen complete cohort; no calls or fits."""
import json,hashlib
from pathlib import Path
import numpy as np
from household_decision_v2 import ITEMS
ROOT=Path(__file__).resolve().parents[2]
O=ROOT/'outputs/phase1_evaluation_v1/final_a1000_candidate_20261024'
read=lambda p:[json.loads(x) for x in p.read_text().splitlines()]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
cp=O/'approved_cohort_three_repeats_20261025/cohort_private.json'
rp=O/'three_repeat_recovery41/results.jsonl'
tp=ROOT/'outputs/phase1a_consumption12_cases_v2_member_earnings/evaluation/targets.jsonl'
old=json.loads((O/'analysis_three_20261026/comparison.json').read_text())
manifest=json.loads((O/'analysis_three_20261026/analysis_manifest.json').read_text())
for p in [cp,rp,tp]:assert sha(p)==manifest['sources'][str(p.relative_to(ROOT))]
co=json.loads(cp.read_text());arms=['llm_v61','catboost_llm'];rows=read(rp)
xs={a:{} for a in arms}
for r in rows:
 if r['status']=='PARSED':xs[r['arm']].setdefault(r['case_id'],{})[r['repeat']]=[r['parsed']['prediction']['2023'][k] for k in ITEMS]
ids=[c for c in co['primary_eligible'] if all(set(xs[a].get(c,{}))=={0,1,2} for a in arms)];assert len(ids)==977
ys={r['case_id']:[r['observed_output']['items'][k] for k in ITEMS] for r in read(tp)};Y=np.array([ys[c] for c in ids],float)
X={a:np.array([[xs[a][c][i] for i in range(3)] for c in ids],float) for a in arms}
for p in (O/'five_repeat_preparation').glob('*_predictions_private.jsonl'):
 assert sha(p)==manifest['sources'][str(p.relative_to(ROOT))]
 b={r['case_id']:r['prediction_real2023'] for r in read(p)};X[p.name.removesuffix('_predictions_private.jsonl')]=np.array([b[c] for c in ids],float)[:,None,:]
L={a:abs(x-Y[:,None,:]).mean(2) for a,x in X.items()};T={a:abs(x.sum(2)-Y.sum(1)[:,None]) for a,x in X.items()}
for a,l in L.items():assert np.isclose(l.mean(),old['primary_complete_three']['models'][a]['item_mae'])
rng=np.random.default_rng(20261027);n=len(ids)
idx=rng.integers(0,n,(10000,n));contr={}
for ref in ['llm_v61','catboost_mae']:
 d=L['catboost_llm']-L[ref];out=[]
 for i in range(3):
  di=d[:,i];ci=np.quantile(di[idx].mean(1),[.0125,.9875]);out.append({'repeat':i+1,'difference':float(di.mean()),'bonferroni_97_5_interval':ci.tolist()})
 avg=d.mean(1);contr[ref]={'single_repeats':out,'mean_response_loss':{'difference':float(avg.mean()),'bonferroni_97_5_interval':np.quantile(avg[idx].mean(1),[.0125,.9875]).tolist()},'households_sign_switch_across_repeats':int(((d.min(1)<-1)&(d.max(1)>1)).sum())}
del idx
metrics={a:{'item_mae_per_repeat':l.mean(0).tolist(),'total_mae_per_repeat':T[a].mean(0).tolist(),'mean_response_item_mae':float(l.mean()),'mean_prediction_item_mae':float(abs(X[a].mean(1)-Y).mean())} for a,l in L.items()}
# Finite empirical replay: independent uniform draw per household and arm.
# Conditional generation sensitivity only; NOT population CI or new independent runs.
sim={a:[] for a in arms};simtot={a:[] for a in arms}
for start in range(0,10000,200):
 for a in arms:
  sel=rng.integers(0,3,(200,n));v=L[a][np.arange(n)[None,:],sel];sim[a].extend(v.mean(1));simtot[a].extend(T[a][np.arange(n)[None,:],sel].mean(1))
summary=lambda v:{'mean':float(np.mean(v)),'sd':float(np.std(v,ddof=1)),'empirical_2_5_50_97_5':np.quantile(v,[.025,.5,.975]).tolist(),'min':float(np.min(v)),'max':float(np.max(v))}
res={'cohort_n':n,'seed':20261027,'new_api_calls':0,'refits':0,'metrics':metrics,'contrasts':contr,'random_single_draw_replay':{'draws':10000,'method':'Independent uniform observed repeat per household per arm, fixed977households; conditional finite-three-draw sensitivity, NOT confidence intervals or proof of future reproducibility','item_mae':{a:summary(v) for a,v in sim.items()},'total_mae':{a:summary(v) for a,v in simtot.items()},'hybrid_minus_basic':summary(np.array(sim['catboost_llm'])-sim['llm_v61']),'hybrid_minus_catboost':summary(np.array(sim['catboost_llm'])-L['catboost_mae'].mean()),'hybrid_better_basic_fraction':float(np.mean(np.array(sim['catboost_llm'])<sim['llm_v61'])),'hybrid_better_catboost_fraction':float(np.mean(np.array(sim['catboost_llm'])<L['catboost_mae'].mean()))},'sources':{str(p.relative_to(ROOT)):sha(p) for p in [cp,rp,tp,Path(__file__)]},'limits':['Posthoc sensitivity, not newly preregistered confirmatory tests. Repeat-wise intervals adjust two contrasts within repeat, not all exploratory comparisons.','Original score averages response errors, not predictions; mean-prediction ensemble is a different estimand.','Complete paired977 held constant; does not assess single-call failure attrition.','Does not establish repeat sufficiency for1B or other providers, nor training variability.']}
p=ROOT/'docs/evidence/phase1a_single_draw_20261027.json';assert not p.exists();p.write_text(json.dumps(res,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in res.items() if k not in ['sources','metrics']},ensure_ascii=False,indent=2));print(json.dumps({a:metrics[a] for a in arms+['catboost_mae']},indent=2))
