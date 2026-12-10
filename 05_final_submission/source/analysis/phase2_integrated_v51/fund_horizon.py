"""Conditional liquidity needs, before new portfolio allocation; no market lookahead."""
from copy import deepcopy
from .contracts import action as validate_action


def calculate(opening_liquid, rows):
    """Opening includes current income. Later known income is counted once.

    Each row gives required cash outflow, not internal deposit transfers.
    Positive maximum draw is the part of opening liquidity needed to bridge
    deficits; positive terminal flow cannot undo an earlier funding shortfall.
    """
    if type(opening_liquid) is not int or opening_liquid < 0 or not rows:
        raise ValueError('Invalid opening or empty horizon')
    cumulative = 0
    minimum = 0
    trace = []
    for i, row in enumerate(rows):
        income, outflow = row['net_cash_income_krw'], row['cash_outflow_krw']
        if any(type(v) is not int or v < 0 for v in (income, outflow)):
            raise ValueError('Invalid cashflow')
        cumulative += (income if i else 0) - outflow
        minimum = min(minimum, cumulative)
        trace.append(dict(month=row['month'],income_added_krw=income if i else 0,
                          cash_outflow_krw=outflow,liquid_before_new_portfolio_allocation_krw=opening_liquid+cumulative))
    need = -minimum
    return dict(opening_cash_plus_withdrawable_deposit_krw=opening_liquid,
                required_opening_liquidity_krw=need,
                uncovered_gap_krw=max(0,need-opening_liquid),
                opening_liquidity_not_needed_for_this_plan_krw=max(0,opening_liquid-need),
                ending_liquid_before_new_portfolio_allocation_krw=opening_liquid+cumulative,rows=trace)


def attach(request, env):
    r=deepcopy(request);c=r['context'];m=r['month']
    opened=next(x['data'] for x in c['sources'] if x['id']==f'state/m{m:03d}_open')
    feedback=c['plan_feedback'];calendar=c['planning_calendar']['rows'];actions=c['active_plan']['data']['schedule']
    info=dict(status='UNAVAILABLE',start_month=m,end_month=calendar[-1]['month'],
              scope='현재 계획기간의 현금+자유인출 예금, 신규 금융배분 전 조건부 계산. 당월 소득은 월초에 포함되어 재가산하지 않음. 예금이체는 제외. 기존 ETF는 자금에 미포함, 신규 ETF거래·금융수익은 가정하지 않음. 이자·미래시장정보 미사용. 잔여는 투자 권고액이나 장기 여유자금 확정액이 아님. 추가 대비액/계획 이후 필요는 LLM 판단이며 이 표에 예약하지 않음.')
    feedback['fund_horizon']=info
    # Do not present a clean surplus when unpaid obligations/fees are omitted.
    if sum(opened['arrears_krw'].values()) or opened['rent_arrears_krw'] or sum(x['accrued_units']//6000-x['paid_fee_krw'] for x in opened.get('arrears_cost_lots',[])):
        info['reason']='기존 미납 또는 연체비용 상태: 이 단순 계산으로 잔여자금 확정 불가';return r
    if not feedback['current_plan']['valid']:
        info['reason']='당월 계획 실행 불가';return r
    projections=feedback['cbdc_projection']
    if len(projections)!=len(calendar) or any(x['status']!='CBDC_SCHEDULE_VALID' for x in projections):
        info['reason']='계획 누락 또는 CBDC 가용액 초과';return r
    rows=[]
    for entry, projection in zip(calendar,projections):
        month=entry['month'];a=actions.get(str(month))
        if a is None:
            info['reason']='계획 누락';return r
        validate_action(a)
        if any(v>a['consumption_krw'][k] or (v and k not in env.rules.cbdc_eligible_items) for k,v in a['cbdc_use_krw'].items()):
            info['reason']='CBDC 적격성 또는 항목별 소비액 초과';return r
        if a['housing_payment_krw']['current_rent']!=entry['rent_claim_krw']:
            info['reason']='월세 청구와 선택 납부 불일치';return r
        outflow=entry['net_cash_income_krw']-projection['cash_flow_before_financial_trades_and_existing_nonrent_arrears_fees_krw']
        rows.append(dict(month=month,net_cash_income_krw=entry['net_cash_income_krw'],cash_outflow_krw=outflow))
    info.update(calculate(opened['cash_krw']+opened['deposit_krw'],rows),status='CONDITIONAL_PLAN_ONLY')
    return r
