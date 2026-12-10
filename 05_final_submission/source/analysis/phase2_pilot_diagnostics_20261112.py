"""Read-only choice/constraint/execution diagnostics. Never infer latent motives."""
from copy import deepcopy

def leaves(x,path=''):
 out={}
 for k,v in x.items():
  p=path+'/'+k
  if isinstance(v,dict):out.update(leaves(v,p))
  else:out[p]=v
 return out

def diff(first,last):
 a,b=leaves(first),leaves(last)
 return [dict(path=p,first=a.get(p),executed=b.get(p)) for p in sorted(set(a)|set(b)) if a.get(p)!=b.get(p)]

def arrears_diagnostic(opened,observed,execution):
 """Fixed study: no fees, all existing deposits/ETF liquidatable at decision price.
 CBDC cannot cover obligations. Keep chosen consumption/other spending unchanged.
 Counterfactual resources are diagnostics, not mandatory liquidation or legal solvency.
 """
 calc=execution['calculation'];close=execution['closing_state'];choice=execution['action']
 claims=sum(calc['priority']['claims_before_krw'].values());arrears=sum(close['arrears_krw'].values())
 cash_spending=sum(choice['consumption_krw'].values())-sum(choice['cbdc_use_krw'].values())+sum(choice['other_cash_spending_krw'].values())
 liquid=opened['cash_krw']+opened['deposit_krw']+opened['etf_units']*observed['etf_price_krw']
 available=liquid-cash_spending
 if not arrears:label='NO_CLOSING_ARREARS'
 elif available>=claims:label='RESOURCES_SUFFICIENT_IF_REALLOCATED_GIVEN_SELECTED_SPENDING'
 else:label='RESOURCES_INSUFFICIENT_GIVEN_SELECTED_SPENDING'
 # The second label does not assert necessity: lower chosen spending may pay claims.
 return dict(classification=label,claims_krw=claims,closing_arrears_krw=arrears,
  opening_unrestricted_liquid_value_krw=liquid,selected_cash_spending_krw=cash_spending,
  resources_after_selected_spending_krw=available,
  shortfall_after_selected_spending_krw=max(0,claims-available),
  shortfall_even_at_zero_spending_krw=max(0,claims-liquid),
  chosen_deposit_withdrawal_krw=max(0,-choice['deposit_delta_krw']),chosen_etf_sale_units=choice['sell_units'],
  held_deposit_before_interest_krw=close['deposit_krw']-calc.get('deposit_interest_krw',0),
  held_etf_units=close['etf_units'],valuation='decision-time price; no CBDC or property; zero study fees',
  motive='NOT_INFERRED',reason_review_required=arrears>0,
  forced_liquidation_performed=False)

def audit_store(store,horizon=24):
 rows=[]
 for event in store.list('event'):
  if event['data'].get('type')!='economic_environment':continue
  m=event['month'];prefix=f'm{m:03d}';obs=event['data']['observed'];opened=store.get('state',prefix+'_open')
  choices=sorted([c for c in store.list('choice') if c['month']==m],key=lambda c:c['id'])
  execution=store.get('execution',prefix);failure=[f['id'] for f in store.list('failure') if f['month']==m]
  attempts=[]
  for c in choices:
   key=c['id'].split('/')[1];a=store.get('audit',key)
   origin=store.get('audit',key+'_response_origin')
   attempts.append(dict(choice_id=c['id'],response_id=origin['data']['final_response_id'] if origin else 'response/'+key,
    schema_reanswered=origin['data']['schema_reanswered'] if origin else False,
    asset_payment_reason=c['data'].get('asset_payment_reason'),action=deepcopy(c['data']['action']),
    stated_reason=deepcopy(c['data']['explanation']),reason_epistemic_status='MODEL_SELF_REPORT_NOT_VERIFIED_CAUSAL_MOTIVE',
    feasible=a['data']['feasibility']['valid'] if a else None,
    violations=deepcopy(a['data']['feasibility']['violations']) if a else None,
    factual_and_action_audit=deepcopy(a['data']['consistency']) if a else None,
    environment_understanding=deepcopy(a['data']['environment_understanding']) if a else None))
  first=choices[0] if choices else None
  executed=execution['data'] if execution else None
  label='NO_PARSED_INITIAL_CHOICE' if not first else 'NO_EXECUTION' if not execution else 'EXECUTED_INITIAL_CHOICE' if executed['choice_id']==first['id'] else 'EXECUTED_AFTER_RESELECTION'
  row=dict(month=m,status=label,attempts=attempts,failure_ids=failure,execution_id=execution['id'] if execution else None,
   executed_action=deepcopy(executed['action']) if execution else None,
   changed_fields=diff(first['data']['action'],executed['action']) if first and execution else None,
   economic_diagnostic=arrears_diagnostic(opened['data'],obs,executed) if execution else None,
   causal_attribution='No automatic inference of voluntary behavior or reflection effect',
   stage_order=['plan','first_choice','feasibility_feedback_if_any','revised_choice_if_any','execution'])
  rows.append(row)
 executed_months=[r['month'] for r in rows if r['execution_id']]
 return dict(namespace=store.namespace,months=sorted(rows,key=lambda x:x['month']),executed_months=executed_months,
  missing_execution_months=[m for m in range(1,horizon+1) if m not in executed_months],missing_filled_as_zero=False,
  paid_calls=0,source_mutations=0)
