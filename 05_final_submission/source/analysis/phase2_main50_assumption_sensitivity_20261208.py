"""Offline reduced-model sensitivity, not a change to frozen experiment."""
import json,hashlib,statistics as st
from pathlib import Path
import numpy as np
from phase2_benchmark590_runner_20261119 import Worker
from phase2_terminal8_20261119 import flows
from phase2_rational_simple.terminal_value_v1 import TerminalValue
from phase2_rational_simple.model import solve
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/phase2_main50_assumption_sensitivity_20261208'
def main():
 sources=[ROOT/'outputs/phase2_main50_comparison_audit_20261130/households_private.json',ROOT/'outputs/phase2_benchmark590_final_aggregate_20261119/household_metrics_private.json']
 hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
 mapping=json.loads(sources[0].read_text());saved={r['record_id']:r for r in json.loads(sources[1].read_text())}
 w=Worker(); rows=[]
 specs=[('baseline',.9898,1.),('delta_098',.98,1.),('delta_0995',.995,1.),('future_net_080',.9898,.8),('future_net_120',.9898,1.2)]
 for i,r in enumerate(mapping):
  e=w.environment(r['record_id']); y,rent=flows(e);a=(e.initial_state()['cash_krw']+e.initial_state()['deposit_krw'])/10000;tv=TerminalValue(e)
  for name,d,f in specs:
   outputs={}
   for horizon in ([240,480,960,1920] if name=='delta_0995' else [240,480,960]):
    out=solve(np.r_[y,np.full(horizon-24,tv.net*f/10000)],np.r_[np.ones(12),np.full(horizon-12,114.18/111.59)],np.r_[rent,np.full(horizon-24,tv.rent/10000)],a,delta=d)
    if out['status']=='SOLVED':outputs[horizon]=dict(consumption=out['consumption'][:24],assets_end=out['assets_end'][23],monthly=st.mean(out['consumption'][:24]))
    else:outputs[horizon]=dict(status=out['status'])
   if 1920 in outputs:
    outputs[1920]['max_difference_from960_krw']=max(abs(x-z) for x,z in zip(outputs[960]['consumption'],outputs[1920]['consumption']))*10000
   row=dict(household=r['pilot_id'],scenario=name,delta=d,future_net_multiplier=f,results=outputs)
   if 'monthly' in outputs[240] and 'monthly' in outputs[480]:
    row['horizon_480_960_max_difference_krw']=max(abs(x-z) for x,z in zip(outputs[480]['consumption'],outputs[960]['consumption']))*10000
    row['horizon_max_month_difference_krw']=max(abs(x-z) for x,z in zip(outputs[240]['consumption'],outputs[480]['consumption']))*10000
    if name=='baseline':row['saved_baseline_monthly_difference_krw']=outputs[480]['monthly']*10000-saved[r['record_id']]['consumption14_nominal_krw']/24
   rows.append(row)
  if (i+1)%10==0:print('households',i+1,flush=True)
 summary={}
 for name,d,f in specs:
  rr=[r for r in rows if r['scenario']==name];good=[r for r in rr if 'monthly' in r['results'][480]]
  summary[name]=dict(completed=len(good),failed=len(rr)-len(good),mean_monthly_wan=st.mean(r['results'][480]['monthly'] for r in good) if good else None,median_monthly_wan=st.median(r['results'][480]['monthly'] for r in good) if good else None,mean_assets_end_wan=st.mean(r['results'][480]['assets_end'] for r in good) if good else None,max_480_960_difference_krw=max(r.get('horizon_480_960_max_difference_krw',float('inf')) for r in rr),max_240_480_difference_krw=max((r.get('horizon_max_month_difference_krw',float('inf')) for r in rr),default=None))
 maxerr=max(abs(r['saved_baseline_monthly_difference_krw']) for r in rows if r['scenario']=='baseline')
 assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in hashes.items())
 OUT.mkdir(exist_ok=True)
 (OUT/'households_private.json').write_text(json.dumps(rows,indent=2));(OUT/'summary.json').write_text(json.dumps(dict(scenarios=summary,baseline_max_saved_difference_krw=maxerr,source_unchanged=True,paid_calls=0,method='finite-horizon reduced CRRA sensitivity; 240 vs480 numerical check; not new common-ledger replay',future_net_stress='arbitrary +/-20% diagnostic scenarios, not empirical estimates or confidence bounds'),indent=2));(OUT/'source_hashes_private.json').write_text(json.dumps(hashes,indent=2))
 print(json.dumps(dict(scenarios=summary,baseline_max_saved_difference_krw=maxerr),indent=2))
if __name__=='__main__':main()
