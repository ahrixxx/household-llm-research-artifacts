"""Pure offline scorer. Caller supplies arrays; this module never opens target files.
Arm matrices are case -> (repeat_id ->12 amounts). All results use loss before averaging.
"""
import numpy as np
ARMS=('llm_v61','catboost_llm')
def score(assigned,eligible,targets,anchors,arms,baselines,repeats=3,bootstrap_draws=10000):
 assert len(assigned)==len(set(assigned)) and len(eligible)==len(set(eligible)) and set(eligible)<=set(assigned)
 assert set(arms)==set(ARMS)
 for c in assigned:
  assert np.shape(targets[c])==(12,) and np.shape(anchors[c])==(12,)
 for arm in ARMS:
  assert set(arms[arm])<=set(assigned)
  for c,draws in arms[arm].items():
   assert set(draws)<=set(range(repeats))
   for v in draws.values():assert np.shape(v)==(12,) and np.isfinite(v).all() and (np.array(v)>=0).all()
 complete=[c for c in eligible if all(set(arms[a].get(c,{}))==set(range(repeats)) for a in ARMS)]
 available=[c for c in assigned if all(arms[a].get(c) for a in ARMS)]
 def block(ids):
  if not ids:return {'households':0,'models':{},'comparisons':{}}
  models={};losses={};Y=np.array([targets[c] for c in ids]);A=np.array([anchors[c] for c in ids])
  for name in [*ARMS,*baselines]:
   X=[np.array(list(arms[name][c].values())) if name in ARMS else np.array([baselines[name][c]]) for c in ids]
   es=[x-y for x,y in zip(X,Y)];loss=np.array([abs(e).mean() for e in es]);losses[name]=loss
   changes=np.array([x.mean(axis=0).sum()-a.sum() for x,a in zip(X,A)])
   models[name]={'item_mae':float(loss.mean()),'total_mae':float(np.mean([abs(e.sum(axis=1)).mean() for e in es])),'total_bias':float(np.mean([e.sum(axis=1).mean() for e in es])),'mean_total_change':float(changes.mean()),'between_household_mean_prediction_change_sd':float(changes.std(ddof=1)) if len(ids)>1 else None,'repeat_total_sd_mean':float(np.mean([x.sum(axis=1).std(ddof=1) for x in X if len(x)>1])) if name in ARMS and any(len(x)>1 for x in X) else None,'repeat_sd_eligible_households':sum(len(x)>1 for x in X) if name in ARMS else None}
  rng=np.random.default_rng(20261024);ix=rng.integers(0,len(ids),size=(bootstrap_draws,len(ids)));comparisons={}
  for other in (['catboost_mae','llm_v61'] if len(ids)>1 else []):
   d=losses['catboost_llm']-losses[other];boot=d[ix].mean(axis=1)
   comparisons[other]={'mean_delta':float(d.mean()),'ci95_descriptive':np.quantile(boot,[.025,.975]).tolist(),'ci97_5_two_primary_bonferroni':np.quantile(boot,[.0125,.9875]).tolist()}
  return {'households':len(ids),'models':models,'comparisons':comparisons}
 return {'assigned':len(assigned),'primary_eligible':len(eligible),'valid_draws':{a:sum(len(v) for v in arms[a].values()) for a in ARMS},'missing_draws':{a:len(assigned)*repeats-sum(len(v) for v in arms[a].values()) for a in ARMS},'primary_complete_three':block(complete),'all_assigned_available_sensitivity':block(available),'primary_eligible_available_sensitivity':block([c for c in available if c in set(eligible)]),'exposure_flagged_available_descriptive':block([c for c in available if c not in set(eligible)]),'no_prediction_in_one_or_more_arms':len(assigned)-len(available),'eligible_incomplete':len(eligible)-len(complete)}


def score_frozen_cohort(cohort_path, targets, anchors, arms, baselines, bootstrap_draws=10000):
 """Read verified membership only; targets must be supplied explicitly by the caller."""
 import json,hashlib
 from pathlib import Path
 p=Path(cohort_path)
 manifest=json.loads((p.parent/'manifest.json').read_text())
 assert hashlib.sha256(p.read_bytes()).hexdigest()==manifest['cohort_sha256'], 'Cohort changed'
 cohort=json.loads(p.read_text())
 assert len(cohort['assigned'])==manifest['assigned_cases']
 assert len(cohort['primary_eligible'])==manifest['primary_eligible_cases']
 assert set(cohort['assigned'])-set(cohort['primary_eligible'])==set(cohort['exposure_flagged'])
 return score(cohort['assigned'],cohort['primary_eligible'],targets,anchors,arms,baselines,repeats=cohort['repeats'],bootstrap_draws=bootstrap_draws)
