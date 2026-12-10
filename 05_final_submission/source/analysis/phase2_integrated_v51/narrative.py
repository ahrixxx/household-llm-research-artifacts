"""Ground prose review candidates in immutable requested and previewed amounts.

Lexical evidence is not a semantic verdict. Never rewrites choices or retries.
"""
import re
from fractions import Fraction
from copy import deepcopy
from phase2_v36_asset_basis_20261120 import prepare_request as previous_prepare
# Korean instructions only; item-level amounts remain a free household choice.
RULES='''
【설명과 이번 선택의 일치】
소비항목을 설명할 때 해당 action 항목의 총액인지 현금 결제분인지 CBDC 결제분인지 구별한다. 공교육비와 사교육비는 다른 항목이다. 과거 관측액·이전 계획·향후 대안의 금액은 해당 시점을 붙여 현재 선택액과 구분한다. 계획과 다르게 선택하면 deviation_reason에 바뀐 항목과 이유를 적는다.
예금의 자발 인출은 직접 선택한 deposit_delta_krw의 음수 부분이다. 시스템 자동인출은 이 선택과 별도이며 모든 생활비 부족분을 자동으로 채우는 장치가 아니다. 의무청구가 있을 때 의무납부와 한도 안의 보호생활소비 현금 예약을 함께 고려해 필요한 예금을 인출하며, 의무청구가 없으면 소비만을 위해 자동인출하지 않는다. 남는 비보호 소비·용돈 등의 현금 부족은 자발 인출·자발 ETF 매도·지출 조정 등 허용된 선택 안에서 판단한다. 예금입금·인출·ETF 거래나 소비 방향을 강제하는 지침은 아니다.
자동인출의 예상액은 실제 선택·보유현금·보호예약·의무청구·예금 잔액에 따라 달라진다. 예상 자동인출과 내가 선택한 자발 인출을 같은 금액으로 부르지 않는다. 시스템이 납부를 조정한 실제 집행액과 원래 선택액도 구별한다.
'''
def prepare_request(request,env):
    r=previous_prepare(request,env);r['system']+=RULES;return r

ALIASES={
 'food':['식비'],'dining_out':['외식비','외식'],'public_education':['공교육비','공교육'],
 'private_education':['사교육비','사교육'],'housing':['주거비'],
 'healthcare':['의료비','의료'],'recreation':['여가비','여가'],'durables':['내구재비','내구재'],
 'communication':['통신비','통신'],'clothing':['의류비','의류'],'public_transport':['대중교통비','대중교통'],
 'daily_necessities':['생필품비','생필품'],'vehicle_maintenance':['차량유지비','차량유지'],
 'other_living':['기타생활비','기타생활'],'other_housing':['기타주거비','기타주거','주거기타'],
 'current_rent':['월세'],'allowance':['용돈']}
LOOKUP={alias:k for k,aliases in ALIASES.items()for alias in aliases}
LABEL='|'.join(re.escape(x)for x in sorted(LOOKUP,key=len,reverse=True))
AMOUNT=r'(?P<number>\d[\d,]*(?:\.\d+)?)(?P<scale>백만|천만|만|억)?(?:\s*원)?(?![\d,.]|개월|월|년|%|주)'
PATTERN=re.compile(r'(?P<label>'+LABEL+r')(?:\s*(?:총액|현금분|현금결제|CBDC결제|CBDC분))?(?:\s*(?:은|는|을|를|이|가|:|=))*\s*'+AMOUNT)
WITHDRAW=re.compile(r'(?P<mode>자동|자발(?:적)?)(?:\s*예금)?\s*인출(?:액)?(?:\s*(?:은|는|:|=))*\s*'+AMOUNT)
def amount(m):
    s=m['number'];integer=s.split('.')[0]
    if ','in integer and not re.fullmatch(r'\d{1,3}(?:,\d{3})+',integer):raise ValueError('bad grouping')
    n=Fraction(s.replace(',',''))*{'':1,'만':10000,'백만':1000000,'천만':10000000,'억':100000000}[m['scale']or'']
    if n.denominator!=1:raise ValueError('fractional KRW')
    return int(n)

def review_decision(answer,preview,month):
    requested=answer['action'];actual=preview.get('action');payment=preview.get('mandatory_payment',{})
    tables={}
    for k,total in requested['consumption_krw'].items():
        cbdc=requested['cbdc_use_krw'][k];tables[k]=dict(total=total,cash=total-cbdc,cbdc=cbdc,reference='requested_action/consumption_krw/'+k)
    for k in ('current_rent','other_housing'):
        total=requested['housing_payment_krw'][k];tables[k]=dict(total=total,cash=total,cbdc=0,reference='requested_action/housing_payment_krw/'+k)
    total=requested['other_cash_spending_krw']['allowance'];tables['allowance']=dict(total=total,cash=total,cbdc=0,reference='requested_action/other_cash_spending_krw/allowance')
    rows=[];scope=[]
    for path,text in [('explanation/text',answer['explanation']['text']),('asset_payment_reason',answer['asset_payment_reason']),('deviation_reason',answer.get('deviation_reason')or'')]:
        for m in PATTERN.finditer(text):
            try:n=amount(m)
            except ValueError:continue
            k=LOOKUP[m['label']];table=tables[k];phrase=m[0]
            basis='cash'if '현금'in phrase else 'cbdc'if 'CBDC'in phrase else 'total'
            rows.append(dict(kind='item_amount',answer_path=path,span=list(m.span()),quote=m[0],context=text[max(0,m.start()-55):min(len(text),m.end()+55)],item=k,basis=basis,reported_krw=n,comparison_krw=table[basis],reference=table['reference'],other_bases={b:table[b]for b in ('total','cash','cbdc')},status='VALUE_MATCH_CONTEXT_UNVERIFIED'if n==table[basis]else 'REVIEW_ITEM_AMOUNT_SCOPE'))
        for m in WITHDRAW.finditer(text):
            try:n=amount(m)
            except ValueError:continue
            automatic=m['mode']=='자동';expected=payment.get('automatic_deposit_withdrawal_krw')if automatic else max(0,-requested['deposit_delta_krw'])
            rows.append(dict(kind='withdrawal_amount',answer_path=path,span=list(m.span()),quote=m[0],context=text[max(0,m.start()-55):min(len(text),m.end()+55)],reported_krw=n,comparison_krw=expected,reference='preview/mandatory_payment/automatic_deposit_withdrawal_krw'if automatic else 'max(0,-requested_action/deposit_delta_krw)',status='VALUE_MATCH_CONTEXT_UNVERIFIED'if n==expected else 'REVIEW_WITHDRAWAL_AMOUNT_SCOPE'))
        for sentence in re.split(r'(?<!\d)[.!?]\s*|(?<=\d)\.(?!\d)\s*|\n',text):
            if '자동'in sentence and re.search(r'생활비|생활소비|현금소비|현금지출|부족분|적자',sentence):
                scope.append(dict(answer_path=path,quote=sentence,status='REVIEW_AUTOMATIC_SCOPE_NOT_PROVEN_ERROR'))
    return dict(month=month,item_reference=tables,withdrawal_reference=dict(voluntary_selected_krw=max(0,-requested['deposit_delta_krw']),automatic_preview_krw=payment.get('automatic_deposit_withdrawal_krw'),protected_cash_gap_financed_krw=payment.get('protected_living_cash_gap_financed_krw'),preview_valid=preview.get('valid'),requested_deposit_delta_krw=requested['deposit_delta_krw'],executed_deposit_delta_krw=payment.get('executed_deposit_delta_krw')),comparisons=rows,scope_candidates=scope,requested_vs_executed_action_same=None if actual is None else requested==actual,all_prose_verified=False,automatic_correction=False,reanswer_requested=False,changes_execution_validity=False,coverage='Explicit nearby item/withdrawal amounts only; temporal, aggregate and payment-basis scope needs human review. No inference from absent mentions.')

_prior_review_decision = review_decision

def review_decision(answer, preview, month):
    result = _prior_review_decision(answer, preview, month)
    candidates = []
    payment = preview.get('mandatory_payment', {})
    obligations = payment.get('total_obligations_before_krw', 0)
    pattern = re.compile(r'의무(?:청구|납부)(?:[·,\s]*(?:미납|연체비용|청구))*(?:가|이|는|은)?\s*없(?:다|습니다|어서|어|고|으며|음)')
    for field in ('explanation', 'asset_payment_reason', 'deviation_reason'):
        value=answer.get(field)
        text=value.get('text','') if isinstance(value,dict) else value or ''
        for match in pattern.finditer(text):
            if obligations>0:
                candidates.append(dict(kind='POSITIVE_OBLIGATIONS_VS_NONE_PHRASE',answer_field=field,quote=match[0],observed_obligations_krw=obligations,status='REVIEW_CONTEXT_NOT_AUTOMATIC_ERROR'))
        for match in re.finditer(r'월\s*2\s*%',text):
            if re.match(r'\s*(?:가|는|이)?\s*아니',text[match.end():]):continue
            candidates.append(dict(kind='MONTHLY_VS_ANNUAL_RATE_PHRASE',answer_field=field,quote=text[max(0,match.start()-12):match.end()+20],contract_annual_rate='0.02',status='REVIEW_CONTEXT_NOT_AUTOMATIC_ERROR'))
        for match in re.finditer(r'([\d,]+)원이\s*남아\s*([\d,]+)원을\s*예금으로\s*(?:옮|이체)',text):
            candidates.append(dict(kind='BEFORE_AFTER_TRANSFER_PHRASE',answer_field=field,quote=match[0],remaining_krw=int(match[1].replace(',','')),transfer_krw=int(match[2].replace(',','')),requested_deposit_delta_krw=answer['action']['deposit_delta_krw'],status='REVIEW_CONTEXT_NOT_AUTOMATIC_ERROR'))
    result['precision_v42']=dict(candidates=candidates,automatic_reanswer=False,changes_execution_validity=False,all_prose_verified=False)
    return result
