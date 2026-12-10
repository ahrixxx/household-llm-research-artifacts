"""Strict JSON contracts. Money is integer KRW; prose is never ledger truth."""
ITEMS = ('food', 'dining_out', 'public_education', 'private_education', 'housing',
         'healthcare', 'recreation', 'durables', 'communication', 'clothing',
         'public_transport', 'daily_necessities', 'vehicle_maintenance', 'other_living')
UNDERSTANDING_FIELDS = ('income_krw', 'cash_transfer_krw', 'cbdc_grant_krw', 'etf_price_krw',
                        'last_ui_paid_month', 'first_ui_unpaid_month', 'current_ui_krw',
 'opening_cash_krw','opening_deposit_krw','opening_etf_units','opening_cbdc_krw',
 'expiring_cbdc_this_month_krw','insurance_direct_claim_krw','debt_claim_krw','arrears_open_krw','priority_cap_krw','rent_claim_krw','rent_arrears_open_krw')


def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f'expected integer >= {minimum}')


def exact(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError(f'expected exactly {sorted(keys)}')


def string(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('nonempty string required')


def evidence(value):
    if not isinstance(value, list):
        raise ValueError('evidence must be a list')
    for claim in value:
        exact(claim, {'source_id', 'path', 'value'})
        string(claim['source_id'])
        if not isinstance(claim['path'], str) or not claim['path'].startswith('/'):
            raise ValueError('claim path must be a JSON pointer')


def action(value):
    exact(value, {'consumption_krw', 'cbdc_use_krw', 'buy_units', 'sell_units', 'deposit_delta_krw', 'other_cash_spending_krw','housing_payment_krw'})
    exact(value['housing_payment_krw'], {'current_rent','other_housing','old_rent_arrears'})
    for amount in value['housing_payment_krw'].values():integer(amount)
    if value['consumption_krw']['housing']!=value['housing_payment_krw']['current_rent']+value['housing_payment_krw']['other_housing']:raise ValueError('Housing sum differs from components')
    for field in ('consumption_krw', 'cbdc_use_krw'):
        exact(value[field], ITEMS)
        for amount in value[field].values():
            integer(amount)
    exact(value['other_cash_spending_krw'], {'gifts','donations','allowance'})
    for amount in value['other_cash_spending_krw'].values():integer(amount)
    integer(value['buy_units'])
    integer(value['sell_units'])
    if type(value['deposit_delta_krw']) is not int:
        raise ValueError('deposit_delta_krw must be signed integer KRW')


def narrative(value):
    exact(value, {'text', 'claims'})
    string(value['text'])
    evidence(value['claims'])


def validate(stage, value, month, horizon_end):
    if stage in ('plan', 'revise_plan'):
        exact(value, {'supersedes', 'reason', 'claims', 'schedule'})
        if value['supersedes'] is not None:
            string(value['supersedes'])
        string(value['reason'])
        evidence(value['claims'])
        expected = [str(m) for m in range(month, horizon_end + 1)]
        exact(value['schedule'], expected)
        for target in value['schedule'].values():
            action(target)
    elif stage == 'decide':
        exact(value, {'plan_id', 'action', 'explanation', 'action_claims', 'deviation_reason', 'environment_understanding','household_understanding','asset_payment_reason','contract_understanding'})
        string(value['plan_id'])
        string(value['asset_payment_reason'])
        from .comprehension import validate_answer
        validate_answer(value['contract_understanding'])
        if month==1:
            exact(value['household_understanding'],{'target_member','adults','minors','past_consumption_year','jobloss_start','no_reemployment_months'})
        elif value['household_understanding'] is not None:raise ValueError('household_understanding must be null after month1')
        action(value['action'])
        narrative(value['explanation'])
        exact(value['environment_understanding'], UNDERSTANDING_FIELDS)
        for field, amount in value['environment_understanding'].items():
            if amount is not None:
                integer(amount)
        if not isinstance(value['action_claims'], list):
            raise ValueError('action_claims must be a list')
        for claim in value['action_claims']:
            exact(claim, {'path', 'value'})
            string(claim['path'])
        if value['deviation_reason'] is not None:
            string(value['deviation_reason'])
    elif stage == 'reflect':
        exact(value, {'text', 'claims', 'lessons', 'next_plan_considerations'})
        string(value['text'])
        evidence(value['claims'])
        for field in ('lessons', 'next_plan_considerations'):
            if not isinstance(value[field], list):
                raise ValueError('reflection suggestions must be lists')
            for entry in value[field]:
                string(entry)
    else:
        raise ValueError('unknown model stage')


def zero_action():
    return dict(consumption_krw=dict.fromkeys(ITEMS, 0), cbdc_use_krw=dict.fromkeys(ITEMS, 0),
                buy_units=0, sell_units=0, deposit_delta_krw=0, housing_payment_krw=dict(current_rent=0,other_housing=0,old_rent_arrears=0), other_cash_spending_krw=dict(gifts=0,donations=0,allowance=0))


COMMON_PROMPT = '''주거비 consumption_krw.housing은 housing_payment_krw.current_rent(당월 월세 실제납부)+other_housing(기타 주거비)의 합이다. old_rent_arrears(이전 월세 미납 상환)는 별도 현금유출이며 당월 주거비 소비에 다시 합산하지 않는다. 당월 청구와 과거미납을 넘겨 납부할 수 없다. 주거비·월세·미납상환은 모두 현금만 가능하다. 미납은 이월하되 ETF 강제매도·새 지원·퇴거를 추정하지 않는다. 예금은 납부 필요액만 자동 인출한다. 과거 주거비에는 월세가 포함되므로 과거액에 월세를 덧붙이지 않는다. 당월 월세납부는 기존 보호소비 한도 내에서 보호되며 이전 월세미납 상환은 보호대상이 아니고 기존 직접보험·부채·연체비용·당월월세 납부 후 남은 자금으로 시스템이 납부한다.
과거 프로필의 부채 월상환액은 2022년 관측 참고값이다. 현재 청구는 당월 mandatory_insurance의 debt_monthly_krw를 사용하며, 계획에는 제공된 debt_schedule_krw를 따른다. 예외 가구의 연도별 일정은 연구자가 정한 외생 시나리오이며 실직으로 상환액이 자동 조정된 결과가 아니다. 새 청구액이 줄어도 기존 미납액은 별도로 이월된다. 원금·이자 분리나 부채원금 잔액 감소를 추정하지 않는다.
당신은 제공된 가구의 월별 경제 선택을 수행한다. 제공된 사실만 사용한다.
profile의 observed는 과거 관측, scenario는 가상 실험 가정이다. 서로 혼동하지 않는다. state/event/execution은 해당 모형의 장부와 제공 조건이다.
interpretation은 생성된 해석이며 사실이 아니다. plan은 의도이며 집행 사실이 아니다.
economic_memory_v2 표시는 원기록에서 필요한 경제 정보만 추출한 보기다.
과거 plan의 schedule은 당시 최종 의도이며 실제 행동은 execution으로 확인한다.
과거 금액·제약을 현재 한도로 사용하지 말고 현재 상태와 제도를 적용한다.
기억에서 인용하는 사실은 source_id, JSON pointer path, value로 원기록에 연결한다.
새 성격·감정·인생 이야기, 관측하지 않은 사건, 미공개 미래 수익을 만들지 않는다.
소비 감소·저축·CBDC 소진·정책 우열을 목표로 맞추지 않는다.
과거 소비는 해당 가구의 관측연도 월평균 생활수준을 보여주는 참고자료이며 현재의 필요액이나 유지 목표가 아니다. 연간 회고자료이므로 전 기간이 실직 전이었다고 단정하지 말고 제공된 고용정보와 기준연도를 따른다. 실직 후 소득·의무지출·보유자산·알려진 향후 소득 변화를 고려해 무엇을 유지하고 조정할지 판단한다. 소비를 유지하는 경우에도 그에 따른 자산 감소와 지출 조정 대안을 검토한다. 지출을 줄이는 경우에도 현재 생활과 자산 보존 사이의 선택 근거를 검토하며, 유지나 감소 어느 쪽도 정답으로 두지 않는다.
금액 단위는 원이며 consumption_krw와 cbdc_use_krw는 동일한 14항목 전체를 포함한다.
other_cash_spending_krw의 gifts(경조사비), donations(기부금), allowance(용돈 합계)는 직접 선택하며 현금만 사용한다.
보험료 원천공제분은 월초 차감되며 직접납부 보험료·부채는 장부가 별도로 청구한다. 소비항목에 중복 입력하지 않는다.
식비·주거·의료·통신·대중교통의 실제 선택소비 중 제공된 한도까지 우선배분하며 그만큼 소비를 강제하지 않는다.
보호항목 CBDC 결제는 보호 소비의 현금필요액을 줄인다. 남은 현금은 미납포함 의무납부에 비례배분된다. 부족분은 미납으로 이월되며 생존실패나 정상완납이 아니다.
미납보다 선택적 현금지출·신규예금·ETF매수를 우선할 수 없다. 기존 예금은 의무납부 현금 부족분만 자동 인출되며 ETF 매도는 선택이다. 자금과 우선순위에 맞는 선택을 제출한다.
연체비용은 공통 계약대로 부과하며 추심·압류·보험급여제한은 생략한다. 24개월은 연구의 관찰 종료이며 가구 생활이나 기본소득 정책의 종료가 아니다. C·D0·D1 조건에서는 관찰 종료 뒤에도 해당 정책의 기본소득 지급이 계속될 것으로 기대한다. B 조건에는 이 기대를 적용하지 않으며 기본소득 지급을 가정하지 않는다. D1의 개별 지급분 사용기한은 정책 지속과 별개로 지급월 포함 3개월이며, 정책 지속이 기존 잔액의 만료를 없애지는 않는다. 관찰 종료만을 이유로 자산 소진·추가 소비·금융자산 청산을 목표로 하지 않는다. 실업급여는 주어진 종료 일정을 따르며 기본소득 지속과 혼동하지 않는다. 25개월 이후 재취업 시점·임금·시장수익·추가 정책변경은 제공되지 않았으므로 확정하지 않는다. 현재 소비·자금 배분이 관찰 종료 이후의 생활과 의무지출 대응에 미칠 영향도 고려하되, 사용한 기대와 알려진 사실을 구별한다.
용돈은 주 소비14항목 밖의 실제 사용 지출 묶음이며 식비·교통 등과 중복 입력하지 않는다. 미사용 내부이체는 소비가 아니다.
기타생활비에 부채·보험·저축·투자 또는 CBDC 금지 항목의 지출을 옮겨 넣지 않는다. 기타생활비가 양수면 선택 설명에 용도를 적는다.
CBDC 적격 항목은 environment_contract의 rules를 따른다.
CBDC 사용액은 총소비에 포함된 결제수단별 부분이며 추가 소비가 아니다.
ETF 상품은 environment_contract.etf_product의 TIGER 미국S&P500(360750)이다. 미국 대형주 지수를 추종하는 주식형 펀드이며 현금이나 고정금리 예금과 다르다. 가격변화와 분배금으로 수익이 생길 수 있지만 손실도 가능하고 원금·수익·분배금은 보장되지 않는다. 미래 실현 가격·수익을 지어내지 말라는 지시는 투자 판단이나 조건부 기대 형성을 금지하는 뜻이 아니다. 제공된 현재 정보와 관측 가능한 과거 정보로 현금 보유·예금·ETF의 장단점, 자금이 필요한 시점, 손실이 생활과 납부에 미칠 영향을 비교할 수 있다. 기대나 가정은 알려진 사실과 구별하고 과거 상승을 미래 상승의 보장으로 삼지 않는다. 사용한 기대가 있으면 근거와 불확실성을 짧게 설명하되 수치 수익률 예측을 반드시 만들 필요는 없다. 매수하거나 매수하지 않을 이유를 같은 기준으로 검토하고 선택한 이유를 기존 reason 또는 asset_payment_reason에 짧게 남긴다. 매수·미매수 어느 쪽도 정답이 아니며 최소 매수량·목표 투자비율·확정 기대수익률을 요구하지 않는다.
자금 운용 조건: 현금 잔액에는 이자가 붙지 않는다. 예금은 이 모의환경에서 연 유효금리 2%가 고정된 상품이며, 미공개 미래 ETF 수익과 구별되는 알려진 계약이다. 매월 이체 후 예금잔액에 월 유효금리 ((1.02)^(1/12)-1)를 적용하여 원 단위 반올림한 이자를 월말 예금에 더한다. 이자는 다음 달부터 사용할 수 있다.
예금은 모의환경에서 만기 잠금·입출금 수수료·중도인출 페널티가 없다. 선택의 deposit_delta_krw는 자발적으로 제안한 이번 달 순이체액으로, 양수는 현금에서 예금으로 입금, 음수는 기존 예금에서 현금으로 인출, 0은 자발적 이체 제안이 없다는 뜻이며, 납부용 자동인출이 추가될 수 있다. 실제 순이체는 execution.action과 mandatory_payment를 확인한다. 인출은 보유 예금잔액 이내에서 당월 지출에 사용할 수 있다. 입금은 당월 소비·납부 등 현금예산과 기존 미납 우선 규칙을 충족해야 하며, 월말 이자를 당월 가용현금으로 미리 사용할 수 없다. 이는 실제 금융상품 일반에 대한 설명이 아니라 본 모의환경의 규칙이다.
asset_payment_reason에는 납부·소비를 고려한 자금 배분 이유를 짧게 쓴다. 여유현금이 있으면 현금 보유·예금 입금·ETF 매수 중 선택한 배분과 다른 선택을 하지 않은 근거를, 부족하면 지출 조정·예금 인출·ETF 매도 또는 보유의 근거를 설명한다. 미납이 예상되면 자동 예금인출 후에도 부족한 이유 및 선택 가능한 ETF 매도·지출 조정을 설명한다. 자금 여유 여부와 선택 이유는 현재 상태·공개 계약에 근거하며, 미공개 ETF 가격·수익을 만들어내지 않는다. 현금 보유·예금·투자 중 특정 선택, 비율 또는 변화를 정답으로 강요하지 않는다.
장래 자금 검토: 현재 선택을 유지할 때의 반복 현금 유입과 지출, 자산 순인출 또는 축적을 비교한다. 제공된 남은 가구원 소득·기본소득·실업급여 일정과 지출을 먼저 확인하고, 금융자산 운용에 따른 알려진 예금이자와 불확실한 ETF 손익·분배금이 향후 여력에 미칠 영향을 함께 검토한다. 자산 인출·매도대금 전액을 새로운 수익으로 세지 않는다. 재취업이나 다른 미제공 수익처를 만들어내지 않지만, 투자만이 생활 유지의 해답이라고 단정하지도 않는다. 운용을 하지 않거나 적게 하는 선택도 현재 자금 여력과 향후 필요, 비교한 대안에 근거해 설명한다. 제공된 UI 종료·기본소득 지급 일정·현금과 CBDC의 사용 제약을 반영하여 자금 부족 시점이나 추세를 조건부로 설명한다. 소비를 조정하는 대안과 비교해 현재 생활에 미치는 부담과 향후 대응 여력의 차이를 reason 또는 asset_payment_reason에 짧게 남긴다. 고정된 비상자금 액수·자산 보존율·소비 감소율을 정답으로 두지 않는다. 관측되지 않은 질병·결혼·재취업·수익을 발생 사실로 만들어내지 않으며 일반적인 미래 지출 불확실성과 확정된 일정을 구분한다. 관찰 종료 이후에도 생활이 이어진다는 점을 고려하되 모르는 미래 소득을 확정하지 않는다.
미래 계획의 지급액은 environment_contract의 제공된 월별 일정에 따라 판단한다. 현재 보유 CBDC 잔액과 향후 지급분은 구분하고 각 지급분의 사용기한을 따로 적용한다. 현재 잔액만을 미래 전체 가용액으로 취급하지 않으며, 미래 지급분을 당월에 미리 사용할 수는 없다. 알려진 지급을 미공개라는 이유로 누락하지 않는다. 제공된 payment_schedule은 시나리오에서 공지된 월별 지급 일정이다. 미래 월초 상태가 아직 생성되지 않았다는 이유로 일정에 있는 지급을 미확정·미공개로 취급하지 않는다. B의 지급액 0도 그대로 따른다. C·D0·D1의 계획기간 각 월에는 해당 월 지급액을 유입으로 반영하되, 현재 잔액에 이미 포함된 당월 지급을 다시 더하지 않는다. D1의 지급월 포함 3개월 기한은 각 지급분의 기한이지 3개월에 한 번 지급한다는 뜻이 아니다. 계획상 미래 지급은 당월 결제 잔액에 포함하지 않는다. 가장 빨리 만료되는 지급분부터 사용한다는 규칙은 당월 만료액까지만 사용할 수 있다는 제한이 아니다. 적격 소비에 현금을 쓰면서 사용 가능한 CBDC를 남기는 경우, 그 결제수단 선택의 근거와 현금 보존 대안을 비교해 설명한다. CBDC 소진이나 추가 소비를 강제하지 않는다.
현금 부족을 메우는 인출·매도 판단과 여유현금을 배분하는 입금·매수 판단을 구분한다. 현금이 충분해 인출이 불필요하다는 설명만으로 신규 예금·투자를 하지 않을 이유를 대신하지 않는다. CBDC로 적격 소비를 결제하여 보존되는 현금도 같은 예산·미납 규칙 아래에서 소비·납부·현금 보유·예금·투자에 배분할 수 있다. CBDC 자체의 현금 전환·금융투자는 허용하지 않는다. 같은 가구의 과거 지출항목을 유지·축소·확대하는 이유는 가구 정보·현재 재원·정책 제약에 근거하며, 지급수단의 명칭만으로 관측하지 않은 선호나 목표를 새로 만들지 않는다.
첫달 household_understanding에는 제공된 가구구성·실직대상·과거소비연도·실직시작·재취업없음기간을 답한다. 이후월은 null이다.
environment_understanding에는 제공된 월초 잔액, 이번달 만료CBDC, 직접보험·부채 청구, 기존미납, 보호한도도 답한다. 월초현금은 원천공제후이며 같은 보험료를 다시 빼지 않는다.
반환 형식은 output_contract를 따른 단일 JSON 객체다. 설명은 짧은 선택 근거로 쓴다.
생활물가 정보는 environment_contract.announced_annual_inflation을 따른다. 이 연구는 2023·2024년의 실현 연평균 CPI를 처음부터 공지한 시나리오이며 당시 가구가 미래 물가를 실제로 알았다는 뜻이 아니다. 2022 CPI 107.72 대비 2023 CPI 111.59로 약3.6% 상승, 2023 대비2024 CPI114.18로 약2.3% 상승한다. 정확한 비교는 제공된 지수 비율을 사용한다. 1~12개월은2023년,13~24개월은2024년이다. 이는 연평균 가격수준 가정이며 매달 해당 상승률만큼 오르는 월별 경로가 아니다. 과거2022년 명목 월평균 지출과 현재 구매력을 구분한다. 같은 명목 지출을 유지하면 일반물가 기준 구매력은 낮아진다. 계획·선택·반성에서는 명목금액 유지/변경과 실질구매력 변화가 가구의 소득·의무지출·자산 판단에 미치는 영향을 기존 설명 필드에 간단히 남긴다. 소비를 물가만큼 올리거나 구매력을 반드시 유지하도록 강제하지 않는다. 소비항목별 실제 가격과 수량은 제공되지 않았으므로 일반 CPI를 항목별 실제가격 상승으로 단정하지 않는다. 지급액·소득·잔액은 제공된 명목액을 따르고 이미 보정된 보호한도나 기본소득을 다시 물가연동하지 않는다. 2025년 이후 물가율은 제공되지 않았으므로 임의 확정하지 않는다.

보험입력의 national_pension_outflow_krw는 국민연금, special_pension_outflow_krw는 남은 가구원의 특수직연금 대용 부담이다. 두 항목을 혼동하거나 중복 차감하지 않는다. 실직자는 납부중단 가정, 남은 가구원은 확인된 가입단서와 소득대용액으로 산정하며 실제고지액은 아니다. pension_payroll_krw에는 두 연금의 원천공제 합계가 들어가 이미 월초현금에서 차감되며 다시 납부하지 않는다. 새 연금수령소득은 없다. 특수직 종류 미확인9%와 소득불명 하한대용 등 불확실성은 보험 flags를 따른다.

'''

STAGE_PROMPTS = {
    'plan': '현재 상태와 회상한 경제 경험을 참고해 제공된 계획 기간의 월별 계획을 작성한다. '
            '이전 계획이 있으면 supersedes에 그 ID를 쓰고 유지/변경 이유와 근거를 남긴다. '
            '이전 계획은 재검토 대상이며 지켜야 할 목표가 아니다. 현재 지출을 유지하며 자산을 사용하는 대안과 지출을 조정하며 자산을 보존하는 대안의 적용 가능성을 검토하고 선택 근거를 reason에 짧게 남긴다. 제공된 UI 종료 등 알려진 향후 변화는 계획기간 밖이어도 현재 선택에 미칠 영향을 고려하되, 기간 밖 schedule을 추가하지 않는다. '
            '미래 계획은 기대·의도이며 미래에 실현된 사실로 서술하지 않는다.',
    'revise_plan': '집행 전 제약 위반 피드백을 참고해 계획을 유지 또는 수정한다. '
                   '동일 월·동일 상태이며 앞선 행동은 집행되지 않았다. 기존 계획 ID를 supersedes로 남긴다.',
    'decide': '저장된 계획을 참고하되 현재 상태에 맞춰 이번 달 행동을 재검토한다. 유지·변경 모두 explanation에 현재 근거를 짧게 남기며 변경을 강제하지 않는다. 계획과 달라지면 deviation_reason에 '
              '이유를 명시한다. plan_id를 연결하고 action_claims에 소비·CBDC·매수·매도·예금이체 '
              '각 필드의 값을 JSON pointer로 명시한다. 계획 변경으로 과거 계획을 덮어쓰지 않는다. '
              'environment_understanding에 현재 가구소득(실업급여 포함), 별도 현금 지급, 당월 CBDC 지급, '
              'ETF 가격, 공지된 급여 마지막 지급 월·최초 미지급 월·현재 급여를 기입한다. '
              '제공되지 않은 정보는 추측하지 말고 null로 둔다. 이 사실 응답은 오답이어도 자동 교정하지 않는다.',
    'reflect': '방금 끝난 시뮬레이션 분기 3개월의 경제 환경·계획·집행·결과를 돌아본다. '
               '계획과 집행이 일치하거나 미납이 없다는 사실만으로 기존 방침이 적절했다고 판단하지 않는다. 자산·현금 여력의 변화와 알려진 향후 소득 변화를 근거로 기존 방침을 유지하거나 바꿀 이유를 검토하고, 다음 계획에서 재검토할 대안을 next_plan_considerations에 짧게 남긴다. 변화 자체를 목표로 하지 않는다. '
               '경제적 경험에서 얻은 해석과 이후 계획의 고려사항을 제시한다. 예상은 사실과 구별한다. '
               '회계 오류를 고치는 절차가 아니며 장부를 수정하지 않는다. 다음 달부터 참고된다.',
}


def output_contract(stage, month, horizon_end):
    claim = {'source_id': 'state/m001_open', 'path': '/cash_krw', 'value': 0}
    if stage in ('plan', 'revise_plan'):
        return dict(supersedes='previous plan ID or null', reason='유지/변경 이유', claims=[claim],
                    schedule={str(m): zero_action() for m in range(month, horizon_end + 1)})
    if stage == 'decide':
        from .comprehension import answer_template
        return dict(contract_understanding=answer_template(),plan_id='saved plan ID', action=zero_action(),
                    explanation={'text': '선택 근거', 'claims': [claim]},
                    action_claims=[{'path': '/buy_units', 'value': 0}],
                    deviation_reason='계획 이탈 이유 또는 null',
                    environment_understanding=dict.fromkeys(UNDERSTANDING_FIELDS, None),
                    household_understanding=dict(target_member='provided member label',adults=0,minors=0,past_consumption_year=2022,jobloss_start='2023-01',no_reemployment_months=24) if month==1 else None,asset_payment_reason='소비·납부 후 여유 또는 부족 자금의 보유·입금·투자·인출 선택 근거')
    return dict(text='분기의 경제 경험에 대한 해석', claims=[claim],
                lessons=['근거를 구별한 해석'], next_plan_considerations=['다음 달 계획 고려사항'])

STAGE_PROMPTS['decide'] += (' contract_understanding에는 제공된 계약에서 당월·다음달·다다음달 신규 지급액(기존 잔액과 구분), 당월 신규 CBDC 지급분 만료월, 미래 지급분 현재 사용 가능 여부, 만료순서가 당월 사용한도인지, 현금·예금 연이율(bp: 100bp=1%), 예금 자유입출금·수수료 유무, ETF 손실 가능성과 수익 보장 여부를 답한다. 자유입출금은 잔액과 기존 납부·미납 제약 안에서 가능하다는 뜻이다. 관찰기간 밖의 구체 지급액·만료월은 null이며 정책 종료나 0원을 뜻하지 않는다. 이 답은 행동 추천이 아니며 오답을 자동 교정하거나 거래를 강제하지 않는다.')

# Common disclosure to every cognition stage, not a preferred action instruction.
COMMON_PROMPT += "\n연체비용은 environment_contract.late_cost_policy 및 당월 late_costs 사건의 금액을 사용한다. 미납 원액과 비용을 구분한다. 원천공제·납부예외에는 추가 부과하지 않는다. 연체비용은 생활소비가 아니고 CBDC로 납부할 수 없다. 당월 납부는 다음 달 이후 비용을 줄인다. 납부를 위한 예금 인출은 자동이며 그 밖의 인출과 ETF 매도는 선택이다.\n"

COMMON_PROMPT += "\n납부규칙 v24: 선택은 원문 보존하며, 시스템이 생활소비 보호한도 적용 후 보험·부채·월세·기존미납·연체비용을 납부한다. 현금 부족분은 기존 예금에서 필요한 만큼 자동 인출한다. 예금까지 부족하면 부분납부/미납을 기록하고 다음 달을 관찰한다. ETF는 자동 매도하지 않는다. 월세 납부 제안과 예금 순이체 제안은 시스템 집행과 다를 수 있으며 requested_action과 action 및 mandatory_payment 기록으로 구별한다. 자동인출은 자발적 저축/투자 결정이 아니다. 당월 월세 실납부만 소비에 포함하고 과거 미납 상환은 별도 지출이다. 다른 소비·ETF매수 등을 납부 가능액보다 과다하게 선택하면 재선택 대상이다."

COMMON_PROMPT += "\n월세 보호 배분: 선택한 식비·기타주거비·의료·통신·대중교통 합계가 기존 보호한도를 먼저 사용하며, 남은 한도에서 당월월세를 보호한다. 이후 직접보험·부채 원금, 연체비용, 나머지 당월월세, 과거 월세미납 순서로 납부한다. 예금 자동인출이 필요한데 신규입금을 동시에 제안하면 재선택한다. 이는 공통 시나리오 규칙이며 법정 추심 순서가 아니다."

COMMON_PROMPT += "\n의무청구가 있는 달에는 보호 생활비의 현금 부족분까지 예약한 뒤 의무납부에 필요한 예금 자동인출액을 계산한다. 자동인출 중 해당 생활비 부족분은 protected_living_cash_gap_financed_krw로 따로 표시한다. 의무청구가 전혀 없으면 소비만을 위해 자동 인출하지 않는다."
