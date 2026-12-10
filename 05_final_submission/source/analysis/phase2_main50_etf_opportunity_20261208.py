"""Read-only one-share probes against the actual v53 ledger. No model calls."""
import json,hashlib,collections
from copy import deepcopy
from pathlib import Path
import phase2_main100_aggregate_20261130 as agg
R=Path(__file__).resolve().parents[1];L=R/'outputs/phase2_main50_v53_live';O=R/'outputs/phase2_main50_etf_opportunity_20261208'
def main():
 rows=[];readers=[]
 for r,c,e in agg.environments([r for r in agg.roster() if r['batch']==1]):
  reader=agg.Reader(L,dict(household=r['sample_id'],condition=c,repeat=0));readers.append(reader)
  cfg=reader.get('config','run');assert agg.digest(cfg['environment'])==agg.digest(e.contract())
  state=reader.get('state','initial');assert state==e.initial_state()
  for m in range(1,25):
   key=f'm{m:03d}';ex=reader.get('execution',key);obs=e.observe(state,m);opened=e.open_month(state,m,obs)
   assert opened==reader.get('state',key+'_open')
   action=ex['requested_action'];base=e.preview(deepcopy(opened),deepcopy(obs),deepcopy(action))
   assert base['valid'] and all(ex.get(k)==v for k,v in base.items())
   before=agg.digest([opened,obs,ex]);cost=obs['etf_price_krw']+(obs['etf_price_krw']*e.rules.buy_fee_bps+9999)//10000
   label='SELECTED' if action['buy_units']>0 else None;codes=[];reallocation=False
   if label is None:
    a=deepcopy(action);a['buy_units']=1;p=e.preview(deepcopy(opened),deepcopy(obs),a);codes=[v['code'] for v in p['violations']]
    if p['valid']:
     # A feasible alternative must not reduce consumption or mandatory payments.
     assert p['action']['consumption_krw']==ex['action']['consumption_krw']
     assert p['calculation']['mandatory_payment']==ex['calculation']['mandatory_payment']
     label='FEASIBLE_WITH_OTHER_CHOICES_FIXED'
    elif 'NEW_FINANCIAL_PURCHASE_WHILE_ARREARS' in codes:label='ARREARS_RULE'
    elif set(codes)=={'CASH_BUDGET'}:label='CASH_BUDGET_WITH_OTHER_CHOICES_FIXED'
    else:label='OTHER_CONSTRAINT'
    if not p['valid'] and action['deposit_delta_krw']>0:
     a=deepcopy(action);a['buy_units']=1;a['deposit_delta_krw']=max(0,a['deposit_delta_krw']-cost)
     q=e.preview(deepcopy(opened),deepcopy(obs),a);reallocation=q['valid']
     if reallocation:
      assert q['action']['consumption_krw']==ex['action']['consumption_krw']
      for field in ['insurance_cash_krw','debt_cash_krw','current_rent_paid_krw','old_rent_arrears_paid_krw','late_cost_cash_krw']:
       assert q['calculation'][field]==ex['calculation'][field]
   assert before==agg.digest([opened,obs,ex]);assert base['calculation']['liquid_asset_identity_residual_krw']==0
   rows.append(dict(household=r['sample_id'],condition=c,month=m,label=label,violation_codes=codes,one_share_cost_krw=cost,deposit_reallocation_feasible=reallocation,positive_deposit_selected=action['deposit_delta_krw']>0))
   state=ex['closing_state']
 assert len(rows)==4800 and all(r.verify_unchanged() for r in readers)
 summary={}
 for c in agg.CONDITIONS:
  ms=[x for x in rows if x['condition']==c]
  summary[c]=dict(months=len(ms),counts=dict(collections.Counter(x['label'] for x in ms)),reallocation_additional_months=sum(x['deposit_reallocation_feasible'] for x in ms),feasible_nonbuy_households=len({x['household'] for x in ms if x['label']=='FEASIBLE_WITH_OTHER_CHOICES_FIXED'}),feasible_or_reallocation_nonbuy_months=sum(x['label']=='FEASIBLE_WITH_OTHER_CHOICES_FIXED' or x['deposit_reallocation_feasible'] for x in ms),violation_counts=dict(collections.Counter(v for x in ms for v in x['violation_codes'])))
 O.mkdir(exist_ok=True);(O/'rows_private.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));(O/'summary.json').write_text(json.dumps(dict(conditions=summary,ledger_replays=4800,source_unchanged=True,paid_calls=0,one_share_cost_range=[min(x['one_share_cost_krw'] for x in rows),max(x['one_share_cost_krw'] for x in rows)]),ensure_ascii=False,indent=2));(O/'source_hashes_private.json').write_text(json.dumps({p:h for r in readers for p,h in r.hashes.items()},indent=2));print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
