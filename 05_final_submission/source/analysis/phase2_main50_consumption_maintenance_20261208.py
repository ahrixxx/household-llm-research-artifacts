"""Offline constant-consumption review: feasible alternatives and other choices."""
import json,hashlib,collections,re
from pathlib import Path
import phase2_main100_aggregate_20261130 as a
R=Path(__file__).resolve().parents[1];L=R/'outputs/phase2_main50_v53_live';O=R/'outputs/phase2_main50_consumption_maintenance_20261208'
def main():
 src=L/'completion_analysis_20261205/paths_private.json';raw=src.read_bytes();ps=json.loads(raw)
 texts=json.loads((R/'outputs/phase2_main50_etf_reason_screen_20261208/texts_private.json').read_text());ti={(x['household'],x['condition'],x['month']):x for x in texts}
 cond={c:dict(constant_total=sum(len({m['consumption'] for m in p['months']})==1 for p in ps if p['condition']==c),constant_items=sum(all(m['consumption_items']==p['months'][0]['consumption_items'] for m in p['months']) for p in ps if p['condition']==c)) for c in a.CONDITIONS}
 ids={p['household'] for p in ps if p['condition']=='C' and len({m['consumption'] for m in p['months']})==1};rows=[];readers=[]
 for h,c,e in a.environments([r for r in a.roster() if r['batch']==1 and r['sample_id'] in ids]):
  if c!='C':continue
  hid=h['sample_id'];r=a.Reader(L,dict(household=hid,condition=c,repeat=0));readers.append(r);assert a.digest(r.get('config','run')['environment'])==a.digest(e.contract())
  ms=[];state=r.get('state','initial')
  for m in range(1,25):
   ex=r.get('execution',f'm{m:03d}');obs=e.observe(state,m);opened=e.open_month(state,m,obs);p=r.get(*ex['plan_id'].split('/'));actual=e.preview(opened,obs,ex['requested_action']);assert actual['valid'] and all(ex.get(k)==v for k,v in actual.items())
   alternative=e.preview(opened,obs,p['alternative_action']);different=alternative['valid'] and alternative['calculation']['consumption_total_krw']!=ex['calculation']['consumption_total_krw'];txt=ti[hid,c,m]
   ms.append(dict(month=m,alternative_valid=alternative['valid'],alternative_consumption_diff=(alternative['calculation']['consumption_total_krw']-ex['calculation']['consumption_total_krw']) if alternative['valid'] else None,other_asset_choices=[ex['requested_action'][k] for k in ['deposit_delta_krw','buy_units','sell_units']],plan_reason=txt['plan_reason'],asset_reason=txt['asset_reason'],reflection=txt.get('reflection',{}).get('text'),cash_end=ex['closing_state']['cash_krw'],deposit_end=ex['closing_state']['deposit_krw']))
   state=ex['closing_state']
  rows.append(dict(household=hid,feasible_other_consumption_months=sum(x['alternative_valid'] and x['alternative_consumption_diff']!=0 for x in ms),lower_alternative_months=sum(x['alternative_valid'] and x['alternative_consumption_diff']<0 for x in ms),higher_alternative_months=sum(x['alternative_valid'] and x['alternative_consumption_diff']>0 for x in ms),asset_action_changed=len({tuple(x['other_asset_choices']) for x in ms})>1,monthly=ms))
 assert len(rows)==len(ids)==28 and all(r.verify_unchanged() for r in readers) and hashlib.sha256(src.read_bytes()).hexdigest()==hashlib.sha256(raw).hexdigest()
 summary=dict(conditions=cond,cash_constant_households=28,cash_constant_with_feasible_consumption_alternative=sum(x['feasible_other_consumption_months']>0 for x in rows),cash_constant_with_asset_changes=sum(x['asset_action_changed'] for x in rows),cash_constant_with_lower_alternative=sum(x['lower_alternative_months']>0 for x in rows),cash_constant_with_higher_alternative=sum(x['higher_alternative_months']>0 for x in rows),replayed_months=672,paid_calls=0,source_unchanged=True)
 O.mkdir(exist_ok=True);(O/'rows_private.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));(O/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));(O/'source_hashes_private.json').write_text(json.dumps({p:h for r in readers for p,h in r.hashes.items()},indent=2));print(json.dumps(summary,ensure_ascii=False,indent=2));print([(r['household'],r['feasible_other_consumption_months'],r['asset_action_changed']) for r in rows])
if __name__=='__main__':main()
