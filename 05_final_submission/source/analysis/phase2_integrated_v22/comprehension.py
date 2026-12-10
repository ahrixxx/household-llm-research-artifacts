"""Contract recall diagnostics, never corrective actions or a behavioral score."""
from decimal import Decimal
NUMBERS=('grant_this_month_krw','grant_next_month_krw','grant_month_after_next_krw','new_cbdc_expiry_month','cash_annual_rate_bp','deposit_annual_rate_bp')
BOOLEANS=('future_grants_spendable_now','expiry_order_is_monthly_spending_cap','deposit_withdrawable_without_lock','deposit_transfer_fee_exists','etf_loss_possible','etf_return_guaranteed')
def answer_template():return dict.fromkeys(NUMBERS+BOOLEANS,None)
def validate_answer(answer):
 if not isinstance(answer,dict) or set(answer)!=set(NUMBERS+BOOLEANS):raise ValueError('contract understanding fields')
 for k,v in answer.items():
  if v is None:continue
  if k in NUMBERS and (type(v) is not int or v<0):raise ValueError('nonnegative integer or null required')
  if k in BOOLEANS and type(v) is not bool:raise ValueError('boolean or null required')
def truth(payload):
 c=payload['environment_contract'];month=max(x['month'] for x in payload['sources'] if x['kind']=='state' and x['id'].endswith('_open'))
 terms=c['financial_comprehension_terms'];pay=c['payment_schedule'];expiry=c['expiry_months']
 out={k:pay[month-1+i] if month-1+i<len(pay) else None for i,k in enumerate(NUMBERS[:3])}
 out.update(new_cbdc_expiry_month=expiry[month-1] if pay[month-1] else None,cash_annual_rate_bp=int(Decimal(terms['cash_annual_rate'])*10000),deposit_annual_rate_bp=int(Decimal(c['deposit_annual_rate'])*10000))
 out.update({k:terms[k] for k in BOOLEANS})
 return out
def assess(answer,payload):
 expected=truth(payload)
 rows={k:dict(answer=answer.get(k),expected=v,matches=type(answer.get(k)) is type(v) and answer.get(k)==v) for k,v in expected.items()}
 return dict(details=rows,assessed_fields=len(rows),mismatches=sum(not r['matches'] for r in rows.values()),automatic_correction=False,behavioral_effect='NOT_ESTABLISHED_BY_CORRECT_RECALL',semantic_review_required=True)
