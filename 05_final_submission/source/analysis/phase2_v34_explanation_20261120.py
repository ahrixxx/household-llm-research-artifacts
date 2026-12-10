"""Request-side clarification only. No answer rewriting, new economic rules or calls."""
from copy import deepcopy

RULES='''
【기준월과 설명 대조】
선택의 cashflow_check 기준월과 순현금유입은 context.cashflow_reference에 시스템이 지정했다. 당월·첫달로 임의 교체하지 않는다. 서식의 미기입(null) 지출과 수지는 자신의 선택을 집행하는 기준으로 계산한다. 이 검사는 그 기준월의 공지 순소득에서 당월 집행지출을 고정하여 뺀 진단이며, 실제 미래 지출 예측이 아니다. 계획·반성에는 선택 전용 cashflow_check를 추가하지 않는다.
같은 설명에서 현금전용 항목을 0이라고 요약하면서 상세액을 양수로 쓰지 않는다. 각 항목 소비액-CBDC 결제액이 그 항목 현금결제액이다. 건강보험 등 소비 밖 납부는 별도이며 보호예약액은 추가 지출이 아니다. 보호항목 선택 총액, 실제 현금결제액, 우선순위 보호예약 현금은 서로 다른 값이다.
회상·반성은 explanation_ledger의 source_id와 정확한 paths로 원장 근거를 확인한다. 자발적 예금 인출과 시스템 자동 인출을 구분한다. 현금이 증가·감소했다고 쓰려면 어느 월의 월말잔액에서 어느 월의 월말잔액으로 변했는지 두 금액을 명시한다. 한 달의 월초→월말 변화와 여러 달 월말→월말 추세를 혼동하지 않는다. 비교 자료가 없으면 추세를 단정하지 않는다.
가격이 상승하는데 명목 소비액도 줄면 같은 가격 기준 실질소비도 줄어든다. 지출 축소로 예산 부담을 덜었다는 판단과 실질소비·구매력 감소를 완화했다는 판단은 구별한다. 소비 증액·예금 입금·ETF 매수를 의무화하지 않는다. 수치를 재서술할 때 원장값을 일관되게 인용한다. 자동 대조가 자유서술의 의미 전체를 보증하지 않는다.
'''

def reference(env,month):
    end=max((i for i,u in enumerate(env.ui,1) if u),default=0)
    ref=end+1 if month<=end<24 else month
    return dict(current_month=month,reference_month=ref,
        basis='실업급여 첫 미지급월' if ref!=month else '당월',
        net_cash_income_krw=env.income_schedule()[ref-1]['net_cash_income_krw'],
        spending_basis='당월 집행 현금지출 고정; 예금·ETF 거래 제외',
        future_spending_forecast=False)

def ledger_rows(sources):
    rows=[]
    for source in sources:
        if source.get('kind')!='execution':continue
        d=source['data'];c=d['calculation'];p=c['priority'];m=c['mandatory_payment'];act=d['action']
        fields={
            'selected_protected_total_krw':('/calculation/priority/selected_protected_category_total_krw',p['selected_protected_category_total_krw']),
            'priority_reserved_cash_krw':('/calculation/priority/protected_cash_krw',p['protected_cash_krw']),
            'voluntary_withdrawal_krw':('/calculation/mandatory_payment/voluntary_withdrawal_krw',m['voluntary_withdrawal_krw']),
            'automatic_withdrawal_krw':('/calculation/mandatory_payment/automatic_deposit_withdrawal_krw',m['automatic_deposit_withdrawal_krw']),
            'closing_cash_krw':('/closing_state/cash_krw',d['closing_state']['cash_krw']),
            'closing_deposit_krw':('/closing_state/deposit_krw',d['closing_state']['deposit_krw'])}
        rows.append(dict(source_id=source['id'],month=source['month'],
            facts={k:dict(path=path,value=value)for k,(path,value)in fields.items()},
            actual_cash_consumption_by_item_krw={k:v-act['cbdc_use_krw'][k]for k,v in act['consumption_krw'].items()},
            cash_consumption_formula='action.consumption_krw - action.cbdc_use_krw'))
    return sorted(rows,key=lambda r:r['month'])

def prepare_request(request,env):
    r=deepcopy(request);ctx=r['context'];ref=reference(env,r['month'])
    ctx['cashflow_reference']=ref
    ctx['explanation_ledger']=ledger_rows(ctx['sources'])
    r['system']+=RULES
    if r['stage']=='decide':
        r['output_contract']['cashflow_check']=dict(reference_month=ref['reference_month'],
            net_cash_income_krw=ref['net_cash_income_krw'],current_cash_outflow_krw=None,balance_before_saving_krw=None)
    return r

def explanation_review(answer,request):
    """Triage ambiguous prose; never label lexical matches as proven economic errors."""
    from phase2_v33_arithmetic_review_v2_20261120 import scan
    import json
    text=json.dumps(answer,ensure_ascii=False)
    flags=[]
    for token,label in [('0원','항목별 현금 0 요약과 상세액 대조'),('예약','보호예약과 실제지출 구분'),('자동','자동·자발적 인출 구분'),('줄','증감 비교 양끝 월·잔액 확인'),('감소','증감·명목실질 구분'),('구매력','가격·명목소비·예산부담 구분')]:
        if token in text:flags.append(label)
    ref=request['context']['cashflow_reference'];a=answer.get('cashflow_check',{})
    details={k:dict(expected=ref[k],answer=a.get(k),matches=type(a.get(k))is int and a[k]==ref[k])for k in ['reference_month','net_cash_income_krw']} if request['stage']=='decide' else {}
    return dict(reference_checks=details,explicit_equations=scan(text),semantic_review_candidates=flags,
        semantic_status='REQUIRES_REVIEW_NOT_AUTOMATICALLY_CERTIFIED',
        evidence_source_ids=[r['source_id']for r in request['context']['explanation_ledger']],
        automatic_correction=False,reanswer_requested=False)
