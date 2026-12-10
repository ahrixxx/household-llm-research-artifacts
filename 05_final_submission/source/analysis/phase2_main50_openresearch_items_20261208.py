"""Offline paired item audit; empirical categories are approximate, not identical."""
import json,statistics as s,hashlib
from pathlib import Path
R=Path(__file__).resolve().parents[1];src=R/'outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json';raw=src.read_bytes();P={(p['household'],p['condition']):p for p in json.loads(raw)};hs=sorted({h for h,c in P});O=R/'outputs/phase2_main50_openresearch_items_20261208';O.mkdir(exist_ok=True)
items=list(P[hs[0],'B']['months'][0]['consumption_items']);out={}
def stats(v):return dict(mean=s.mean(v),median=s.median(v),sd=s.stdev(v),higher=sum(x>1e-7 for x in v),same=sum(abs(x)<=1e-7 for x in v),lower=sum(x< -1e-7 for x in v))
for n in [12,24]:
 ds={k:[] for k in items+['total','food_dining','transport','education','rent_current','other_housing','other_cash_spending','food_housing_transport','food_rent_transport']}
 for h in hs:
  totals={}
  for c in ['B','C']:
   ms=P[h,c]['months'][:n];t={k:sum(m['consumption_items'][k]*(1 if m['month']<=12 else 111.59/114.18) for m in ms)/n for k in items}
   t['total']=sum(t.values());t['food_dining']=t['food']+t['dining_out'];t['transport']=t['public_transport']+t['vehicle_maintenance'];t['education']=t['private_education']+t['public_education']
   for k in ['rent_current','other_cash_spending']:t[k]=sum(m[k]*(1 if m['month']<=12 else 111.59/114.18) for m in ms)/n
   t['other_housing']=t['housing']-t['rent_current'];t['food_housing_transport']=t['food_dining']+t['housing']+t['transport'];t['food_rent_transport']=t['food_dining']+t['rent_current']+t['transport'];totals[c]=t
  for k in ds:ds[k].append(totals['C'][k]-totals['B'][k])
 a={k:stats(v) for k,v in ds.items()};a['share_food_housing_transport']=a['food_housing_transport']['mean']/a['total']['mean'];a['share_food_rent_transport']=a['food_rent_transport']['mean']/a['total']['mean'];out[n]=a
assert src.read_bytes()==raw
(O/'audit.json').write_text(json.dumps(dict(results=out,source_sha256=hashlib.sha256(raw).hexdigest(),paid_calls=0),ensure_ascii=False,indent=2));print(json.dumps(out,ensure_ascii=False,indent=2))
