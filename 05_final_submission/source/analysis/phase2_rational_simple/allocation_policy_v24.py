"""Benchmark choice boundary: nonrent consumption and voluntary deposit transfer.

Current/old rent payments and additional withdrawal are determined by the same
v24 ledger as the LLM. This adapter does not impose total executed consumption.
"""
from copy import deepcopy
from .allocation_v23 import reference_weights, build_action
from .allocation_sensitivity_v23 import protected_first_action


def approved_reference(historical, rent_proxy):
    return reference_weights(historical, rent_proxy, mismatch_policy='zero_other_housing')


def evaluate_choice(evaluator, state, month, reference, *, nonrent_consumption, deposit_delta=0):
    if evaluator.env.contract().get('version') != 'integrated_mandatory_payment_v24':
        raise ValueError('V24_ENVIRONMENT_REQUIRED')
    before = deepcopy(state)
    kw = dict(total_consumption=nonrent_consumption, current_rent=0,
              old_rent_payment=0, reference=reference, deposit_delta=deposit_delta)
    proposed = build_action(**kw)
    evaluation = evaluator.evaluate(state, month, proposed)
    selected = 'proportional'
    if not evaluation['settlement']['valid'] and any(
        v['code']=='CASH_BUDGET' for v in evaluation['settlement']['violations']):
        alternative = protected_first_action(**kw, cap=evaluator.env.caps[month-1])
        alternate_result = evaluator.evaluate(state, month, alternative)
        if alternate_result['settlement']['valid']:
            proposed, evaluation, selected = alternative, alternate_result, 'protected_first'
    result = evaluation['settlement']
    assert before == state
    if result['valid']:
        assert result['calculation']['consumption_total_krw'] == nonrent_consumption + result['calculation']['current_rent_paid_krw']
    return dict(status='VALID' if result['valid'] else 'INVALID_CHOICE',
                requested_action=proposed, executed_action=result.get('action'),
                selected_allocation=selected, evaluation=evaluation)
