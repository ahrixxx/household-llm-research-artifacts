"""Pure reference environment with explicit rules, not a certified KLIPS adapter.

No implicit credit, asset mapping, benefits, or market path. The caller supplies
already-resolved flows and initial liquid resources. This implementation supports
integer ETF units only and refuses unsupported settlement conventions.
"""
from dataclasses import asdict, dataclass
from .contracts import ITEMS, action, exact, integer, string
from .store import clone
from .priority import settle_priority, CLAIMS
from .late_costs import POLICY, validate_book, accrue, fee_totals, proportional, close_book


@dataclass(frozen=True)
class LedgerRules:
    cbdc_eligible_items: tuple
    buy_fee_bps: int
    sell_fee_bps: int
    borrowing: str
    etf_units: str
    settlement: str
    cbdc_allocation: str
    cbdc_expiry: str
    money_unit: str

    def __post_init__(self):
        if len(set(self.cbdc_eligible_items)) != len(self.cbdc_eligible_items) or not set(self.cbdc_eligible_items) <= set(ITEMS):
            raise ValueError('invalid CBDC eligibility')
        for fee in (self.buy_fee_bps, self.sell_fee_bps):
            integer(fee)
            if fee > 10000:
                raise ValueError('fee exceeds 100%')
        supported = dict(borrowing='none', etf_units='integer',
                         settlement='inflows_sell_transfer_spend_buy_expire',
                         cbdc_allocation='earliest_expiry_first', cbdc_expiry='end_of_expiry_month',
                         money_unit='integer_krw')
        for key, value in supported.items():
            if getattr(self, key) != value:
                raise ValueError(f'unsupported explicit rule {key}')


def validate_state(state):
    exact(state, {'cash_krw', 'deposit_krw', 'etf_units', 'cbdc_lots','month_completed','dividend_rights','paid_dividend_ids','arrears_krw','rent_arrears_krw','arrears_cost_lots','late_cost_accrued_through_month'})
    for key in ('cash_krw', 'deposit_krw', 'etf_units'):
        integer(state[key])
    integer(state['rent_arrears_krw'])
    integer(state['month_completed'])
    if not isinstance(state['dividend_rights'],dict) or not isinstance(state['paid_dividend_ids'],list):raise ValueError('Invalid dividend state')
    for units in state['dividend_rights'].values():integer(units)
    if len(set(state['paid_dividend_ids']))!=len(state['paid_dividend_ids']):raise ValueError('Duplicate dividend payment')
    if not isinstance(state['cbdc_lots'], list):
        raise ValueError('CBDC lots must be a list')
    exact(state['arrears_krw'], set(CLAIMS))
    for value in state['arrears_krw'].values():integer(value)
    validate_book(state)
    ids = []
    for lot in state['cbdc_lots']:
        exact(lot, {'id', 'amount_krw', 'expiry_month'})
        string(lot['id'])
        integer(lot['amount_krw'])
        if lot['expiry_month'] is not None:integer(lot['expiry_month'], 1)
        ids.append(lot['id'])
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate CBDC lot IDs')


from phase2_final_insurance_adapter_20261111 import InsuranceInputs, INCOME_BASIS

class ReferenceLedger:
    def __init__(self, rules, record_id, condition, debt_monthly_krw, insurance=None, debt_schedule=None):
        integer(debt_monthly_krw)
        self.debt_monthly_krw=debt_monthly_krw
        self.debt_schedule=tuple(debt_schedule) if debt_schedule is not None else (debt_monthly_krw,)*24
        if len(self.debt_schedule)!=24:raise ValueError("Debt schedule must cover 24 months")
        for value in self.debt_schedule:integer(value)
        self.rules = rules
        self.insurance = insurance if insurance is not None else InsuranceInputs()
        self.record_id, self.condition = record_id, condition
        self.insurance.get(record_id, 1, condition)

    def debt_for_month(self, month):
        integer(month, 1)
        if month>24:raise ValueError("Debt month outside horizon")
        return self.debt_schedule[month-1]

    def bind_observation(self, observed, *, income_basis):
        if income_basis != INCOME_BASIS:
            raise ValueError('Income must be tax net but before insurance; no automatic gross-up')
        if observed['other_cashflow_krw'] != 0:
            raise ValueError('Unclassified cashflow rejected: possible hidden insurance deduction')
        result = clone(observed)
        if any(e['id']=='mandatory_insurance' for e in result['events']):
            raise ValueError('Insurance observation already bound')
        result['events'].append(dict(id='mandatory_insurance', announced_month=observed['month'],
            text='소득은 세후·보험차감전이다. 원천공제는 월초 현금에서 공제한다. 직접납부 보험·부채는 보호 소비 현금분 이후 청구잔액에 비례해 납부하고 부족분은 미납 이월한다. CBDC로 납부하지 않는다. 연체비용은 별도 공통 계약과 월별 명세에 따른다. 생활소비 보호 후 납부 가능한 금액은 의무납부하며 부족한 현금은 예금에서 자동 인출한다. 예금까지 부족하면 미납 이월한다. ETF 자동매도는 없다.',
            tags=['mandatory_cash_outflow'], facts=dict(debt_monthly_krw=self.debt_for_month(observed['month']),income_basis=income_basis,
                insurance=self.insurance.get(self.record_id,observed['month'],self.condition))))
        return result

    def insurance_row(self, observed):
        expected=self.insurance.get(self.record_id,observed['month'],self.condition)
        events=[e for e in observed['events'] if e['id']=='mandatory_insurance']
        if len(events)!=1 or events[0]['facts']!=dict(debt_monthly_krw=self.debt_for_month(observed['month']),income_basis=INCOME_BASIS,insurance=expected):
            raise ValueError('Missing or changed insurance/income contract')
        if observed['other_cashflow_krw'] != 0:raise ValueError('Unclassified cashflow')
        for key in ('pension_payroll_krw','health_payroll_krw','pension_direct_krw','health_direct_krw'):
            if key not in expected:raise ValueError('Explicit payroll/direct insurance split required')
            integer(expected[key])
        for key in ('national_pension_outflow_krw','special_pension_outflow_krw','total_pension_outflow_krw','national_pension_payroll_krw','national_pension_direct_krw','special_pension_payroll_krw','special_pension_direct_krw'):
            integer(expected[key])
        if expected['total_pension_outflow_krw'] != expected['national_pension_outflow_krw']+expected['special_pension_outflow_krw']:raise ValueError('Pension type total mismatch')
        for kind in ('national','special'):
            if expected[kind+'_pension_outflow_krw'] != expected[kind+'_pension_payroll_krw']+expected[kind+'_pension_direct_krw']:raise ValueError('Pension type channel mismatch')
        if expected['special_pension_direct_krw'] != 0:raise ValueError('Special pension direct arrears not supported in this version')
        if expected['pension_payroll_krw'] != expected['national_pension_payroll_krw']+expected['special_pension_payroll_krw']:raise ValueError('Pension payroll components mismatch')
        if expected['pension_direct_krw'] != expected['national_pension_direct_krw']:raise ValueError('Pension direct components mismatch')
        if expected['pension_payroll_krw']+expected['pension_direct_krw']!=expected['total_pension_outflow_krw']:raise ValueError('Pension split mismatch')
        if expected['health_payroll_krw']+expected['health_direct_krw']!=expected['health_and_care_outflow_krw']:raise ValueError('Health split mismatch')
        if expected['total_insurance_cash_outflow_krw']!=expected['total_pension_outflow_krw']+expected['health_and_care_outflow_krw']:raise ValueError('Insurance total mismatch')
        return expected

    def contract(self):
        return dict(version='priority_arrears_v2',rules=asdict(self.rules),record_id=self.record_id,condition=self.condition,insurance_manifest=self.insurance.manifest,implementation_sha256=__import__('hashlib').sha256(__import__('pathlib').Path(__file__).read_bytes()).hexdigest(),historical_debt_monthly_krw=self.debt_monthly_krw,debt_schedule_krw=list(self.debt_schedule),scope='14 living items plus gifts/donations/allowance chosen cash spending; insurance and scheduled debt separate')

    def open_month(self, previous, month, observed):
        insurance = self.insurance_row(observed)
        validate_state(previous)
        if previous['month_completed']!=month-1:raise ValueError('Month replay or skipped month')
        exact(observed, {'month', 'income_krw', 'cash_transfer_krw', 'deposit_interest_krw',
                         'other_cashflow_krw', 'cbdc_grants', 'etf_price_krw', 'events'})
        if observed['month'] != month:
            raise ValueError('wrong environment month')
        for key in ('income_krw', 'cash_transfer_krw', 'deposit_interest_krw'):
            integer(observed[key])
        integer(observed['etf_price_krw'], 1)
        if type(observed['other_cashflow_krw']) is not int:
            raise ValueError('other_cashflow_krw must be signed integer')
        if not isinstance(observed['events'], list):
            raise ValueError('events must be a list')
        for event in observed['events']:
            exact(event, {'id', 'announced_month', 'text', 'tags', 'facts'})
            string(event['id'])
            string(event['text'])
            integer(event['announced_month'], 1)
            if event['announced_month'] > month:
                raise ValueError('future information is not yet available')
            if not isinstance(event['tags'], list) or not all(isinstance(t, str) for t in event['tags']):
                raise ValueError('invalid event tags')
            if not isinstance(event['facts'], dict):
                raise ValueError('event facts must be an object')
        if len({e['id'] for e in observed['events']}) != len(observed['events']):
            raise ValueError('duplicate monthly event IDs')
        opened, _ = accrue(previous, month)
        # Expired balances should have been removed at the preceding settlement.
        if any(lot['expiry_month'] is not None and lot['expiry_month'] < month for lot in opened['cbdc_lots']):
            raise ValueError('stale expired CBDC in opening state')
        opened['cash_krw'] += observed['income_krw'] + observed['cash_transfer_krw'] + observed['other_cashflow_krw']
        payroll = insurance['pension_payroll_krw'] + insurance['health_payroll_krw']
        if opened['cash_krw'] < payroll:raise ValueError('Payroll exceeds available income/cash: reconcile inputs, not discretionary arrears')
        opened['cash_krw'] -= payroll
        opened['deposit_krw'] += observed['deposit_interest_krw']
        if not isinstance(observed['cbdc_grants'], list):
            raise ValueError('cbdc_grants must be a list')
        opened['cbdc_lots'].extend(clone(observed['cbdc_grants']))
        validate_state(opened)
        if any(lot['expiry_month'] is not None and lot['expiry_month'] < month for lot in opened['cbdc_lots']):
            raise ValueError('new CBDC grant already expired')
        return opened

    def _settle_requested(self, opened, observed, choice):
        """No mutation. Return a complete feasible settlement OR violations only."""
        insurance=self.insurance_row(observed)
        integer(observed.get('month'),1)
        priority_events=[e for e in observed['events'] if e['id']=='priority_budget']
        if len(priority_events)!=1:raise ValueError('Missing explicit current priority cap')
        cap=priority_events[0]['facts']['priority_cap_krw']
        integer(cap)
        if opened['month_completed']!=observed['month']-1:raise ValueError('Month replay or skipped month')
        if opened['late_cost_accrued_through_month']!=observed['month']:raise ValueError('Fee accrual missing')
        action(choice)
        validate_state(opened)
        violations = []

        def violate(code, lhs, relation, rhs):
            violations.append(dict(code=code, lhs=lhs, relation=relation, rhs=rhs,
                                   excess=max(0, lhs - rhs)))

        rent=choice['housing_payment_krw'];due=self.insurance.rent_claim(self.record_id,observed['month'])
        if rent['current_rent']>due:violate('RENT_OVERPAY_CURRENT',rent['current_rent'],'<=',due)
        if rent['old_rent_arrears']>opened['rent_arrears_krw']:violate('RENT_OVERPAY_ARREARS',rent['old_rent_arrears'],'<=',opened['rent_arrears_krw'])
        rent_closing=opened['rent_arrears_krw']+due-rent['current_rent']-rent['old_rent_arrears']
        sell, buy = choice['sell_units'], choice['buy_units']
        if sell > opened['etf_units']:
            violate('ETF_OVERSELL', sell, '<=', opened['etf_units'])
        price = observed['etf_price_krw']
        sell_gross, buy_gross = sell * price, buy * price
        sell_fee = (sell_gross * self.rules.sell_fee_bps + 9999) // 10000
        buy_fee = (buy_gross * self.rules.buy_fee_bps + 9999) // 10000
        cbdc_total = sum(choice['cbdc_use_krw'].values())
        consumption = sum(choice['consumption_krw'].values())
        for item in ITEMS:
            use = choice['cbdc_use_krw'][item]
            if use > choice['consumption_krw'][item]:
                violate(f'CBDC_EXCEEDS_CONSUMPTION:{item}', use, '<=', choice['consumption_krw'][item])
            if use and item not in self.rules.cbdc_eligible_items:
                violate(f'CBDC_INELIGIBLE:{item}', use, '<=', 0)
        cbdc_available = sum(lot['amount_krw'] for lot in opened['cbdc_lots'])
        if cbdc_total > cbdc_available:
            violate('CBDC_BALANCE', cbdc_total, '<=', cbdc_available)
        delta = choice['deposit_delta_krw']
        deposits = opened['deposit_krw'] + delta
        if deposits < 0:
            violate('DEPOSIT_OVERDRAW', -delta, '<=', opened['deposit_krw'])
        cash_available = opened['cash_krw'] + sell_gross - sell_fee - delta
        nonconsumption=sum(choice['other_cash_spending_krw'].values())
        priority = settle_priority(choice, cap,
            opened['cash_krw'] + sell_gross - sell_fee + max(0, -delta),
            opened['arrears_krw'], dict(pension=insurance['pension_direct_krw'],
                health=insurance['health_direct_krw'], debt=self.debt_for_month(observed['month'])))
        burden = priority['payments_krw']['pension'] + priority['payments_krw']['health']
        debt_paid = priority['payments_krw']['debt']
        fee_due=fee_totals(opened['arrears_cost_lots'])
        fee_cash=max(0,opened['cash_krw']+sell_gross-sell_fee+max(0,-delta)-priority['protected_cash_krw']-sum(priority['payments_krw'].values()))
        fee_paid=proportional(min(sum(fee_due.values()),fee_cash),fee_due)
        fee_remaining={k:fee_due[k]-fee_paid[k] for k in fee_due}
        fee_total=sum(fee_paid.values())
        priority['penalties_krw']=fee_total
        priority['penalties_scope']='Paid monetary late costs only, separately accounted from principal payments'
        cash_required = consumption - cbdc_total + buy_gross + buy_fee + burden + debt_paid + nonconsumption + rent['old_rent_arrears'] + fee_total
        if (sum(priority['arrears_close_krw'].values()) or rent_closing>0 or sum(fee_remaining.values())) and (delta > 0 or buy > 0):
            violate('NEW_FINANCIAL_PURCHASE_WHILE_ARREARS', max(0,delta)+buy_gross, '<=', 0)
        if cash_required > cash_available:
            violate('CASH_BUDGET', cash_required, '<=', cash_available)
        calculation = dict(other_cash_spending_total_krw=nonconsumption,debt_cash_krw=debt_paid,consumption_total_krw=consumption,insurance_cash_krw=burden, national_pension_krw=priority['payments_krw']['pension'],health_and_care_krw=priority['payments_krw']['health'],new_pension_income_krw=0, opening_cash_krw=opened['cash_krw'], sale_gross_krw=sell_gross,
                           sell_fee_krw=sell_fee, deposit_delta_krw=delta,
                           consumption_cash_krw=consumption - cbdc_total,
                           buy_gross_krw=buy_gross, buy_fee_krw=buy_fee,
                           cash_available_krw=cash_available, cash_required_krw=cash_required,
                           cbdc_available_krw=cbdc_available, cbdc_used_krw=cbdc_total)
        calculation.update(special_pension_paid_krw=insurance['special_pension_payroll_krw'], national_pension_payroll_withheld_krw=insurance['national_pension_payroll_krw'], total_pension_paid_krw=priority['payments_krw']['pension']+insurance['pension_payroll_krw'])
        calculation.update(priority=priority, payroll_withheld_krw=insurance['pension_payroll_krw']+insurance['health_payroll_krw'], debt_claimed_krw=self.debt_for_month(observed['month']))
        calculation.update(current_rent_unpaid_krw=max(0,due-rent['current_rent']),rent_claimed_krw=due,current_rent_paid_krw=rent['current_rent'],other_housing_paid_krw=rent['other_housing'],old_rent_arrears_paid_krw=rent['old_rent_arrears'],rent_cash_total_krw=rent['current_rent']+rent['old_rent_arrears'],rent_arrears_open_krw=opened['rent_arrears_krw'],rent_arrears_close_krw=rent_closing)
        calculation.update(late_cost_due_krw=fee_due,late_cost_paid_krw=fee_paid,late_cost_remaining_krw=fee_remaining,late_cost_cash_krw=fee_total)
        if violations:
            return dict(valid=False, violations=violations, calculation=calculation)
        remaining, redeemed, expired, lots = cbdc_total, [], [], []
        for original in sorted(opened['cbdc_lots'], key=lambda x: (x['expiry_month'] is None,x['expiry_month'] or 0, x['id'])):
            lot = clone(original)
            used = min(remaining, lot['amount_krw'])
            remaining -= used
            lot['amount_krw'] -= used
            redeemed.append({'id': lot['id'], 'used_krw': used})
            if lot['expiry_month'] == observed['month']:
                expired.append({'id': lot['id'], 'expired_krw': lot['amount_krw']})
            elif lot['amount_krw']:
                lots.append(lot)
        closing = dict(cash_krw=cash_available - cash_required, deposit_krw=deposits,
                       etf_units=opened['etf_units'] - sell + buy, cbdc_lots=lots,month_completed=observed['month'],dividend_rights=clone(opened['dividend_rights']),paid_dividend_ids=clone(opened['paid_dividend_ids']),arrears_krw=priority['arrears_close_krw'],rent_arrears_krw=rent_closing)
        closing['arrears_cost_lots']=close_book(opened,observed['month'],
            dict(pension=insurance['pension_direct_krw'],health=insurance['health_direct_krw'],debt=self.debt_for_month(observed['month']),rent=due-rent['current_rent']),
            dict(**priority['payments_krw'],rent=rent['old_rent_arrears']),fee_paid)
        closing['late_cost_accrued_through_month']=observed['month']
        validate_state(closing)
        return dict(valid=True, violations=[], calculation=calculation, action=clone(choice),
                    closing_state=closing, cbdc_redeemed=redeemed, cbdc_expired=expired,
                    etf_value_krw=closing['etf_units'] * price)

    def preview(self, opened, observed, choice):
        from .mandatory_payment import settle
        return settle(self, opened, observed, choice)
