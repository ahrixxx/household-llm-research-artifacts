"""Explicit benchmark-only mapping; no inferred preferences or action repairs."""
from copy import deepcopy
from phase2_integrated_v23.contracts import ITEMS, zero_action


def _money(x):
    if type(x) is not int or x < 0:raise ValueError('NONNEGATIVE_INTEGER_REQUIRED')


def reference_weights(historical, rent_proxy, *, mismatch_policy='reject'):
    if set(historical)!=set(ITEMS):raise ValueError('ITEM_KEYS_MISMATCH')
    for x in historical.values():_money(x)
    _money(rent_proxy)
    if mismatch_policy not in ('reject','zero_other_housing','retain_housing_weight'):
        raise ValueError('UNKNOWN_MISMATCH_POLICY')
    weights=deepcopy(historical)
    mismatch=historical['housing']<rent_proxy
    if mismatch and mismatch_policy=='reject':
        raise ValueError('RENT_EXCEEDS_HISTORICAL_HOUSING_EXPLICIT_ASSUMPTION_REQUIRED')
    if mismatch:
        weights['housing']=0 if mismatch_policy=='zero_other_housing' else historical['housing']
    else:
        weights['housing']-=rent_proxy
    if sum(weights.values())<=0:raise ValueError('NO_NONRENT_REFERENCE')
    return dict(weights=weights, historical_rent_proxy_krw=rent_proxy,
        housing_mismatch=mismatch, mismatch_policy=mismatch_policy,
        interpretation='Scenario rent is a proxy for rent in recalled housing spending; not an observed historical decomposition. Mismatch alternatives are assumptions, not estimates or statistical bounds.')


def _split(total, weights):
    _money(total)
    if set(weights)!=set(ITEMS):raise ValueError('ITEM_KEYS_MISMATCH')
    for x in weights.values():_money(x)
    den=sum(weights.values())
    if den<=0:raise ValueError('NO_REFERENCE_WEIGHTS')
    parts={k:total*weights[k]//den for k in ITEMS}
    order=sorted(ITEMS,key=lambda k:(-(total*weights[k]%den),k))
    for k in order[:total-sum(parts.values())]:parts[k]+=1
    assert sum(parts.values())==total
    return parts


def build_action(total_consumption, current_rent, reference, *, deposit_delta=0,
                 old_rent_payment=0):
    """Rent is chosen by caller; never automatically paid before other consumption.

    Affordability and rent overpayment are checked by the common ledger. No
    withdrawal, clipping, or automatic financing is introduced here.
    """
    _money(total_consumption);_money(current_rent);_money(old_rent_payment)
    if type(deposit_delta)is not int:raise ValueError('INTEGER_DEPOSIT_DELTA_REQUIRED')
    if current_rent>total_consumption:raise ValueError('RENT_EXCEEDS_CHOSEN_TOTAL')
    parts=_split(total_consumption-current_rent, reference['weights'])
    other_housing=parts['housing'];parts['housing']+=current_rent
    ac=zero_action();ac['consumption_krw']=parts
    ac['housing_payment_krw'].update(current_rent=current_rent,
        other_housing=other_housing,old_rent_arrears=old_rent_payment)
    ac['deposit_delta_krw']=deposit_delta
    assert sum(ac['consumption_krw'].values())==total_consumption
    return ac


def evaluate_candidates(evaluator, initial_state, candidate_plans, reference):
    """Finite candidate search wired to v23 future-cost evaluator.

    Caller supplies every monthly scalar decision. Not global optimization,
    not a production parameter search. Invalid candidates remain visible.
    """
    if not candidate_plans:raise ValueError('EMPTY_CANDIDATES')
    horizons={len(p)for p in candidate_plans}
    if len(horizons)!=1 or 0 in horizons:raise ValueError('UNEQUAL_OR_EMPTY_HORIZONS')
    results=[];finite=[]
    for i,plan in enumerate(candidate_plans):
        actions=[build_action(reference=reference,**choice)for choice in plan]
        result=evaluator.evaluate_plan(initial_state,actions)
        results.append(result)
        if result['status']=='FEASIBLE_FINITE_UTILITY':finite.append(i)
    best=max(finite,key=lambda i:results[i]['score'])if finite else None
    return dict(best_index=best, candidates=results,
        status='BEST_OF_SUPPLIED_CANDIDATES'if finite else 'NO_FINITE_CANDIDATE',
        global_optimum_certified=False)
