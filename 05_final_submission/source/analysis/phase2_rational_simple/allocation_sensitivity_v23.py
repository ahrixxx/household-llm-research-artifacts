"""Protected-first alternative for allocation sensitivity, not a new LLM rule."""
from .allocation_v23 import build_action, _split, _money
from phase2_integrated_v23.priority import PROTECTED
from phase2_integrated_v23.contracts import ITEMS


def protected_first_action(total_consumption, current_rent, reference, *, cap,
                           deposit_delta=0, old_rent_payment=0):
    _money(cap)
    action=build_action(total_consumption,current_rent,reference,
                        deposit_delta=deposit_delta,old_rent_payment=old_rent_payment)
    nonrent=total_consumption-current_rent
    first=min(nonrent,max(0,cap-current_rent))
    protected={k:reference['weights'][k]if k in PROTECTED else 0 for k in ITEMS}
    if first and not sum(protected.values()):
        raise ValueError('NO_PROTECTED_REFERENCE_WEIGHT')
    parts=_split(first,protected)if first else {k:0 for k in ITEMS}
    remaining=_split(nonrent-first,reference['weights'])
    parts={k:parts[k]+remaining[k]for k in ITEMS}
    other_housing=parts['housing'];parts['housing']+=current_rent
    action['consumption_krw']=parts
    action['housing_payment_krw']['other_housing']=other_housing
    assert sum(parts.values())==total_consumption
    return action
