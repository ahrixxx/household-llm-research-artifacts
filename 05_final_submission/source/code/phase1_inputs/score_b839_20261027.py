"""Pure grouped loss aggregation; no provider access and no automatic target loading."""
from collections import defaultdict
import numpy as np

def score_case_predictions(roles,targets,predictions):
 """Each case -> year ->12 real2023 amounts. Caller supplies matched units."""
 families={r['case_id']:r['family'] for r in roles}
 assert set(targets)<=set(families)
 common=sorted(c for c in targets if all(c in arm and set(arm[c])==set(targets[c]) for arm in predictions.values()))
 result={};family_losses={}
 for name,arm in predictions.items():
  metrics=defaultdict(list);byfamily=defaultdict(list)
  for c in common:
   errors=[]
   for year,y in targets[c].items():
    pred=np.array(arm[c][year],float);y=np.array(y,float)
    assert pred.shape==y.shape==(12,) and np.isfinite(pred).all() and (pred>=0).all() and np.isfinite(y).all()
    errors.append(pred-y)
   e=np.array(errors)
   v=np.array([abs(e).mean(),abs(e.sum(1)).mean(),e.sum(1).mean()])
   byfamily[families[c]].append(v);metrics['events'].append(v)
  fs=sorted(byfamily);vals=np.array([np.mean(byfamily[f],axis=0) for f in fs])
  result[name]={'families':len(fs),'events':len(common),'family_weighted':dict(zip(['item_mae','total_mae','total_bias'],vals.mean(0).tolist())) if len(fs) else None,'event_weighted':dict(zip(['item_mae','total_mae','total_bias'],np.mean(metrics['events'],axis=0).tolist())) if common else None}
  family_losses[name]={f:float(v[0]) for f,v in zip(fs,vals)}
 return {'matched_events':len(common),'unmatched_events':len(targets)-len(common),'models':result},family_losses
