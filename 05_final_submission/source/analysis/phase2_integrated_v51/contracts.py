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
        exact(value, {'supersedes', 'reason', 'claims', 'schedule', 'alternative_action'})
        if value['supersedes'] is not None:
            string(value['supersedes'])
        string(value['reason'])
        action(value['alternative_action'])
        evidence(value['claims'])
        expected = [str(m) for m in range(month, horizon_end + 1)]
        exact(value['schedule'], expected)
        for target in value['schedule'].values():
            action(target)
    elif stage == 'decide':
        exact(value, {'plan_id', 'action', 'explanation', 'action_claims', 'deviation_reason', 'environment_understanding','household_understanding','asset_payment_reason','contract_understanding','cashflow_check'})
        string(value['plan_id'])
        string(value['asset_payment_reason'])
        exact(value['cashflow_check'], {'reference_month','net_cash_income_krw','current_cash_outflow_krw','balance_before_saving_krw'})
        for k,v in value['cashflow_check'].items():
            if type(v) is not int:raise ValueError('cashflow_check requires integer KRW/month')
        if not 1<=value['cashflow_check']['reference_month']<=24:raise ValueError('cashflow reference month outside observation')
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


from .prompts import COMMON_PROMPT, STAGE_PROMPTS

def output_contract(stage, month, horizon_end):
    claim = {'source_id': 'state/m001_open', 'path': '/cash_krw', 'value': 0}
    if stage in ('plan', 'revise_plan'):
        return dict(supersedes='previous plan ID or null', reason='유지/변경 이유', claims=[claim], alternative_action=zero_action(),
                    schedule={str(m): zero_action() for m in range(month, horizon_end + 1)})
    if stage == 'decide':
        from .comprehension import answer_template
        return dict(cashflow_check=dict(reference_month=month,net_cash_income_krw=0,current_cash_outflow_krw=0,balance_before_saving_krw=0),contract_understanding=answer_template(),plan_id='saved plan ID', action=zero_action(),
                    explanation={'text': '선택 근거', 'claims': [claim]},
                    action_claims=[{'path': '/buy_units', 'value': 0}],
                    deviation_reason='계획 이탈 이유 또는 null',
                    environment_understanding=dict.fromkeys(UNDERSTANDING_FIELDS, None),
                    household_understanding=dict(target_member='provided member label',adults=0,minors=0,past_consumption_year=2022,jobloss_start='2023-01',no_reemployment_months=24) if month==1 else None,asset_payment_reason='소비·납부 후 여유 또는 부족 자금의 보유·입금·투자·인출 선택 근거')
    return dict(text='분기의 경제 경험에 대한 해석', claims=[claim],
                lessons=['근거를 구별한 해석'], next_plan_considerations=['다음 달 계획 고려사항'])

