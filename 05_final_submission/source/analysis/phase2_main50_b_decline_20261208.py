"""Offline decomposition; does not infer motives from balance thresholds."""
import json, statistics as s, hashlib
from pathlib import Path
R=Path(__file__).resolve().parents[1]; L=R/'outputs/phase2_main50_v53_live';O=R/'outputs/phase2_main50_b_decline_20261208';O.mkdir(exist_ok=True)
source=L/'completion_analysis_20261205/paths_private.json';ps=[p for p in json.loads(source.read_text()) if p['condition']=='B'];ds={};hashes={str(source):hashlib.sha256(source.read_bytes()).hexdigest()}
for f in (L/'records_prompt_v53_full_memory').glob('*/config/run.json'):
 j=json.loads(f.read_text())
 if j['namespace']['condition']=='B':ds[j['namespace']['household']]=(f.parent.parent,j['data']['environment'])
rows=[]
for p in ps:
 h=p['household'];d,e=ds[h];f=d/'profile/fixed.json';obs=json.loads(f.read_text())['data']['observed'];hashes[str(f)]=hashlib.sha256(f.read_bytes()).hexdigest();past=sum(obs['past_spending']['consumption_krw'].values())*111.59/107.72;m=p['months'];v=[x['consumption'] for x in m];avg=s.mean(v[:12]);initial=sum(obs['assets'].values());cuts=[]
 for i in range(1,24):
  if v[i]<v[i-1]:
   prev=m[i-1];cur=m[i];cuts.append(dict(month=i+1,drop=v[i-1]-v[i],previous_assets=prev['financial_assets_end'],previous_arrears=prev['arrears_end'],current_arrears=cur['arrears_end'],withdrawal=cur['deposit_out'],assets_cover_prev_consumption=prev['financial_assets_end']/v[i-1] if v[i-1] else None))
 rows.append(dict(h=h,past=past,m1=v[0],avg12=avg,m12=v[11],m24=v[23],initial_assets=initial,initial_cut=past-v[0],later_cut=v[0]-avg,share=obs['target_income_share'],ui=any(e['ui_schedule']),m1_assets=m[0]['financial_assets_end'],m1_arrears=m[0]['arrears_end'],m1_deposit_in=m[0]['deposit_in'],ever_arrears12=any(x['arrears_end']>0 for x in m[:12]),cuts=cuts,items_past={k:x*111.59/107.72 for k,x in obs['past_spending']['consumption_krw'].items()},items_m1=m[0]['consumption_items']))
past=s.mean(x['past'] for x in rows);first=s.mean(x['m1'] for x in rows);avg=s.mean(x['avg12'] for x in rows);cuts=[c for x in rows for c in x['cuts'] if c['month']<=12];later=[x for x in rows if x['later_cut']>0]
a=dict(n=50,past=past,first=first,avg12=avg,first_pct=(first/past-1)*100,year_pct=(avg/past-1)*100,initial_component_pp=(past-first)/past*100,later_component_pp=(first-avg)/past*100,initial_share_of_gap=(past-first)/(past-avg),first_lower=sum(x['m1']<x['past'] for x in rows),later_lower=len(later),first_lower_with_assets=sum(x['m1']<x['past'] and x['m1_assets']>0 for x in rows),first_lower_without_arrears=sum(x['m1']<x['past'] and not x['m1_arrears'] for x in rows),first_lower_with_deposit_in=sum(x['m1']<x['past'] and x['m1_deposit_in']>0 for x in rows),cut_events12=len(cuts),cut_events_previous_assets_above_12months=sum(c['assets_cover_prev_consumption'] is not None and c['assets_cover_prev_consumption']>=12 for c in cuts),cut_events_previous_assets_below_3months=sum(c['assets_cover_prev_consumption'] is not None and c['assets_cover_prev_consumption']<3 for c in cuts),cut_events_arrears=sum(c['previous_arrears']>0 or c['current_arrears']>0 for c in cuts),later_lower_without_any_arrears12=sum(not x['ever_arrears12'] for x in later),items={k:dict(past=s.mean(x['items_past'][k] for x in rows),m1=s.mean(x['items_m1'][k] for x in rows)) for k in rows[0]['items_past']},paid_calls=0)
a['top5_initial_gap']=[{k:x[k] for k in ['h','past','m1','avg12','initial_cut','initial_assets','m1_assets']} for x in sorted(rows,key=lambda x:x['initial_cut'],reverse=True)[:5]]
a['top5_share_gap']=sum(x['initial_cut'] for x in sorted(rows,key=lambda x:x['initial_cut'],reverse=True)[:5])/sum(x['initial_cut'] for x in rows)
for label,rr in [('ui',[x for x in rows if x['ui']]),('no_ui',[x for x in rows if not x['ui']])]:a[label]=dict(n=len(rr),initial_pct=(sum(x['m1'] for x in rr)/sum(x['past'] for x in rr)-1)*100,year_pct=(sum(x['avg12'] for x in rr)/sum(x['past'] for x in rr)-1)*100)
(O/'audit.json').write_text(json.dumps(a,ensure_ascii=False,indent=2));(O/'households_private.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));(O/'hashes_private.json').write_text(json.dumps(hashes,indent=2));print(json.dumps(a,ensure_ascii=False,indent=2))
a['zero_consumption_households12']=sum(any(m['consumption']==0 for m in p['months'][:12]) for p in ps)
a['zero_consumption_months12']=sum(m['consumption']==0 for p in ps for m in p['months'][:12])
a['initial_individual_median_pct']=s.median((x['m1']/x['past']-1)*100 for x in rows)
rr=sorted(rows,key=lambda x:x['initial_cut'],reverse=True)[5:]
a['year_without_top5_pct']=(sum(x['avg12'] for x in rr)/sum(x['past'] for x in rr)-1)*100
(O/'audit.json').write_text(json.dumps(a,ensure_ascii=False,indent=2))
