"""Same-opening-state counterfactual; no market lookahead, calls or execution."""
from copy import deepcopy
from phase2_integrated_v24.ledger import ReferenceLedger
from phase2_final_insurance_adapter_20261111 import INCOME_BASIS
from .contracts import action as validate_action


def compare(env, opened, observed, current, alternative):
    obs=deepcopy(observed)
    for e in obs['events']:
        if e['id']=='mandatory_insurance':
            e['facts']=dict(debt_monthly_krw=env.debt_for_month(obs['month']),income_basis=INCOME_BASIS,insurance=env.insurance.get(env.record_id,obs['month'],env.condition))
    def evaluate(action):
        validate_action(action)
        v=ReferenceLedger.preview(env,deepcopy(opened),deepcopy(obs),deepcopy(action))
        requested=dict(total_consumption_krw=sum(action['consumption_krw'].values()),cash_consumption_krw=sum(action['consumption_krw'].values())-sum(action['cbdc_use_krw'].values()),cbdc_use_krw=sum(action['cbdc_use_krw'].values()))
        if not v['valid']:
            return dict(valid=False,violations=v['violations'],requested=requested,calculation=v.get('calculation'),outcome=None)
        s=v['closing_state'];c=v['calculation']
        outcome=dict(total_consumption_krw=c['consumption_total_krw'],cash_consumption_krw=c['consumption_cash_krw'],cbdc_use_krw=c['cbdc_used_krw'],cash_close_krw=s['cash_krw'],deposit_close_krw=s['deposit_krw'],etf_units=s['etf_units'],financial_assets_at_current_price_krw=s['cash_krw']+s['deposit_krw']+s['etf_units']*obs['etf_price_krw'],cbdc_expired_krw=sum(x['expired_krw']for x in v['cbdc_expired']),cbdc_remaining_krw=sum(x['amount_krw']for x in s['cbdc_lots']),arrears_krw=sum(s['arrears_krw'].values())+s['rent_arrears_krw'])
        from .balances import balance_table
        return dict(valid=True,violations=[],requested=requested,outcome=outcome,mandatory_payment=v['mandatory_payment'],balance_table=balance_table(opened,v))
    base=evaluate(current);alt=evaluate(alternative)
    delta={k:alt['outcome'][k]-v for k,v in base['outcome'].items()}if base['valid']and alt['valid']else None
    return dict(current=base,alternative=alt,alternative_action=deepcopy(alternative),delta_alternative_minus_current=delta,executed=False,scope='당월 동일 월초·현재 ETF가격·공통 강제납부. 월말 수익/미래 시장가격 미반영. 예금 이체는 자산 창출이 아님. 불가능한 안의 차이는 계산하지 않음.',choice_is_free=True)


_previous_compare = compare
def compare(env, opened, observed, current, alternative):
    result = _previous_compare(env, opened, observed, current, alternative)
    if result['delta_alternative_minus_current'] is not None:
        from phase2_pilot.settlement import interest
        base = result['current']['outcome']['deposit_close_krw']
        alt = result['alternative']['outcome']['deposit_close_krw']
        result['deposit_interest_comparison'] = dict(
            month=observed['month'], annual_rate='0.02',
            monthly_rate_formula='(1.02)^(1/12)-1', rounding='ROUND_HALF_UP_KRW',
            current_principal_before_interest_krw=base,
            alternative_principal_before_interest_krw=alt,
            principal_delta_alternative_minus_current_krw=alt-base,
            current_month_interest_krw=interest(base),
            alternative_month_interest_krw=interest(alt),
            interest_delta_alternative_minus_current_krw=interest(alt)-interest(base),
            scope='같은 달 선택 후 원금에 대한 계약상 이자 비교. 원금 차이는 이자가 아님. 미래 입출금·ETF수익 예측이나 현재 사용 가능 현금이 아님.')
    return result
