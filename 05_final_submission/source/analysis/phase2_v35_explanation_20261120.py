"""Separate five living items from rent-inclusive ledger totals; unchanged settlement."""
from copy import deepcopy
from phase2_v34_explanation_20261120 import prepare_request as previous_prepare, explanation_review as previous_review
FIVE=('food','healthcare','communication','public_transport')
RULES='''
【월세 포함 전·후 합계는 서로 다름】
보호 생활소비 5항목 합계 S는 식비+기타주거비+의료+통신+대중교통이며 월세를 포함하지 않는다. action.consumption_krw.housing은 월세와 기타주거비의 합이므로 S에 통째로 더하지 말고 housing_payment_krw.other_housing만 더한다. 월세 포함 합계 T=S+당월 실제 월세 납부액이다. 기존 원장의 selected_protected_category_total_krw는 월세를 포함한 T이며 S가 아니다.
보호한도 K 적용 전 S, 월세를 포함한 T, 보호예약 현금을 각각 구분한다. 의무납부 전 5항목 보호예약 현금은 min(K,S)-min(min(K,S),5항목 CBDC 결제액)이다. 월세 보호 잔여한도는 max(0,K-S)이다. 최종 원장의 protected_cash_krw는 월세를 포함한 보호예약 현금으로 표시되므로 5항목만의 예약과 이름을 구분한다. 예약은 추가 지출이 아니다. 예를 들어 S가 440,000원이고 월세가 500,000원이면 T는 940,000원이며 '5항목 940,000원'이라고 부르지 않는다. 이 구분은 설명용이며 소비액·납부순서·한도를 변경하지 않는다.
'''
def prepare_request(request,env):
    r=previous_prepare(request,env);r['system']+=RULES
    sources={s['id']:s for s in r['context']['sources']}
    for row in r['context']['explanation_ledger']:
        d=sources[row['source_id']]['data'];act=d['action'];p=d['calculation']['priority']
        facts=row['facts'];facts['rent_inclusive_protected_total_krw']=facts.pop('selected_protected_total_krw')
        facts['rent_inclusive_priority_reserved_cash_krw']=facts.pop('priority_reserved_cash_krw')
        parts={k:act['consumption_krw'][k]for k in FIVE};parts['other_housing']=act['housing_payment_krw']['other_housing']
        five=sum(parts.values());rent=act['housing_payment_krw']['current_rent'];cbdc=sum(act['cbdc_use_krw'][k]for k in FIVE);cap=p['priority_cap_krw']
        assert five+rent==p['selected_protected_category_total_krw']
        row['derived_protection_breakdown']=dict(five_living_items_krw=parts,five_living_total_excluding_rent_krw=five,current_rent_paid_krw=rent,total_including_rent_krw=five+rent,five_living_reserved_cash_krw=min(cap,five)-min(min(cap,five),cbdc),rent_protection_remaining_cap_krw=max(0,cap-five),derivation='action의 4개 소비항목+housing_payment.other_housing; 월세는 current_rent 별도. 계산한 설명값이며 원장을 수정하지 않음')
    if r['stage'] in ('plan','revise_plan'):
        r['context'].pop('cashflow_reference',None)
        r['system']+='\n【이번 호출은 계획 작성】반환 최상위 키는 supersedes, reason, claims, schedule 네 개뿐이다. 선택용 이해문항·cashflow_check·asset_payment_reason은 반환하지 않는다. 소득은 공지 일정으로 검토하되 계획 이유는 reason에, 월별 선택은 schedule에 기록한다.\n'
    return r

def explanation_review(answer,request):
    r=deepcopy(request);r['context'].setdefault('cashflow_reference',{})
    return previous_review(answer,r)
