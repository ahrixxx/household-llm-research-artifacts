"""Pure cash-pilot accounting, isolated from frozen reference engine.

Market data stay private; only view() is allowed in decision prompts. Settlement
is called after an action, and rejected actions return no closing-market facts.
Prices here use the explicitly selected replay unit; no hidden CPI conversion.
"""
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
from phase2_monthly.contracts import action, integer


def interest(balance):
    integer(balance)
    with localcontext() as ctx:
        ctx.prec = 40
        rate = Decimal('1.02') ** (Decimal(1) / 12) - 1
        return int((balance * rate).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def initialize(deposit, investment, price):
    for value in (deposit, investment):
        integer(value)
    integer(price, 1)
    units, cash = divmod(investment, price)
    return {'cash_krw': cash, 'deposit_krw': deposit, 'etf_units': units,
            'month_completed': 0, 'dividend_rights': {}, 'paid_dividend_ids': []}


class PilotSettlement:
    def __init__(self, market):
        self._market = deepcopy(market)
        months = self._market['monthly']
        if [m['month'] for m in months] != list(range(1, len(months) + 1)):
            raise ValueError('nonconsecutive market months')
        for m in months:
            integer(m['trade_price_krw'], 1)
            integer(m['close_price_krw'], 1)
            if m['trade_price_date'] >= m['calendar_month'] + '-01':
                raise ValueError('future trade-price information')
        ids = [d['id'] for d in self._market['dividends']]
        if len(ids) != len(set(ids)):
            raise ValueError('duplicate dividends')

    def _month(self, state, month):
        integer(month, 1)
        if state['month_completed'] != month - 1:
            raise ValueError('month replay or skipped month')
        for key in ('cash_krw', 'deposit_krw', 'etf_units'):
            integer(state[key])
        return self._market['monthly'][month - 1]

    def view(self, state, month, income, ubi, debt):
        m = self._month(state, month)
        for value in (income, ubi, debt):
            integer(value)
        cutoff = m['trade_price_date']
        return {'month': month, 'calendar_month': m['calendar_month'],
                'information_cutoff': cutoff, 'trade_price_krw': m['trade_price_krw'],
                'cash_after_inflows_krw': state['cash_krw'] + income + ubi,
                'deposit_krw': state['deposit_krw'], 'etf_units': state['etf_units'],
                'income_krw': income, 'ubi_krw': ubi, 'fixed_debt_payment_krw': debt,
                'past_monthly_closes': deepcopy([x for x in self._market['history_monthly_closes']
                                               if x['date'] <= cutoff][-6:]),
                'past_dividends': [{'payment_date': d['payment_date'], 'per_unit_krw': d['per_unit_krw']}
                                   for d in self._market['dividends'] if d['payment_date'] <= cutoff][-6:]}

    def settle(self, state, month, income, ubi, debt, choice):
        visible = self.view(state, month, income, ubi, debt)
        action(choice)
        if any(choice['cbdc_use_krw'].values()):
            raise ValueError('cash-only pilot')
        m = self._month(state, month)
        price = visible['trade_price_krw']
        sell, buy, delta = choice['sell_units'], choice['buy_units'], choice['deposit_delta_krw']
        consumption = sum(choice['consumption_krw'].values())
        deposit = state['deposit_krw'] + delta
        cash = visible['cash_after_inflows_krw'] + sell * price - buy * price - delta - consumption - debt
        errors = []
        if sell > state['etf_units']:
            errors.append('ETF_OVERSELL')
        if deposit < 0:
            errors.append('DEPOSIT_OVERDRAW')
        if cash < 0:
            errors.append('CASH_BUDGET')
        if errors:
            return {'valid': False, 'violations': errors}
        closing = deepcopy(state)
        closing.update(cash_krw=cash, deposit_krw=deposit, etf_units=state['etf_units'] - sell + buy,
                       month_completed=month)
        cal = m['calendar_month']
        # Monthly actions occur on the first day, before every observed cum date
        # in this pilot. Do not silently generalize to intramonth trading.
        for d in self._market['dividends']:
            if d['last_cum_date_derived'][:7] == cal:
                if d['last_cum_date_derived'] <= cal + '-01':
                    raise ValueError('ambiguous same-day dividend cutoff')
                if d['id'] in closing['dividend_rights'] or d['id'] in closing['paid_dividend_ids']:
                    raise ValueError('duplicate entitlement')
                closing['dividend_rights'][d['id']] = closing['etf_units']
        dividend = 0
        for d in self._market['dividends']:
            if d['payment_date'][:7] == cal:
                if d['id'] in closing['paid_dividend_ids'] or d['id'] not in closing['dividend_rights']:
                    raise ValueError('missing or replayed dividend entitlement')
                dividend += closing['dividend_rights'].pop(d['id']) * d['per_unit_krw']
                closing['paid_dividend_ids'].append(d['id'])
        earned = interest(deposit)
        closing['cash_krw'] += dividend
        closing['deposit_krw'] += earned
        before = state['cash_krw'] + state['deposit_krw'] + state['etf_units'] * price
        after = closing['cash_krw'] + closing['deposit_krw'] + closing['etf_units'] * m['close_price_krw']
        price_gain = closing['etf_units'] * (m['close_price_krw'] - price)
        assert after == before + income + ubi - consumption - debt + dividend + earned + price_gain
        return {'valid': True, 'closing_state': closing, 'dividend_cash_krw': dividend,
                'deposit_interest_krw': earned, 'etf_value_krw': closing['etf_units'] * m['close_price_krw'],
                'liquid_asset_identity_residual_krw': 0}
