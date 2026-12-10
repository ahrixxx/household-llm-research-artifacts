"""Approved monthly arrears-cost scenario. Pure shared accounting, not legal billing.
Integer cash KRW; fractions carried at 1/6000 KRW, never compounded.
"""
from copy import deepcopy
from .contracts import integer, exact
CHANNELS=('pension','health','debt','rent')
DEN=6000
POLICY=dict(version='late_costs_20261118_v1',insurance_first_month='0.02',insurance_subsequent_month='0.005',insurance_lifetime_cohort_cap='0.05',debt_additional_annual='0.03',rent_annual='0.05',compounding=False,timing='At next opening on previous closing principal; monthly 30-day insurance approximation and annual/12 debt/rent. Payment today reduces subsequent accrual, not current accrued fees.',rounding='Accumulate exact 1/6000 KRW units per cohort; assess floor of cumulative units; fractional remainder carried.',payment_order='Existing direct-principal allocation unchanged; then all assessed fees proportionally across channels, oldest first within channel; then remaining current rent and old rent principal before discretionary uses. This is a scenario convention, not legal payment appropriation.',no_forced_liquidation=False,forced_liquidation_scope="withdrawable_deposit_only",insurance_scope='Direct national pension and health/care only; no payroll or exempt amounts.',debt_scope='Extra surcharge proxy on unpaid scheduled payments, not actual contractual total default interest.',rent_scope='5 percent simple civil-rate proxy; no individually observed lease rate.',remaining_fees_block_new_purchases=True)
FIELDS={'id','channel','origin_month','original_principal_krw','remaining_principal_krw','accrued_units','paid_fee_krw'}

def principal_totals(lots):return {k:sum(x['remaining_principal_krw']for x in lots if x['channel']==k)for k in CHANNELS}
def fee_totals(lots):return {k:sum(x['accrued_units']//DEN-x['paid_fee_krw']for x in lots if x['channel']==k)for k in CHANNELS}

def validate_book(state):
 lots=state['arrears_cost_lots'];through=state['late_cost_accrued_through_month'];month=state['month_completed']
 integer(through)
 if through not in (month,month+1):raise ValueError('Wrong fee accrual month')
 if not isinstance(lots,list):raise ValueError('Invalid fee lots')
 ids=[]
 for x in lots:
  exact(x,FIELDS)
  if x['channel'] not in CHANNELS:raise ValueError('Unknown fee channel')
  for k in FIELDS-{'id','channel'}:integer(x[k])
  if not 1<=x['origin_month']<=month:raise ValueError('Invalid fee origin')
  if x['id']!=f"{x['channel']}_m{x['origin_month']:03}":raise ValueError('Invalid fee ID')
  if x['remaining_principal_krw']>x['original_principal_krw']:raise ValueError('Principal increased')
  if x['paid_fee_krw']>x['accrued_units']//DEN:raise ValueError('Fee overpayment')
  if x['channel'] in ('pension','health') and x['accrued_units']>x['original_principal_krw']*300:raise ValueError('Insurance cost exceeds lifetime cap')
  ids.append(x['id'])
 if len(ids)!=len(set(ids)):raise ValueError('Duplicate fee cohort')
 totals=principal_totals(lots)
 if totals!={**state['arrears_krw'],'rent':state['rent_arrears_krw']}:raise ValueError('Arrears principal/cohort mismatch; no implicit migration of unknown ages')

def accrue(state,month):
 validate_book(state)
 if state['month_completed']!=month-1 or state['late_cost_accrued_through_month']!=month-1:raise ValueError('Repeated or skipped fee accrual')
 s=deepcopy(state);before=fee_totals(s['arrears_cost_lots'])
 for x in s['arrears_cost_lots']:
  age=month-x['origin_month'];assert age>=1
  rate=(120 if age==1 else 30) if x['channel'] in ('pension','health') else (15 if x['channel']=='debt' else 25)
  x['accrued_units']+=x['remaining_principal_krw']*rate
  if x['channel'] in ('pension','health'):x['accrued_units']=min(x['accrued_units'],x['original_principal_krw']*300)
 s['late_cost_accrued_through_month']=month
 after=fee_totals(s['arrears_cost_lots']);validate_book(s)
 return s,{k:after[k]-before[k]for k in CHANNELS}

def proportional(amount,claims):
 integer(amount);total=sum(claims.values())
 if amount>total:raise ValueError('Allocation overpay')
 if not total:return {k:0 for k in CHANNELS}
 out={k:amount*claims[k]//total for k in CHANNELS}
 order=sorted(CHANNELS,key=lambda k:(-(amount*claims[k]%total),k))
 for k in order[:amount-sum(out.values())]:out[k]+=1
 return out

def close_book(opened,month,new_claims,principal_payments,fees_paid):
 """FIFO only within each channel; current rent payment separately preserved."""
 lots=deepcopy(opened['arrears_cost_lots'])
 for k in CHANNELS:
  remain=principal_payments[k]
  for x in sorted((x for x in lots if x['channel']==k),key=lambda x:x['origin_month']):
   paid=min(remain,x['remaining_principal_krw']);x['remaining_principal_krw']-=paid;remain-=paid
  if remain>new_claims[k]:raise ValueError('Principal payment exceeds claim')
  unpaid=new_claims[k]-remain
  if unpaid:lots.append(dict(id=f'{k}_m{month:03}',channel=k,origin_month=month,original_principal_krw=unpaid,remaining_principal_krw=unpaid,accrued_units=0,paid_fee_krw=0))
  remain=fees_paid[k]
  for x in sorted((x for x in lots if x['channel']==k),key=lambda x:x['origin_month']):
   paid=min(remain,x['accrued_units']//DEN-x['paid_fee_krw']);x['paid_fee_krw']+=paid;remain-=paid
  if remain:raise ValueError('Fee payment exceeds due')
 return lots
