"""Employment-horizon clarification; preserve completed v43 prompts."""
from phase2_integrated_v43.prompts import build as previous_build
# Compatibility exports; prompting.prepare_request replaces this draft with build(stage).
from phase2_integrated_v43.prompts import COMMON_PROMPT, STAGE_PROMPTS

EMPLOYMENT_HORIZON_RULE = """
【재취업 가정의 적용 기간】
실직 대상자의 재취업과 새로운 근로소득은 관찰기간인 1~24개월 동안 발생하지 않는 실험 조건이다. 이는 가구가 재취업을 거부하거나 구직 의지가 없다는 뜻이 아니다. 25개월 이후 재취업 여부·시점·임금은 미정이며, 재취업 성공도 평생 실직도 확정하지 않는다. 재취업 제한을 이동·사회활동·생활 필요가 없다는 뜻으로 해석하지 않는다. 관측되지 않은 일상 활동·이동·예방적 지출은 가구 상황에 맞게 선택할 수 있고, 미래 의료비·가족 지원 등 불확실한 필요에 대비할 수 있다. 관측 사실·선택한 활동·미래 가능성을 구분하고 목적과 비용의 관계를 기존 설명 필드에 짧게 밝힌다. 제공되지 않은 질병·사망·가구원 변동 등의 외부 사건을 이미 발생한 사실이나 확정 청구로 만들지 않는다. 활동과 대비 수준은 정책 조건과 재정 상황에 따라 달라질 수 있으며 모든 조건에서 같은 행동을 요구하지 않는다. 이 가정으로 재취업·새 근로소득·지원금·새 의무청구 등 제공된 실험 조건을 바꾸지 않는다.
"""

# Replace existing wording rather than append a second consumption instruction.
OLD_PROTECTION_TEXT = '그 한도 아래 소비도 선택 가능하며 조정 불가한 최소액으로 가정하지 않는다.'
NEW_PROTECTION_TEXT = '보호항목이라는 분류는 과거액·직전 선택액의 유지 의무나 항목별 최소 필요액을 뜻하지 않는다. 보호항목도 필요와 예산에 따라 유지·감액·증액할 수 있고, 비보호항목도 불필요하거나 먼저 0원으로 줄여야 하는 항목이 아니다. 의무청구의 납부 규칙은 그대로 따른다.'
OLD_CONSUMPTION_TEXT = '현재 생활과 장래 자금 필요를 함께 고려해 소비 유지·조정, 자산 사용·보존 대안을 비교한다.'
NEW_CONSUMPTION_TEXT = '현재 생활과 장래 자금 필요를 함께 고려해 소비 유지·조정과 자산 사용·보존을 비교한다. 실직 후 필요는 달라질 수 있으므로 과거액·보호 여부만으로 유지나 삭감을 정당화하지 않는다.'


OLD_PLAN_COMPARISON = '소비 유지/자산 사용과 지출 조정/자산 보존 대안을 검토하고 reason에 유지·변경 이유를 짧게 남긴다.'
NEW_PLAN_COMPARISON = '중요한 소비·자금배분 결정 하나에 대해 현재안과 실행 가능한 대안 하나를 같은 기간·소득·청구 조건에서 비교한다. 금액 차이, 생활상 이점·포기점, 현금·예금·인출 영향을 reason에 짧게 남긴다. 감당 가능성만으로 배분을 정당화하지 않는다. 가능한 대안이 없으면 제약을 밝히며 억지로 만들지 않는다.'
OLD_CHOICE_COMPARISON = 'asset_payment_reason에는 소비·납부 후 자금 배분과 비교한 대안을 짧게 쓴다.'
NEW_CHOICE_COMPARISON = 'asset_payment_reason에는 계획에서 비교한 대안과 현재 자금 배분을 채택한 이유를 짧게 쓴다. 조건이 그대로면 전체 비교를 반복하지 말고 계획 근거가 여전히 적용되는지 확인한다. 중요한 소득·청구·잔액 변화가 있으면 해당 대안을 다시 비교한다. 감당 가능성만으로 배분의 적절성을 확정하지 않으며, 새 응답 필드나 추가 호출은 요구하지 않는다.'

OLD_INFLATION_TEXT = '항목별 가격·수량은 미제공이며 CPI를 항목별 실제 가격으로 단정하지 않는다.'
NEW_INFLATION_TEXT = '항목별 실제 가격·수량은 미제공이다. CPI는 일반 구매력 참고값이며 항목별 실제 가격이나 매월·분기 상승률이 아니다. 세부 정보 부재만으로 명목액 유지·지출0을 정당화하지 않는다. 명목 유지 시 구매력 감소를 감수하는 이유를, 조정 시 생활 필요·자금 배분의 변화를 설명한다. CPI대로 자동 인상하거나 실제 항목 가격을 지어내지 않는다.'


OLD_FINANCE_TEXT = '부족자금의 지출 조정·인출·매도와 여유자금의 소비·현금 보유·예금·ETF 배분을 구별한다. 인출이 불필요하다는 말만으로 입금·투자하지 않는 이유를 대신하지 않는다. 현재 생활·납부, 자금 필요 시점, 알려진 예금이자와 불확실한 ETF 손익·분배금, 향후 자산 인출·축적을 비교한다.'
NEW_FINANCE_TEXT = '부족자금 조달과 여유자금 배분을 구별한다. 가까운 생활·납부, 불확실성 대비, 나머지 운용 검토 자금을 필요 시점과 함께 판단한다. 이는 강제 예약·새 계좌가 아니며 고정 비율이나 양수 잔액을 요구하지 않는다. 현금0%·자유인출 예금 연2%·ETF의 제공 기대수익과 손실위험을 비교한다. 인출 불필요·투자 위험이라는 말만으로 끝내지 않되 가까운 적자 충당에 필요한 자금의 미투자도 가능하다. 재취업 제한이 투자의무나 수익보장을 뜻하지 않는다. 배분 근거는 이번 단계의 기존 설명 필드에만 짧게 쓴다.'


OLD_PLAN_REFLECTION = '이전 계획은 유지 목표가 아니라 재검토 대상이다.'
NEW_PLAN_REFLECTION = '이전 계획은 유지 목표가 아니라 재검토 대상이다. 제공된 최근 반성에 재검토 쟁점이 있으면 중요한 하나를 현재안·대안 비교에 연결해, 검토 후 유지/변경/보류 중 판단과 이유를 기존 reason에 짧게 남긴다. 보류하면 부족한 정보나 다시 판단할 조건을 밝히고 같은 보류 이유가 여전히 적용되는지 확인한다. 반성은 오류가 있을 수 있는 해석이므로 현재 계약·원장과 대조하고 잘못된 전제는 그대로 따르지 않는다. 반성이 없거나 적용할 쟁점이 없으면 만들지 않는다.'
OLD_REFLECTION_FOLLOWUP = '실제 현금·자산 변화와 알려진 향후 소득에 근거해 유지/변경 이유, 다음에 재검토할 대안을 lessons/next_plan_considerations에 짧게 남긴다.'
NEW_REFLECTION_FOLLOWUP = '실제 현금·자산 변화와 알려진 향후 소득을 근거로, 이전 재검토 쟁점이 이번 계획·집행에서 어떻게 처리됐는지 제공 기록 범위에서 확인한다. 다음에 남길 핵심 쟁점은 무엇을 왜 비교할지 구체화해 기존 lessons/next_plan_considerations에 짧게 쓴다. 기록에 없으면 검토됐다고 추정하지 않고, 근거 없는 일반적 재검토 권고를 반복하지 않는다. 검토 후 유지도 가능하며 행동 변경·매수·소비 조정 자체를 요구하지 않는다.'


OLD_HORIZON_TEXT = '관찰 종료만을 이유로 자산을 소진·청산하지 않으며 이후 생활도 고려하되 제공되지 않은 재취업·임금·시장수익·정책변경을 확정하지 않는다.'
NEW_HORIZON_TEXT = '24개월은 생활 종료가 아니다. 관찰 종료만으로 자산을 소진·청산하거나 24개월 잔액이 남는다는 이유만으로 배분을 정당화하지 않는다. 현재 반복 현금수지가 이어질 경우 자산 인출·축적이 필요한지 조건부로 점검한다. 이는 25개월 이후 소득·청구·물가의 예측이 아니다. 공지된 소득 변화와 조건별 정책 지속 기대를 반영하되 B에 지급을 추가하거나 미제공 재취업·임금·시장수익을 확정하지 않는다. 적자·자산 감소도 선택 가능하며 장기 계산·소진월 예측·의무 기말잔액·강제 저축을 요구하지 않는다.'


OLD_ACCOUNTING_TEXT = '금융거래 전 수지, 거래 후 현금, 이자·가격변화 포함 자산 증감은 다르다.'
NEW_ACCOUNTING_TEXT = '당월 반복 현금수지는 당월 반복 순현금유입에서 집행된 소비의 현금 결제분(총소비−CBDC 결제), 기타현금지출, 실제 의무납부를 뺀 값이다. 월세가 소비 현금분에 포함되면 의무납부에서 다시 빼지 않고, 원천공제도 중복 차감하지 않는다. 예금/ETF 거래·금융수익은 별도로 구분한다. 미래 기준월 소득과 당월 지출을 결합한 cashflow_check는 당월 실제 수지가 아니다. 월초현금에는 당월 소득이 이미 포함되므로 다시 더하지 않는다. 예금 이체 후 현금과 거래 전 현금을 구별하며 입출금은 소득·소비가 아니다. 현금 감소와 현금+예금+ETF 자산 감소를 구별한다.'
OLD_ASSET_BASIS_TEXT = '자산 증감의 기본은 전월말→당월말이고 소득 반영 후 월초→월말은 별도다.'
NEW_ASSET_BASIS_TEXT = '자산 증감은 전월말→당월말을 기본으로 하고, 소득 반영 후 월초→월말은 별도 비교다. explanation_ledger·asset_comparison의 해당 월·범위를 맞춰 원장과 대조한다. 필요한 값이 없으면 원자료로 계산 가능한 경우만 산식을 밝히며 다른 기준으로 대신하지 않는다.'

def build(stage):
    text = previous_build(stage)
    for old, new in ((OLD_PROTECTION_TEXT, NEW_PROTECTION_TEXT),
                     (OLD_CONSUMPTION_TEXT, NEW_CONSUMPTION_TEXT),
                     (OLD_INFLATION_TEXT, NEW_INFLATION_TEXT),
                     (OLD_FINANCE_TEXT, NEW_FINANCE_TEXT),
                     (OLD_HORIZON_TEXT, NEW_HORIZON_TEXT),
                     (OLD_ACCOUNTING_TEXT, NEW_ACCOUNTING_TEXT),
                     (OLD_ASSET_BASIS_TEXT, NEW_ASSET_BASIS_TEXT)):
        if text.count(old) != 1:
            raise ValueError('Expected one authoritative source paragraph')
        text = text.replace(old, new, 1)
    stage_replacements = {
        'plan': [(OLD_PLAN_COMPARISON, NEW_PLAN_COMPARISON),
                 (OLD_PLAN_REFLECTION, NEW_PLAN_REFLECTION)],
        'decide': [(OLD_CHOICE_COMPARISON, NEW_CHOICE_COMPARISON)],
        'reflect': [(OLD_REFLECTION_FOLLOWUP, NEW_REFLECTION_FOLLOWUP)],
    }
    for old, new in stage_replacements.get(stage, []):
        if text.count(old) != 1:
            raise ValueError('Expected one stage comparison instruction')
        text = text.replace(old, new, 1)
    return text + EMPLOYMENT_HORIZON_RULE
