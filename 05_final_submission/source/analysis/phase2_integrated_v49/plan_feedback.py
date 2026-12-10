"""Known-schedule projections and unexecuted payment alternatives; no future markets."""
from copy import deepcopy
from phase2_integrated_v24.ledger import ReferenceLedger

def fifo(lots,use,month):
    lots=deepcopy(lots);available=sum(x['amount_krw']for x in lots)
    if use>available:return None
    remaining=use
    for lot in sorted(lots,key=lambda x:(x['expiry_month'] is None,x['expiry_month'] or 10**9,x['id'])):
        take=min(remaining,lot['amount_krw']);lot['amount_krw']-=take;remaining-=take
    expired=sum(x['amount_krw']for x in lots if x['expiry_month']==month)
    return [x for x in lots if x['amount_krw'] and (x['expiry_month']is None or x['expiry_month']>month)],expired

def add_feedback(request,env):
    r=deepcopy(request)
    if r['stage']not in ('plan','revise_plan','decide'):return r
    month=r['month'];context=r['context'];end=min(24,context['plan_horizon_end'])
    sources=context['sources'];opened=next(x['data']for x in sources if x['id']==f'state/m{month:03d}_open')
    observed=next(x['data']['observed']for x in sources if x['id']==f'event/m{month:03d}_environment')
    incomes=env.income_schedule();schedule=[]
    for m in range(month,end+1):
        insurance=env.insurance.get(env.record_id,m,env.condition)
        schedule.append(dict(**incomes[m-1],new_lot_expiry_month=env.expiry[m-1],rent_claim_krw=env.insurance.rent_claim(env.record_id,m),direct_health_krw=insurance['health_direct_krw'],direct_pension_krw=insurance['pension_direct_krw'],debt_claim_krw=env.debt_for_month(m)))
    context['planning_calendar']=dict(rows=schedule,opening_cbdc_lots=deepcopy(opened['cbdc_lots']),opening_includes_this_month_grant=True,qualification='연구 시나리오의 공지 일정. 원천공제·현금 기본소득은 순유입에 포함. 기존 미납·연체비용은 별도이며 미래 소비·수익·잔액 예측이 아님.',first_ui_unpaid_month=max((i for i,u in enumerate(env.ui,1)if u),default=0)+1)
    if r['stage']!='decide':return r
    actions=context['active_plan']['data']['schedule'];lots=deepcopy(opened['cbdc_lots']);rows=[]
    for entry in schedule:
        m=entry['month'];act=actions.get(str(m))
        if act is None:break
        carry=sum(x['amount_krw']for x in lots)
        if m!=month and entry['cbdc_grant_krw']:
            lots.append(dict(id=f'policy_m{m:03d}',amount_krw=entry['cbdc_grant_krw'],expiry_month=entry['new_lot_expiry_month']))
        use=sum(act['cbdc_use_krw'].values());available=sum(x['amount_krw']for x in lots);z=fifo(lots,use,m)
        row=dict(month=m,carry_before_new_grant_krw=carry-entry['cbdc_grant_krw']if m==month else carry,new_grant_krw=entry['cbdc_grant_krw'],available_cbdc_krw=available,planned_use_krw=use)
        if z is None:
            row.update(status='PLANNED_USE_EXCEEDS_AVAILABLE',excess_krw=use-available);rows.append(row);break
        lots,expired=z
        cash_consumption=sum(act['consumption_krw'].values())-use
        current_claims=sum(entry[k]for k in ['direct_health_krw','direct_pension_krw','debt_claim_krw'])
        # Housing is already in consumption; do not add the rent claim a second time.
        subtotal=cash_consumption+sum(act['other_cash_spending_krw'].values())+current_claims+act['housing_payment_krw']['old_rent_arrears']
        row.update(status='CBDC_SCHEDULE_VALID',expired_krw=expired,end_cbdc_krw=sum(x['amount_krw']for x in lots),closing_lots=deepcopy(lots),planned_cash_consumption_krw=cash_consumption,net_cash_income_krw=entry['net_cash_income_krw'],cash_flow_before_financial_trades_and_existing_nonrent_arrears_fees_krw=entry['net_cash_income_krw']-subtotal)
        rows.append(row)
    action=deepcopy(actions[str(month)])
    ledger_observed=deepcopy(observed)
    from phase2_final_insurance_adapter_20261111 import INCOME_BASIS
    for event in ledger_observed["events"]:
        if event["id"]=="mandatory_insurance":
            event["facts"]=dict(debt_monthly_krw=env.debt_for_month(month),income_basis=INCOME_BASIS,insurance=env.insurance.get(env.record_id,month,env.condition))
    def preview(a):
        # Deliberately bypass Environment.preview: that settles realized month-end prices/dividends.
        v=ReferenceLedger.preview(env,deepcopy(opened),deepcopy(ledger_observed),deepcopy(a))
        if not v['valid']:return dict(valid=False,violations=v['violations'])
        return dict(valid=True,cash_before_month_end_returns_krw=v['closing_state']['cash_krw'],deposit_before_month_end_returns_krw=v['closing_state']['deposit_krw'],etf_units=v['closing_state']['etf_units'],arrears_krw=v['closing_state']['arrears_krw'],rent_arrears_krw=v['closing_state']['rent_arrears_krw'])
    base=preview(action);alternative=deepcopy(action);room=max(0,sum(x['amount_krw']for x in opened['cbdc_lots'])-sum(action['cbdc_use_krw'].values()));extra=0
    for item in env.rules.cbdc_eligible_items:
        inc=min(room,max(0,action['consumption_krw'][item]-action['cbdc_use_krw'][item]));alternative['cbdc_use_krw'][item]+=inc;room-=inc;extra+=inc
    alt=preview(alternative)
    context['plan_feedback']=dict(calculation_scope='미집행 조건부 계산. 월별 현금 수지는 기존 비월세 미납·연체비용·금융거래·금융수익을 제외한 소계이며 기말 현금잔액이 아님. 당월 비교는 공통 납부 장부를 적용하되 월말 실제 ETF가격·분배금·이자를 미리 노출하지 않음.',cbdc_projection=rows,current_plan=base,same_consumption_payment_alternative=dict(extra_cbdc_use_krw=extra,preview=alt,action=alternative if extra else None,consumption_and_voluntary_financial_choices_unchanged=True),maintain_or_change_is_model_choice=True,not_an_optimality_claim=True)
    from .alternatives import compare
    context['plan_feedback']['model_alternative_comparison']=compare(env,opened,observed,action,context['active_plan']['data']['alternative_action'])
    from .fund_horizon import attach
    return attach(r,env)
