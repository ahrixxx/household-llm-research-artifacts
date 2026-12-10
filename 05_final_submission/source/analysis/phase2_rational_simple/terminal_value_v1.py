"""Stationary CRRA continuation value, without a terminal asset target.

Exact for the continuous, full-payment, no-arrears safe-asset subproblem.
Unpriced arrears and provable zero-resource futures have explicit statuses, not
fabricated rewards. The common v24 ledger remains the final feasibility oracle.
"""
from copy import deepcopy
import math
from .model import DELTA, GAMMA, ANNUAL_RETURN
from phase2_integrated_v24.ledger import validate_state
from phase2_integrated_v24.late_costs import fee_totals

R=(1+ANNUAL_RETURN)**(1/12)
G=(DELTA*R)**(1/GAMMA)
PRICE=114.18/111.59
K=10000*PRICE


def geometric(q,n):
    return -math.expm1(n*math.log(q))/(1-q) if q!=1 else float(n)


def stationary_crra(assets, monthly_net_income):
    """Income arrives before consumption; interest on end-of-month saving.

    With delta*R<1 and constant positive income, Euler consumption declines
    until the no-borrowing constraint binds, then equals income. Summing the
    geometric series gives the infinite tail without a simulated death date.
    """
    a,y=float(assets),float(monthly_net_income)
    if a<0 or y<=0 or not 0<G<1:
        raise ValueError('POSITIVE_STATIONARY_INCOME_DOMAIN')
    def first(n):return (a+y*geometric(1/R,n))/geometric(G/R,n)
    if a==0:
        return dict(value=-K/y/(1-DELTA),marginal_value=K/y**2,
                    first_consumption_krw=y,months_until_asset_constraint=0)
    lo,hi=1,1
    while first(hi)*G**hi>y:
        hi*=2
        if hi>1048576:raise ArithmeticError('STATIONARY_BRACKET_FAILED')
    while lo<hi:
        mid=(lo+hi)//2
        if first(mid)*G**mid<=y:hi=mid
        else:lo=mid+1
    n=lo;c=first(n)
    assert c*G**(n-1)>=y*(1-1e-10) and c*G**n<=y*(1+1e-10)
    value=-K/c*geometric(DELTA/G,n)-DELTA**n*K/y/(1-DELTA)
    return dict(value=value,marginal_value=K/c**2,first_consumption_krw=c,
                months_until_asset_constraint=n)


class TerminalValue:
    def __init__(self,environment):
        if environment.condition not in ('B','C'):raise ValueError('B_C_ONLY')
        if environment.contract().get('version')!='integrated_mandatory_payment_v24':
            raise ValueError('V24_REQUIRED')
        self.env=environment
        s=environment.initial_state();s.update(month_completed=23,late_cost_accrued_through_month=23)
        ob=environment.observe(s,24)
        facts=next(e['facts'] for e in ob['events'] if e['id']=='current_environment')
        insurance=environment.insurance.get(environment.record_id,24,environment.condition)
        self.income=facts['remaining_income_krw']+(environment.pay[-1] if environment.condition=='C' else 0)
        self.payroll=insurance['pension_payroll_krw']+insurance['health_payroll_krw']
        self.direct=insurance['pension_direct_krw']+insurance['health_direct_krw']+environment.debt_for_month(24)
        self.rent=environment.insurance.rent_claim(environment.record_id,24)
        self.net=self.income-self.payroll-self.direct
        self.assumptions=dict(method='stationary_liquidity_constrained_CRRA',gamma=GAMMA,delta=DELTA,
            annual_return=ANNUAL_RETURN,price=PRICE,ui=0,extra_income=0,
            income_and_claims='last-month nominal, C transfer continues; scenario not forecast',
            current_rent='included in total consumption, not deducted twice',
            bequest=False,minimum_terminal_assets=None,terminal_liquidation=False,
            numerical_domain='continuous asset/consumption approximation; replay first24 in integer ledger',
            arrears='not netted, erased, forgiven, or assigned a guessed penalty')

    def evaluate(self,state):
        validate_state(state)
        if state['month_completed']!=24:raise ValueError('MONTH24_STATE_REQUIRED')
        if state['etf_units'] or state['cbdc_lots'] or any(state['dividend_rights'].values()):
            raise ValueError('SAFE_ASSET_DOMAIN_ONLY')
        a=state['cash_krw']+state['deposit_krw']
        arrears=sum(state['arrears_krw'].values())+state['rent_arrears_krw']+sum(fee_totals(state['arrears_cost_lots']).values())
        base=dict(value=None,finite=False,assets_krw=a,arrears_krw=arrears,
                  terminal_balance_target=None,observation_continues=True,assumptions=self.assumptions)
        if self.income-self.payroll==0:
            # Even zero discretionary consumption cannot preserve assets below
            # this bound. +0.5 permits the actual rounded interest in the most
            # favorable direction, so the exhaustion proof is conservative.
            q=self.direct+self.rent
            threshold=(R*q-.5)/(R-1) if q else 0
            if a==0 or (q and a<threshold):
                return dict(base,status='STRUCTURAL_NONFINITE_CONTINUATION',
                    reason='No future cash inflow; finite assets cannot indefinitely fund mandatory payments. Eventual zero consumption has nonfinite CRRA utility.',
                    max_funded_months_upper_bound=0 if a==0 else math.ceil(math.log(threshold/(threshold-a))/math.log(R))+1)
        if arrears:
            # A positive-income arrears state needs its repayment dynamics, not
            # a blanket subtraction from wealth. Preserve a generous upper bound
            # for auditing, but do not rank it as an exact terminal value.
            upper=stationary_crra(a,self.net)['value'] if self.net>0 else None
            return dict(base,status='ARREARS_CONTINUATION_NOT_PRICED',
                        value_upper_bound_ignoring_old_arrears=upper,
                        reason='Repayment/cost-cohort dynamics need a separate value calculation; no guessed finite score.')
        if self.net<=0 or self.net<max(self.rent,self.env.caps[-1]):
            return dict(base,status='STATIONARY_DOMAIN_NOT_PRICED',reason='Full-payment stationary dominance not established: income net of direct claims is below rent or the protection cap.')
        v=stationary_crra(a,self.net)
        return dict(base,**v,finite=True,status='FINITE_STATIONARY_CONTINUATION',
                    certification='exact reduced continuous model; shared-ledger scope checks still required')

    def __call__(self,state):return self.evaluate(state)
