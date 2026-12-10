"""Final accounting integration. Explicit schedules; no live provider or inferred benefits."""
from pathlib import Path
import json
from decimal import Decimal,ROUND_HALF_UP
from .ledger import ReferenceLedger,LedgerRules,validate_state
from .contracts import ITEMS,integer
from .store import clone,digest
from .late_costs import POLICY, accrue, fee_totals
from phase2_final_insurance_adapter_20261111 import INCOME_BASIS
from phase2_pilot.settlement import interest,PilotSettlement

def rounded(x):return int(Decimal(x).quantize(Decimal(1),rounding=ROUND_HALF_UP))

class Environment(ReferenceLedger):
 def __init__(self,household,market,condition,ui_schedule,payment_schedule,expiry_months,priority_caps,insurance):
  if household['blockers']:raise ValueError('Unresolved household inputs')
  if household['income']['income_basis']!=INCOME_BASIS:raise ValueError('Unreconciled income basis')
  self.h=clone(household);self.market=clone(market)
  PilotSettlement(self.market) # Existing market date/ID checks, without changing pilot.
  self.ui=list(ui_schedule);self.pay=list(payment_schedule);self.expiry=list(expiry_months)
  self.months=len(self.ui);self.caps=list(priority_caps)
  if not (self.months==len(self.pay)==len(self.expiry)==len(self.caps)==len(self.market['monthly'])):raise ValueError('All explicit schedules must cover the same horizon')
  if self.months!=24:raise ValueError('Main environment requires explicit 24-month inputs')
  for cap in self.caps:integer(cap)
  for month in range(1,25):insurance.get(household['record_id'],month,condition)
  for m,(ui,pay,expiry) in enumerate(zip(self.ui,self.pay,self.expiry),1):
   integer(ui);integer(pay)
   if condition=='B' and pay:raise ValueError('B must have no UBI')
   if condition in ['B','C','D0'] and expiry is not None:raise ValueError('No expiry in B/C/D0')
   if condition=='D1' and pay:integer(expiry,m)
  policy=json.loads(Path(__file__).with_name('payment_policy.json').read_text())
  eligible=tuple(x for x in ITEMS if x not in policy['cbdc_prohibited_consumption_items'])
  self.policy=policy
  rules=LedgerRules(eligible,0,0,'none','integer','inflows_sell_transfer_spend_buy_expire','earliest_expiry_first','end_of_expiry_month','integer_krw')
  super().__init__(rules,household['record_id'],condition,household['debt_monthly_krw'],insurance,debt_schedule=insurance.debt_schedule(household['record_id']))
 def contract(self):
  c=super().contract()
  # Private future market realization never appears in the model context.
  c.update(version='integrated_mandatory_payment_v24',household_input_sha256=digest(self.h),market_sha256=digest(self.market),ui_schedule=self.ui,payment_schedule=self.pay,expiry_months=self.expiry,payment_policy=self.policy,priority_cap_schedule_krw=self.caps,priority_rule='Cap is not forced consumption; eligible CBDC offsets protected bundle first; direct claims plus arrears paid proportionally before discretionary cash spending/new saving/investment; within each claim old arrears first. Cash and withdrawable deposits fund mandatory payments after protected living consumption; ETF is not automatically sold. Monetary late costs under late_cost_policy, no seizure.',deposit_annual_rate='0.02',month_end_returns_available='next_month',allowance='Chosen actual spending not duplicated in 14 items; not forced to historical level',ui_eligibility='Supplied explicitly by caller; not inferred here')
  c['post_observation_policy_expectation'] = dict(ubi_continues=self.condition in ['C','D0','D1'], observation_end_is_policy_end=False, individual_D1_expiry_unchanged=True, post24_employment_and_market='unspecified; do not infer reemployment or future returns')
  c['announced_annual_inflation'] = dict(
   information_assumption='Realized annual-average CPI preannounced at scenario start for 2023 and 2024; not a real-time household forecast or monthly price path',
   annual_cpi={'2022':'107.72','2023':'111.59','2024':'114.18'},
   annual_increase_percent={y:str((Decimal(cur)/Decimal(prev)-1)*100) for y,cur,prev in [('2023','111.59','107.72'),('2024','114.18','111.59')]},
   simulation_year_by_month=[2023]*12+[2024]*12,
   historical_spending_price_year=2022, real_reporting_price_year=2023,
   nominal_policy_payments_unchanged=True, automatic_consumption_indexation=False,
   interpretation='General CPI proxy, not category-specific prices. Same nominal spending buys less as CPI rises. Compare nominal budgets and purchasing power without compulsory increases; policy income, balances, protection caps already supplied must not be inflated again. No post-2024 inflation specified.')
  c['debt_input_contract']=dict(payload_sha256=self.insurance.debt_contract['payload_sha256'], exception=self.insurance.debt_rows[self.h['record_id']]['exception'], interpretation='Three approved exceptions only; survey-time monthly payment fixed within 2023/2024; exogenous announced scenario schedule, not actual monthly history or endogenous debt response. Historical profile debt remains 2022 reference only. New current claims do not replace carried arrears; no principal balance amortization or additional inflation adjustment.')
  c['rent_contract']=dict(monthly_claim_krw=self.insurance.rent_claim(self.h['record_id'],1),input_sha256=self.insurance.rent_contract['payload_sha256'],uncertainty=self.insurance.rent_rows[self.h['record_id']]['status'],assumption='2022 interview monthly rent nominally fixed for 24 months; no renewal/relocation or administrative contract verification',accounting='Housing consumption=current rent paid+other housing; old rent arrears payment separate cash outflow, never counted again as current consumption; unpaid service/accrual consumption not estimated',priority='Current rent is settled by the mandatory-payment adapter under the existing protection cap; old rent follows principal/fees; automatic deposit withdrawal is separately identified')
  c['late_cost_policy']=clone(POLICY)
  from .mandatory_payment import CONTRACT
  c['mandatory_payment_policy']=clone(CONTRACT)
  c['mandatory_payment_implementation_sha256']=__import__('hashlib').sha256(Path(__file__).with_name('mandatory_payment.py').read_bytes()).hexdigest()
  c['financial_comprehension_terms']=dict(cash_annual_rate='0',future_grants_spendable_now=False,expiry_order_is_monthly_spending_cap=False,deposit_withdrawable_without_lock=True,deposit_transfer_fee_exists=False,etf_loss_possible=True,etf_return_guaranteed=False,qualification='Withdrawal subject to balances and existing payment/arrears rules; no new contract or return forecast. Out-of-horizon amount null is not policy termination.')
  c['etf_product']=json.loads(Path(__file__).with_name('etf_product.json').read_text())
  if str(self.market['ticker'])!=c['etf_product']['ticker']:raise ValueError('ETF description/ticker mismatch')
  return c
 def initial_state(self):
  price=self.market['monthly'][0]['trade_price_krw'];units,cash=divmod(self.h['assets']['investment_krw'],price)
  state=dict(cash_krw=cash,deposit_krw=self.h['assets']['deposit_krw'],etf_units=units,cbdc_lots=[],month_completed=0,dividend_rights={},paid_dividend_ids=[],arrears_krw=dict(pension=0,health=0,debt=0),rent_arrears_krw=0,arrears_cost_lots=[],late_cost_accrued_through_month=0)
  validate_state(state);return state
 def observe(self,state,month):
  validate_state(state)
  if state['month_completed']!=month-1:raise ValueError('Not next month')
  integer(month,1)
  if month>self.months:raise ValueError('Outside horizon')
  mk=self.market['monthly'][month-1];annual=self.h['income']['after_loss_annual_krw']
  income=rounded(Decimal(annual)*month/12)-rounded(Decimal(annual)*(month-1)/12)
  ui=self.ui[month-1];pay=self.pay[month-1];expiry=self.expiry[month-1]
  cutoff=mk['trade_price_date']
  last=max((i for i,x in enumerate(self.ui,1) if x),default=None)
  obs=dict(month=month,income_krw=income+ui,cash_transfer_krw=pay if self.condition=='C' else 0,deposit_interest_krw=0,other_cashflow_krw=0,etf_price_krw=mk['trade_price_krw'],cbdc_grants=[dict(id=f'policy_m{month:03}',amount_krw=pay,expiry_month=expiry)] if self.condition in ['D0','D1'] and pay else [],events=[dict(id='current_environment',announced_month=month,text='당월 소득·기지급 일정 및 월초 시점까지 관측된 시장정보. 보험과 부채는 별도 현금차감. 미래 시장수익은 미공개.',tags=['income','ui_paid' if ui else 'ui_unpaid','market'],facts=dict(current_ui_krw=ui,last_paid_month=last,first_unpaid_month=last+1 if last is not None else 1,remaining_income_krw=income,information_cutoff=cutoff,past_monthly_closes=[x for x in self.market['history_monthly_closes'] if x['date']<=cutoff][-6:],past_dividends=[dict(payment_date=d['payment_date'],per_unit_krw=d['per_unit_krw']) for d in self.market['dividends'] if d['payment_date']<=cutoff][-6:]))])
  obs['events'].append(dict(id='priority_budget',announced_month=month,text='5항목 보호 한도는 소비강제/전체소비상한이 아니다. 실제 선택한 보호소비 현금분 뒤 직접납부 보험·부채·기존미납을 비례납부한다. 원천공제분은 이미 월초차감. 미납은 생존실패가 아니며 이월된다.',tags=['priority','arrears'],facts=dict(priority_cap_krw=self.caps[month-1],arrears_open_krw=clone(state['arrears_krw']))))
  obs['events'].append(dict(id='rent_obligation',announced_month=month,text='당월 월세 청구·기존 월세 미납. 과거 주거비에 월세가 포함되므로 중복합산 금지. 당월납부/기타주거비/과거미납상환을 분리한다.',tags=['rent','arrears'],facts=dict(rent_claim_krw=self.insurance.rent_claim(self.h['record_id'],month),rent_arrears_open_krw=state['rent_arrears_krw'])))
  accrued,added=accrue(state,month)
  # No private future market path; next fee projection assumes no principal payments.
  next_state=clone(accrued);next_state['month_completed']=month
  next_projection,next_added=accrue(next_state,month+1)
  obs['events'].append(dict(id='late_costs',announced_month=month,text='연체비용은 미납 원액과 별도다. 월초에 전월 말 미납액 기준으로 발생하며 오늘 납부하면 이후 비용이 줄어든다. 보험 건별 상한은 납부한 연체금도 포함한다. 비용에 복리 없음. 기존 직접원액 납부 뒤 비용 납부; 예금 자동인출로 납부 가능액을 납부한다. ETF 자동매도 없음.',tags=['arrears','late_costs'],facts=dict(principal_arrears_krw={**state['arrears_krw'],'rent':state['rent_arrears_krw']},new_cost_krw=added,total_cost_due_krw=fee_totals(accrued['arrears_cost_lots']),next_opening_additional_if_existing_principal_unpaid_krw=next_added,projection_excludes_new_current_month_arrears=True,policy=clone(POLICY))))
  return self.bind_observation(obs,income_basis=INCOME_BASIS)
 def open_month(self,previous,month,observed):
  if observed!=self.observe(previous,month):raise ValueError('Observation differs from frozen income/payment/market input')
  return super().open_month(previous,month,observed)
 def structural_status(self,opened,observed):
  row=self.insurance_row(observed)
  required=row['pension_direct_krw']+row['health_direct_krw']+self.debt_for_month(observed['month'])+sum(opened['arrears_krw'].values())+opened['rent_arrears_krw']+self.insurance.rent_claim(self.h['record_id'],observed['month'])
  required+=sum(fee_totals(opened['arrears_cost_lots']).values())
  maximum=opened['cash_krw']+opened['deposit_krw']+opened['etf_units']*observed['etf_price_krw']
  return dict(impossible=False,unfunded_obligations_if_all_assets_liquidated_krw=max(0,required-maximum),economic_shortfall_stops_path=False,cbdc_excluded=True)
 def preview(self,opened,observed,choice):
  fee_events=[e['facts'] for e in observed['events'] if e['id']=='late_costs']
  if len(fee_events)!=1 or fee_events[0]['total_cost_due_krw']!=fee_totals(opened['arrears_cost_lots']):raise ValueError('Fee observation changed')
  rent_events=[e['facts'] for e in observed['events'] if e['id']=='rent_obligation']
  if rent_events!=[dict(rent_claim_krw=self.insurance.rent_claim(self.h['record_id'],observed['month']),rent_arrears_open_krw=opened['rent_arrears_krw'])]:raise ValueError('Rent observation changed')
  caps=[e['facts']['priority_cap_krw'] for e in observed['events'] if e['id']=='priority_budget']
  if caps!=[self.caps[observed['month']-1]]:raise ValueError('Priority cap changed')
  result=super().preview(opened,observed,choice)
  if not result['valid']:return result
  closing=result['closing_state'];m=self.market['monthly'][observed['month']-1];cal=m['calendar_month']
  for d in self.market['dividends']:
   if d['last_cum_date_derived'][:7]==cal:
    if d['last_cum_date_derived']<=cal+'-01':raise ValueError('Ambiguous entitlement date')
    if d['id'] in closing['dividend_rights'] or d['id'] in closing['paid_dividend_ids']:raise ValueError('Duplicate entitlement')
    closing['dividend_rights'][d['id']]=closing['etf_units']
  dividend=0
  for d in self.market['dividends']:
   if d['payment_date'][:7]==cal:
    if d['id'] in closing['paid_dividend_ids'] or d['id'] not in closing['dividend_rights']:raise ValueError('Missing/replayed entitlement')
    dividend+=closing['dividend_rights'].pop(d['id'])*d['per_unit_krw'];closing['paid_dividend_ids'].append(d['id'])
  earned=interest(closing['deposit_krw']);closing['deposit_krw']+=earned;closing['cash_krw']+=dividend
  price=observed['etf_price_krw'];calc=result['calculation']
  before=opened['cash_krw']+opened['deposit_krw']+opened['etf_units']*price+sum(x['amount_krw'] for x in opened['cbdc_lots'])
  after=closing['cash_krw']+closing['deposit_krw']+closing['etf_units']*m['close_price_krw']+sum(x['amount_krw'] for x in closing['cbdc_lots'])
  spent=calc['consumption_total_krw']+calc['other_cash_spending_total_krw']+calc['insurance_cash_krw']+calc['debt_cash_krw']+calc['old_rent_arrears_paid_krw']+calc['late_cost_cash_krw']
  expired=sum(x['expired_krw'] for x in result['cbdc_expired']);gain=closing['etf_units']*(m['close_price_krw']-price)
  assert after==before-spent-expired+dividend+earned+gain
  calc.update(dividend_cash_krw=dividend,deposit_interest_krw=earned,etf_price_gain_krw=gain,liquid_asset_identity_residual_krw=0,other_cash_spending_breakdown_krw=clone(choice['other_cash_spending_krw']))
  result['etf_value_krw']=closing['etf_units']*m['close_price_krw'];validate_state(closing)
  return result
