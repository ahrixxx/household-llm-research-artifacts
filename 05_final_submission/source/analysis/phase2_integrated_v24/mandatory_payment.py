"""Mandatory payment adapter; only deposits, never ETF holdings, are liquidated.

The model's proposal remains immutable. System-set rent and deposit withdrawals
are explicit in the executed action and a separate attribution record.
"""
from copy import deepcopy
from .contracts import action
from .priority import PROTECTED
from .late_costs import fee_totals

CONTRACT = dict(
    version='mandatory_payment_v24_20261119',
    scope=['direct_pension', 'direct_health', 'scheduled_debt', 'rent', 'arrears', 'late_costs'],
    funding='cash, chosen ETF sale proceeds, chosen withdrawal, then necessary automatic deposit withdrawal',
    protection='actual chosen protected consumption up to existing cap, not a minimum; mandatory funding reserves its cash gap and reports that component',
    rent_priority='nonrent protected choices use cap first; current rent uses remaining protection; direct principal then fees then remaining current rent then old rent',
    allocation='existing proportional direct-principal and fee allocation; old principal first per channel',
    forced_etf_sale=False, new_borrowing=False,
    insufficient_resources='partial payment and carry arrears; continue observation',
    attribution='requested_action is choice; action is execution; automatic withdrawal is not voluntary behavior',
    consumption='actual current rent once; old rent repayment is not current consumption',
    discretionary_overspending='reject proposal; never silently cut discretionary consumption',
    legal_claim=False)


def settle(ledger, opened, observed, requested):
    action(requested)
    original = deepcopy(requested)
    cap = next(e['facts']['priority_cap_krw'] for e in observed['events'] if e['id']=='priority_budget')
    insurance = ledger.insurance_row(observed)
    due = ledger.insurance.rent_claim(ledger.record_id, observed['month'])
    delta = requested['deposit_delta_krw']
    # Do not silently fix malformed/overdrawn proposals while applying a policy.
    if (requested['sell_units'] > opened['etf_units'] or -delta > opened['deposit_krw']
        or requested['housing_payment_krw']['current_rent'] > due
        or requested['housing_payment_krw']['old_rent_arrears'] > opened['rent_arrears_krw']):
        return ledger._settle_requested(opened, observed, requested)
    sold = requested['sell_units'] * observed['etf_price_krw']
    sale_fee = (sold * ledger.rules.sell_fee_bps + 9999)//10000
    voluntary_withdrawal = max(0, -delta)
    cash = opened['cash_krw'] + sold - sale_fee + voluntary_withdrawal
    other_protected = sum(requested['consumption_krw'][k] for k in PROTECTED if k!='housing')
    other_protected += requested['housing_payment_krw']['other_housing']
    protected = min(cap, other_protected)
    protected_cash = protected - min(protected, sum(requested['cbdc_use_krw'][k] for k in PROTECTED))
    principal = sum(opened['arrears_krw'].values()) + insurance['pension_direct_krw'] + insurance['health_direct_krw'] + ledger.debt_for_month(observed['month'])
    fees = sum(fee_totals(opened['arrears_cost_lots']).values())
    obligations = principal + fees + due + opened['rent_arrears_krw']
    # With a mandatory claim, protected living cash is reserved before payment.
    # Funding only the claim could leave avoidable arrears while deposits remain.
    # No mandatory claim: never auto-finance consumption on its own.
    needed = max(0, obligations + protected_cash - cash) if obligations else 0
    forced = min(needed, opened['deposit_krw'] - voluntary_withdrawal)
    available = cash + forced
    effective = deepcopy(requested)
    effective['deposit_delta_krw'] = delta - forced
    rent_protected = min(due, max(0, cap-other_protected), max(0, available-protected_cash))
    effective['housing_payment_krw']['current_rent'] = rent_protected
    effective['housing_payment_krw']['old_rent_arrears'] = 0
    effective['consumption_krw']['housing'] = rent_protected + effective['housing_payment_krw']['other_housing']
    provisional = ledger._settle_requested(opened, observed, effective)
    calc = provisional['calculation']
    remainder = max(0, available - protected_cash - rent_protected
                    - sum(calc['priority']['payments_krw'].values()) - calc['late_cost_cash_krw'])
    extra_rent = min(due-rent_protected, remainder)
    old_rent = min(opened['rent_arrears_krw'], remainder-extra_rent)
    effective['housing_payment_krw']['current_rent'] += extra_rent
    effective['housing_payment_krw']['old_rent_arrears'] = old_rent
    effective['consumption_krw']['housing'] += extra_rent
    out = ledger._settle_requested(opened, observed, effective)
    # Only the approved system-controlled fields may change. In particular,
    # do not make an unaffordable discretionary choice feasible by editing it.
    for field in ('cbdc_use_krw', 'other_cash_spending_krw', 'buy_units', 'sell_units'):
        assert effective[field] == original[field]
    for item in original['consumption_krw']:
        if item != 'housing':
            assert effective['consumption_krw'][item] == original['consumption_krw'][item]
    assert effective['housing_payment_krw']['other_housing'] == original['housing_payment_krw']['other_housing']
    if delta > 0 and forced:
        # A simultaneous voluntary deposit must be reselected, not silently netted.
        out = dict(valid=False, violations=out['violations'] + [dict(
            code='DEPOSIT_REQUEST_CONFLICTS_WITH_MANDATORY_WITHDRAWAL', lhs=delta,
            relation='<=', rhs=0, excess=delta)], calculation=out['calculation'])
    attribution = dict(policy_version=CONTRACT['version'],
        requested_deposit_delta_krw=delta, voluntary_withdrawal_krw=voluntary_withdrawal,
        automatic_deposit_withdrawal_krw=forced,
        protected_living_cash_gap_financed_krw=min(forced, max(0, protected_cash-cash)),
        executed_deposit_delta_krw=effective['deposit_delta_krw'] if out['valid'] else None,
        total_obligations_before_krw=obligations,
        current_rent_requested_krw=original['housing_payment_krw']['current_rent'],
        current_rent_settled_krw=effective['housing_payment_krw']['current_rent'],
        old_rent_requested_krw=original['housing_payment_krw']['old_rent_arrears'],
        old_rent_settled_krw=old_rent, executed=out['valid'],
        automatic_etf_sale_units=0)
    out['requested_action'] = original
    out['mandatory_payment'] = attribution
    out['calculation']['mandatory_payment'] = deepcopy(attribution)
    if out['valid']:
        remaining = (sum(out['closing_state']['arrears_krw'].values())
                     + out['closing_state']['rent_arrears_krw']
                     + sum(fee_totals(out['closing_state']['arrears_cost_lots']).values()))
        assert remaining == obligations - sum(out['calculation']['priority']['payments_krw'].values()) - out['calculation']['late_cost_cash_krw'] - effective['housing_payment_krw']['current_rent'] - old_rent
        assert not remaining or out['closing_state']['deposit_krw'] == 0
    assert requested == original
    return out
