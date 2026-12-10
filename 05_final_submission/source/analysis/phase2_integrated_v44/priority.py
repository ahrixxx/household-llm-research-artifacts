"""Deterministic priority settlement; not legal collection or subsistence rules."""
from .contracts import integer, exact

PROTECTED = ('food', 'housing', 'healthcare', 'communication', 'public_transport')
CLAIMS = ('pension', 'health', 'debt')


def allocate(amount, claims):
    """Proportional integer allocation; ties use fixed claim names, no lost KRW."""
    integer(amount)
    exact(claims, set(CLAIMS))
    for value in claims.values():
        integer(value)
    total = sum(claims.values())
    if amount > total:
        raise ValueError('Payment exceeds claims')
    if not total:
        return {k: 0 for k in CLAIMS}
    paid = {k: amount * claims[k] // total for k in CLAIMS}
    order = sorted(CLAIMS, key=lambda k: (-(amount * claims[k] % total), k))
    for k in order[:amount - sum(paid.values())]:
        paid[k] += 1
    assert sum(paid.values()) == amount and all(paid[k] <= claims[k] for k in CLAIMS)
    return paid


def settle_priority(choice, cap, cash_before_saving, old, new):
    """Consumption is untouched; caller rejects an unaffordable choice."""
    integer(cap)
    for claims in (old, new):
        exact(claims, set(CLAIMS))
        for amount in claims.values():
            integer(amount)
    selected = sum(choice['consumption_krw'][k] for k in PROTECTED)
    protected = min(cap, selected)
    # Eligible CBDC pays the protected bundle first, so it cannot shield cash
    # twice. Nonprotected eligible CBDC cannot pay insurance/debt.
    protected_cbdc = min(protected, sum(choice['cbdc_use_krw'][k] for k in PROTECTED))
    protected_cash = protected - protected_cbdc
    claims = {k: old[k] + new[k] for k in CLAIMS}
    available = max(0, cash_before_saving - protected_cash)
    paid = allocate(min(available, sum(claims.values())), claims)
    old_paid = {k: min(old[k], paid[k]) for k in CLAIMS}
    current_paid = {k: paid[k] - old_paid[k] for k in CLAIMS}
    remaining = {k: claims[k] - paid[k] for k in CLAIMS}
    return dict(priority_cap_krw=cap, selected_protected_category_total_krw=selected,
                protected_spending_krw=protected, protected_cbdc_krw=protected_cbdc,
                protected_cash_krw=protected_cash, claims_before_krw=claims,
                arrears_open_krw=dict(old), new_claims_krw=dict(new),
                payments_krw=paid, old_arrears_paid_krw=old_paid,
                current_claims_paid_krw=current_paid, arrears_close_krw=remaining,
                penalties_krw=0)


def arrears_report(executions, horizon=24):
    """Executed months only; record right-censoring, never fill missing with zero."""
    months = [x['closing_state']['month_completed'] for x in executions]
    if months != list(range(1, len(months) + 1)):
        raise ValueError('Nonconsecutive executed history')
    report = {}
    from .late_costs import fee_totals
    for channel in (*CLAIMS, 'rent', 'late_cost', 'total'):
        amounts = [sum(x['closing_state']['arrears_krw'].values())+x['closing_state']['rent_arrears_krw']+sum(fee_totals(x['closing_state']['arrears_cost_lots']).values()) if channel == 'total'
                   else sum(fee_totals(x['closing_state']['arrears_cost_lots']).values()) if channel=='late_cost'
                   else x['closing_state']['rent_arrears_krw'] if channel=='rent'
                   else x['closing_state']['arrears_krw'][channel] for x in executions]
        episodes = []
        start = None
        for m, value in zip(months, amounts):
            if value > 0 and start is None:
                start = m
            if value == 0 and start is not None:
                episodes.append(dict(start_month=start, last_unpaid_month=m-1,
                                     months=m-start, cleared_month=m, censored=False))
                start = None
        if start is not None:
            episodes.append(dict(start_month=start, last_unpaid_month=months[-1],
                                 months=months[-1]-start+1, cleared_month=None, censored=True))
        report[channel] = dict(first_month=episodes[0]['start_month'] if episodes else None,
                               episodes=episodes, monthly_balances_krw=amounts,
                               total_unpaid_months=sum(v > 0 for v in amounts),
                               last_observed_balance_krw=amounts[-1] if amounts else None,
                               horizon_balance_krw=amounts[-1] if len(months) == horizon else None)
    return dict(observed_months=len(months), horizon=horizon,
                missing_months=list(range(len(months)+1, horizon+1)), channels=report)
