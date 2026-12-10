"""Read-only v22 diagnostics; rent claims counted once, no latent motives inferred."""
from copy import deepcopy
import json
from phase2_pilot_diagnostics_20261112 import audit_store as legacy_audit
from phase2_integrated_v22.format_adapter import normalize
from phase2_integrated_v22.contracts import action
from phase2_integrated_v22.checks import understanding_truth
from phase2_integrated_v22.comprehension import assess

def arrears_diagnostic(opened,observed,execution):
 c=execution['calculation'];a=execution['action'];close=execution['closing_state']
 claims=sum(c['priority']['claims_before_krw'].values())+c['rent_claimed_krw']+opened['rent_arrears_krw']
 # Rent payment belongs to claims; remove current rent from chosen spending to avoid double count.
 spending=sum(a['consumption_krw'].values())-sum(a['cbdc_use_krw'].values())-a['housing_payment_krw']['current_rent']+sum(a['other_cash_spending_krw'].values())
 liquid=opened['cash_krw']+opened['deposit_krw']+opened['etf_units']*observed['etf_price_krw']
 arrears=sum(close['arrears_krw'].values())+close['rent_arrears_krw']
 label='NO_CLOSING_ARREARS' if not arrears else 'RESOURCES_SUFFICIENT_IF_REALLOCATED_GIVEN_SELECTED_NONRENT_SPENDING' if liquid-spending>=claims else 'RESOURCES_INSUFFICIENT_GIVEN_SELECTED_NONRENT_SPENDING'
 return dict(classification=label,claims_including_rent_krw=claims,closing_arrears_including_rent_krw=arrears,selected_nonrent_cash_spending_krw=spending,unrestricted_liquid_krw=liquid,shortfall_after_selected_nonrent_spending_krw=max(0,claims-liquid+spending),shortfall_at_zero_nonrent_spending_krw=max(0,claims-liquid),motive='NOT_INFERRED',forced_liquidation=False,reason_review_required=arrears>0)

def month_checks(store,m):
 k=f'm{m:03d}';ex=store.get('execution',k)
 if not ex:return None
 x=ex['data'];a=x['action'];action(a);c=x['calculation'];close=x['closing_state'];op=store.get('state',k+'_open')['data'];ob=store.get('event',k+'_environment')['data']['observed'];prev=store.get('state','initial' if m==1 else f'm{m-1:03d}_close')['data']
 choice=store.get('choice',x['choice_id'].split('/')[1]);origin=store.get('audit',choice['id'].split('/')[1]+'_response_origin');response_id=origin['data']['final_response_id'] if origin else choice['id'].replace('choice/','response/')
 raw=store.get('response',response_id.split('/')[1]);parsed,_=normalize('decide',json.loads(raw['data']['raw_text']),m)
 rent=a['housing_payment_krw'];pr=c['priority'];cash_consumption=sum(a['consumption_krw'].values())-sum(a['cbdc_use_krw'].values())
 checks=dict(raw_choice_execution_equal=parsed['action']==choice['data']['action']==a,stored_close_equal=store.get('state',k+'_close')['data']==close,consecutive=prev['month_completed']==m-1 and close['month_completed']==m,housing_components=a['consumption_krw']['housing']==rent['current_rent']+rent['other_housing'],consumption_total=c['consumption_total_krw']==sum(a['consumption_krw'].values()),rent_arrears=close['rent_arrears_krw']==prev['rent_arrears_krw']+c['rent_claimed_krw']-rent['current_rent']-rent['old_rent_arrears'],rent_fields=c['current_rent_paid_krw']==rent['current_rent'] and c['old_rent_arrears_paid_krw']==rent['old_rent_arrears'] and c['other_housing_paid_krw']==rent['other_housing'],rent_limits=rent['current_rent']<=c['rent_claimed_krw'] and rent['old_rent_arrears']<=prev['rent_arrears_krw'],opening_cash=op['cash_krw']==prev['cash_krw']+ob['income_krw']+ob['cash_transfer_krw']+ob['other_cashflow_krw']-c['payroll_withheld_krw'])
 expected=op['cash_krw']+a['sell_units']*ob['etf_price_krw']-c['sell_fee_krw']-a['deposit_delta_krw']-cash_consumption-sum(a['other_cash_spending_krw'].values())-a['buy_units']*ob['etf_price_krw']-c['buy_fee_krw']-c['insurance_cash_krw']-c['debt_cash_krw']-rent['old_rent_arrears']+c['dividend_cash_krw']
 checks['independent_cash_identity']=close['cash_krw']==expected
 checks['deposit_identity']=close['deposit_krw']==op['deposit_krw']+a['deposit_delta_krw']+c['deposit_interest_krw']
 checks['etf_units_identity']=close['etf_units']==op['etf_units']+a['buy_units']-a['sell_units']
 checks['obligation_arrears']=all(close['arrears_krw'][q]==prev['arrears_krw'][q]+pr['new_claims_krw'][q]-pr['payments_krw'][q] for q in ['pension','health','debt'])
 checks['cbdc_identity']=sum(z['amount_krw'] for z in close['cbdc_lots'])==sum(z['amount_krw'] for z in op['cbdc_lots'])-sum(a['cbdc_use_krw'].values())-sum(z['expired_krw'] for z in x['cbdc_expired'])
 req=store.get('request',response_id.split('/')[1]);truth,household=understanding_truth(req['data']['context'])
 facts=dict(facts_total=len(truth),facts_correct=sum(parsed['environment_understanding'].get(k)==v for k,v in truth.items()),household_matches=parsed['household_understanding']==household)
 return dict(checks=checks,technical_pass=all(checks.values()),understanding=facts,contract_understanding=assess(parsed['contract_understanding'],req['data']['context']),economic_diagnostic=arrears_diagnostic(op,ob,x))

def audit_store(store,horizon=24):
 # Legacy parser preserves attempts and explicit reasons; replace obsolete economic diagnosis.
 result=legacy_audit(store,horizon=horizon)
 for row in result['months']:
  if row['month']>horizon:continue
  check=month_checks(store,row['month'])
  if check:row.update(v22_checks=check,economic_diagnostic=check['economic_diagnostic'])
 result['months']=[r for r in result['months'] if r['month']<=horizon]
 result['executed_months']=[m for m in result['executed_months'] if m<=horizon]
 result['technical_pass']=len(result['executed_months'])==horizon and all(r.get('v22_checks',{}).get('technical_pass',False) for r in result['months'])
 return result
