"""Explicit comparison endpoints for liquid assets, not total household net worth."""
from phase2_v35_explanation_20261120 import prepare_request as prior_prepare, explanation_review
RULES='''
【자산 증감의 비교 시점과 범위】
'이번 달 자산 증감'의 기본 비교는 전월말→당월말이다. 당월 소득·현금 지급이 이미 반영된 월초→당월말 비교는 '소득 반영 후 월초자원에서 지출·거래 후 변동'으로 별도 표시한다. 두 기준의 증감을 바꿔 부르지 않는다. 소득 유입 후 지출로 줄었다는 사실은 전월말보다 자산이 줄었다는 뜻이 아니다.
자산 증감을 숫자로 설명하면 비교 시작·종료 시점, 양쪽 금액, 범위를 함께 쓴다. 현금+예금과 현금+예금+ETF 평가액을 구분한다. 예금·ETF 내부 이동은 그 자체로 금융자산 소멸이 아니다. ETF는 해당 시점에 제공된 가격으로 평가하며 미공개 미래 가격을 만들지 않는다. 당월 선택 전 월말 값은 확정 장부가 아닌 선택안의 예상치로 표시한다.
이 실험의 유동금융자산은 현금+예금+ETF 평가액이다. CBDC 잔액·부동산·전체 부채원금·미지급 분배권리를 포함하지 않는다. 따라서 이를 가구 전체 순자산이라고 단정하지 않는다. 전체 순자산은 부채와 비금융자산을 포함한 자료가 모두 있을 때만 말할 수 있다. 첫달에는 전월말 대신 제공된 초기값을 기준으로 표시한다. 비교 자료가 없으면 알 수 없다고 하고 임의 복원하지 않는다.
asset_comparison 사건은 실제 집행 뒤 생성되는 장부 계산이다. 두 비교를 함께 읽고, 과거 사건의 비교 월을 현재 월로 바꾸어 인용하지 않는다. 소비·저축·투자 금액을 특정 방향으로 강제하는 지침이 아니다.
'''
def prepare_request(request,env):
 r=prior_prepare(request,env);r['system']+=RULES;return r

def comparison(month,previous,opened,execution,previous_price,opening_price):
 close=execution['closing_state']
 def snapshot(s,etf):return dict(cash_deposit_krw=s['cash_krw']+s['deposit_krw'],liquid_financial_assets_krw=s['cash_krw']+s['deposit_krw']+etf,etf_value_krw=etf)
 before=snapshot(previous,previous['etf_units']*previous_price);start=snapshot(opened,opened['etf_units']*opening_price);end=snapshot(close,execution['etf_value_krw'])
 def row(label,value):return dict(from_basis=label,to_basis=f'{month}개월 말',from_values=value,to_values=end,change_krw={k:end[k]-value[k]for k in ['cash_deposit_krw','liquid_financial_assets_krw']})
 return dict(type='asset_comparison',month=month,scope='현금+예금 및 현금+예금+ETF 평가액; 가구 전체 순자산 아님',excluded=['CBDC','부동산','전체 부채원금','미지급 분배권리'],previous_close_to_current_close=row(f'{month-1}개월 말'if month>1 else '시나리오 초기값',before),after_income_open_to_current_close=row(f'{month}개월 소득 반영 후 월초',start),tags=['asset_change','comparison_basis'])
