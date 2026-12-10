"""Deterministic input-only summaries and separate factual comprehension probes.

No labels, imputation, CPI inference, forecasts, or external calls. Original
household fields, examples, and literature remain intact in enhanced requests.
"""
from copy import deepcopy
import json
import math

from phase1_rag_v1 import ITEMS

GUIDE = '''input_summary는 target_household에 이미 있는 정보의 코드 생성 요약이다.
새 관측이나 예측이 아니며, 원자료의 연도·단위·확인 상태와 함께 읽어라.
소득 증감은 기준연도 대비 명목 연간 가구소득 차이다. 물가조정된 변화가 아니다.
과거 소비가 0인 항목 목록은 미래 지출을 고정하지 않는다.
미확인은 0이 아니다. 급여와 개인소득을 가구소득에 다시 더하지 말라.'''


def finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def history(x):
    return [x['past_2022']] if 'past_2022' in x else x['past_observations']


def incomes(x):
    return [x['realized_2023_income']] if 'past_2022' in x else x['supplied_realized_household_income']


def household(x):
    return x['household_at_2022_interview'] if 'past_2022' in x else x['household_before_event']


def direction(amount, anchor):
    if not finite(amount) or not finite(anchor):
        return 'unknown'
    return 'increase' if amount > anchor else 'decrease' if amount < anchor else 'unchanged'


def facts(x):
    past = history(x)
    anchor = past[-1]['income']
    h = household(x)
    years = [x['target_year']] if 'past_2022' in x else x['target_years']
    if [r['reference_year'] for r in incomes(x)] != years:
        raise ValueError('Target income/year order mismatch')
    missing = []
    for member in h['members']:
        for rec in member['personal_earnings']['annual_after_tax_labor_income']:
            if rec['amount_krw'] is None:
                missing.append(dict(member_index=member['member_index'], reference_year=rec['reference_year'],
                                    status=rec['status'], missing_reason=rec['missing_reason']))
    path = x.get('supplied_realized_jobloss_path')
    return dict(
        target_years=years,
        output_unit=x['output_unit'],
        household_income_unit=anchor['unit'],
        income_anchor_year=anchor['reference_year'],
        target_income_direction_vs_anchor=[direction(r['total_krw'], anchor['total_krw']) for r in incomes(x)],
        past_zero_items=[dict(reference_year=r['consumption']['reference_year'],
                              items=[i for i in ITEMS if r['consumption']['items'][i] == 0]) for r in past],
        jobloss_member_index=None if path is None else path['person_member_index'],
        reemployment_status=None if path is None else path['employment_path']['status'],
        benefit_status=None if path is None else path['unemployment_insurance']['status'],
        missing_personal_annual_income=missing,
    )


def summary(x):
    f = facts(x)
    anchor = history(x)[-1]['income']
    records = []
    for r in incomes(x):
        amount, base = r['total_krw'], anchor['total_krw']
        records.append(dict(reference_year=r['reference_year'], total_annual_krw=amount,
                            change_vs_anchor_annual_krw=amount-base if finite(amount) and finite(base) else None,
                            direction=direction(amount, base)))
    out = dict(provenance='derived_only_from_target_household_no_new_observations',
               **f, income_anchor_annual_krw=anchor['total_krw'], target_income=records)
    path = x.get('supplied_realized_jobloss_path')
    if path is not None:
        out['observed_event'] = {k: deepcopy(path[k]) for k in
                                 ('event_year', 'person_member_index', 'termination_date')}
        out['first_reemployment'] = deepcopy(path['employment_path']['first_reemployment'])
        out['benefit_details'] = deepcopy(path['unemployment_insurance'])
    return out


def enhanced_messages(messages):
    result = deepcopy(messages)
    payload = json.loads(result[1]['content'])
    result[0]['content'] += '\n\n' + GUIDE
    result[1]['content'] = json.dumps(dict(input_summary=summary(payload['target_household']), **payload),
                                      ensure_ascii=False, allow_nan=False)
    return result


def probe_messages(x):
    specification = {
        'target_years': '目標연도 정수 배열',
        'output_unit': '입력 output_unit 문자열 그대로',
        'household_income_unit': '가구소득 unit 문자열 그대로',
        'income_anchor_year': '가장 최근 과거 가구소득 reference_year',
        'target_income_direction_vs_anchor': '각 목표연도 명목 가구 총소득을 기준연도와 비교: increase/decrease/unchanged/unknown 배열',
        'past_zero_items': '각 과거연도 {reference_year, items: 정확히 0원인 항목 키 배열}, 입력순서',
        'jobloss_member_index': '실직자 person_member_index, 실직 과제가 아니면 null',
        'reemployment_status': 'employment_path.status 그대로, 실직 과제가 아니면 null',
        'benefit_status': 'unemployment_insurance.status 그대로, 실직 과제가 아니면 null',
        'missing_personal_annual_income': 'amount_krw가 null인 연간 개인소득만 {member_index, reference_year, status, missing_reason} 배열, 원자료 순서',
    }
    return [dict(role='system', content='소비를 예측하지 말고 입력 사실만 확인하라. '+
                 '미확인을 0이나 무취업으로 바꾸지 말라. 다음 키의 JSON 객체만 반환하라. '+
                 '판단 이유나 사고과정은 출력하지 말라.\n'+json.dumps(specification, ensure_ascii=False)),
            dict(role='user', content=json.dumps(dict(target_household=x), ensure_ascii=False))]


def score_probe(text, expected):
    import phase1_llm_v1 as old
    try:
        actual = json.loads(text, object_pairs_hook=old._pairs)
        if not isinstance(actual, dict) or set(actual) != set(expected):
            raise ValueError('Exact fact keys required')
    except (ValueError, TypeError):
        return dict(schema_valid=False, fields_correct={k: False for k in expected})
    # Strict JSON equivalence prevents true from matching integer 1.
    canonical = lambda v: json.dumps(v, sort_keys=True, ensure_ascii=False, allow_nan=False)
    try:
        correct = {k: canonical(actual[k]) == canonical(v) for k, v in expected.items()}
    except ValueError:
        return dict(schema_valid=False, fields_correct={k: False for k in expected})
    return dict(schema_valid=True, fields_correct=correct)
