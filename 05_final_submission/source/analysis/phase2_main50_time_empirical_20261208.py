"""Read-only time-path and fixed empirical-comparison audit; no model calls."""
import json,hashlib,statistics,collections
from pathlib import Path
R=Path(__file__).resolve().parents[1];L=R/'outputs/phase2_main50_v53_live';O=R/'outputs/phase2_main50_time_empirical_20261208';O.mkdir(exist_ok=True)
source=L/'completion_analysis_20261205/paths_private.json';ps=json.loads(source.read_text());P={(p['household'],p['condition']):p for p in ps};hs=sorted({h for h,c in P});meta={};hashes={str(source.relative_to(R)):hashlib.sha256(source.read_bytes()).hexdigest()}
for f in (L/'records_prompt_v53_full_memory').glob('*/config/run.json'):
 j=json.loads(f.read_text());ns=j['namespace'];e=j['data']['environment'];h=ns['household'];c=ns['condition'];pf=f.parent.parent/'profile/fixed.json';obs=json.loads(pf.read_text())['data']['observed'];past=obs['past_spending'];assert past['reference_year']==2022
 meta[h,c]=dict(ui=e['ui_schedule'],past=sum(past['consumption_krw'].values()),share=obs['target_income_share'],eligible=e['rules']['cbdc_eligible_items'])
 for q in [f,pf]:hashes[str(q.relative_to(R))]=hashlib.sha256(q.read_bytes()).hexdigest()
def stats(v):
 v=list(v);return dict(n=len(v),mean=statistics.mean(v),median=statistics.median(v),sd=statistics.stdev(v) if len(v)>1 else 0,lower=sum(x<0 for x in v),same=sum(x==0 for x in v),higher=sum(x>0 for x in v))
def vals(h,c,key='consumption'):return [m[key] for m in P[h,c]['months']]
monthly={c:[statistics.mean(vals(h,c)[i] for h in hs) for i in range(24)] for c in ['B','C','D0','D1']}
period={c:{f'{a}-{b}':statistics.mean(v for h in hs for v in vals(h,c)[a-1:b]) for a,b in [(1,3),(4,6),(7,12),(13,18),(19,24)]} for c in monthly}
ui_h=[h for h in hs if any(meta[h,'B']['ui'])];events={h:max(i+1 for i,v in enumerate(meta[h,'B']['ui']) if v>0) for h in ui_h};ui={}
for c in monthly:
 before=[];after=[];prior=[];changes=[];prior_changes=[];window_pre=[];window_post=[];withdraw_pre=[];withdraw_post=[]
 for h in ui_h:
  e=events[h];v=vals(h,c);before.append(v[e-1]);after.append(v[e]);prior.append(v[e-2]);changes.append(v[e]-v[e-1]);prior_changes.append(v[e-1]-v[e-2]);window_pre.append(statistics.mean(v[e-3:e]));window_post.append(statistics.mean(v[e:e+3]));w=vals(h,c,'deposit_out');withdraw_pre.append(statistics.mean(w[e-3:e]));withdraw_post.append(statistics.mean(w[e:e+3]))
 ui[c]=dict(n=len(ui_h),last_payment_months=dict(collections.Counter(events.values())),last_to_first=stats(changes),aggregate_pct=(sum(after)/sum(before)-1)*100,individual_pct=stats((b/a-1)*100 for a,b in zip(before,after) if a),previous_transition=stats(prior_changes),pre3_mean=statistics.mean(window_pre),post3_mean=statistics.mean(window_post),pre3_post3_pct=(sum(window_post)/sum(window_pre)-1)*100,pre3_deposit_out=statistics.mean(withdraw_pre),post3_deposit_out=statistics.mean(withdraw_post),event_means={str(k):statistics.mean(vals(h,c)[events[h]-1+k] for h in ui_h) for k in range(-2,4)})
kli={}
for label,cut in [('all',0),('share50',.5),('share70',.7)]:
 hh=[h for h in hs if meta[h,'B']['share']>=cut];past=[meta[h,'B']['past']*111.59/107.72 for h in hh];now=[statistics.mean(vals(h,'B')[:12]) for h in hh];kli[label]=dict(n=len(hh),past_2023price_mean=statistics.mean(past),first12_mean=statistics.mean(now),aggregate_pct=(sum(now)/sum(past)-1)*100,individual_pct=stats((b/a-1)*100 for a,b in zip(past,now) if a))
windows={}
for c,b in [('C','B'),('D0','B'),('D1','B'),('D1','D0')]:
 windows[c+'-'+b]={}
 for n in [3,4,12,24]:
  ds=[sum(vals(h,c,'real_consumption')[:n])-sum(vals(h,b,'real_consumption')[:n]) for h in hs];pay=sum(sum(vals(h,c,'real_payment')[:n])-sum(vals(h,b,'real_payment')[:n]) for h in hs)
  windows[c+'-'+b][n]=dict(difference=stats(ds),monthly_equivalent=statistics.mean(ds)/n,ratio=sum(ds)/pay if pay else None)
elig={}
for n in [12,24]:
 d={}
 for kind in ['eligible','ineligible']:
  differences=[]
  for h in hs:
   totals={}
   for c in ['C','D0']:
    totals[c]=sum(v*(1 if m['month']<=12 else 111.59/114.18) for m in P[h,c]['months'][:n] for k,v in m['consumption_items'].items() if (k in meta[h,c]['eligible'])==(kind=='eligible'))
   differences.append(totals['D0']-totals['C'])
  d[kind]=stats(differences)
 elig[n]=d
result=dict(monthly_nominal=monthly,period_nominal=period,ui=ui,kli=kli,window_real=windows,eligible_comparison_real=elig,paid_calls=0)
(O/'audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));(O/'source_hashes_private.json').write_text(json.dumps(hashes,indent=2));print(json.dumps(result,ensure_ascii=False))
