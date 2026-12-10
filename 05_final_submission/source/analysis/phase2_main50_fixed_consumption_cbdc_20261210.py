"""Offline one-month payment probes on saved v53 paths; never roll alternatives forward."""
import json
from copy import deepcopy
from pathlib import Path
import phase2_main100_aggregate_20261130 as agg

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / 'outputs/phase2_main50_v53_live'
OUT = ROOT / 'outputs/phase2_main50_fixed_consumption_cbdc_20261210'
PROTECTED = {'food', 'housing', 'healthcare', 'communication', 'public_transport'}
PAID = ('insurance_cash_krw', 'debt_cash_krw', 'old_rent_arrears_paid_krw', 'late_cost_cash_krw')


def amount(lots, key='amount_krw'):
    return sum(x[key] for x in lots)


def payment_alternative(env, opened, obs, ex, upper, room, protected_first):
    action = deepcopy(ex['requested_action'])
    remaining = upper
    order = sorted(room, key=lambda k: ((k not in PROTECTED) if protected_first else (k in PROTECTED), k))
    for k in order:
        use = min(room[k], remaining)
        action['cbdc_use_krw'][k] += use
        remaining -= use
    assert remaining == 0
    # No consumption, voluntary transfers, ETF, housing, or other spending changes.
    assert {k:v for k,v in action.items() if k != 'cbdc_use_krw'} == {
        k:v for k,v in ex['requested_action'].items() if k != 'cbdc_use_krw'}
    p = env.preview(deepcopy(opened), deepcopy(obs), action)
    result = dict(protected_first=protected_first, valid=p['valid'], violations=p['violations'])
    if not p['valid']:
        return result
    a, b = p['calculation'], ex['calculation']
    end, original = p['closing_state'], ex['closing_state']
    assert p['action']['consumption_krw'] == ex['action']['consumption_krw']
    for k in ('other_cash_spending_krw', 'buy_units', 'sell_units'):
        assert p['action'][k] == ex['action'][k]
    assert end['etf_units'] == original['etf_units']
    assert a['current_rent_paid_krw'] == b['current_rent_paid_krw']
    assert a['other_cash_spending_total_krw'] == b['other_cash_spending_total_krw']
    assert a['liquid_asset_identity_residual_krw'] == 0
    assert a['cbdc_used_krw'] - b['cbdc_used_krw'] == upper
    cash = end['cash_krw'] - original['cash_krw']
    interest = a['deposit_interest_krw'] - b['deposit_interest_krw']
    deposit_principal = end['deposit_krw'] - original['deposit_krw'] - interest
    payments = {k: a[k] - b[k] for k in PAID}
    extra_paid = sum(payments.values())
    assert upper == cash + deposit_principal + extra_paid
    assert deposit_principal == (b['mandatory_payment']['automatic_deposit_withdrawal_krw'] -
                                 a['mandatory_payment']['automatic_deposit_withdrawal_krw'])
    expired = amount(p['cbdc_expired'], 'expired_krw')
    assert amount(opened['cbdc_lots']) == a['cbdc_used_krw'] + expired + amount(end['cbdc_lots'])
    result.update(additional_cbdc_use_krw=upper, cash_retained_delta_krw=cash,
                  deposit_principal_preserved_krw=deposit_principal, interest_delta_krw=interest,
                  extra_mandatory_paid_krw=extra_paid, payment_deltas=payments,
                  expiry_avoided_now_krw=amount(ex['cbdc_expired'], 'expired_krw')-expired,
                  financial_assets_delta_krw=cash+deposit_principal+interest)
    return result


def main():
    if OUT.exists():
        raise ValueError('Output exists; preserve prior analysis')
    rows, readers = [], []
    replay_count = 0
    for r, condition, env in agg.environments([r for r in agg.roster() if r['batch'] == 1]):
        reader = agg.Reader(LIVE, dict(household=r['sample_id'], condition=condition, repeat=0))
        readers.append(reader)
        cfg = reader.get('config', 'run')
        assert agg.digest(cfg['environment']) == agg.digest(env.contract())
        state = reader.get('state', 'initial')
        assert state == env.initial_state()
        for month in range(1, 25):
            key = f'm{month:03d}'
            ex = reader.get('execution', key)
            obs = env.observe(state, month)
            opened = env.open_month(state, month, obs)
            assert opened == reader.get('state', key+'_open')
            event = reader.get('event', key+'_ledger_environment') or reader.get('event', key+'_environment')
            assert event['observed'] == obs
            original = env.preview(deepcopy(opened), deepcopy(obs), deepcopy(ex['requested_action']))
            assert original['valid'] and all(ex.get(k) == v for k,v in original.items())
            assert ex['closing_state'] == reader.get('state', key+'_close')
            assert ex['calculation']['liquid_asset_identity_residual_krw'] == 0
            assert reader.get('event', key+'_complete') is not None
            replay_count += 1
            if condition in ('D0', 'D1'):
                frozen = agg.digest([opened, obs, ex])
                a, calc = ex['action'], ex['calculation']
                room = {k:a['consumption_krw'][k]-a['cbdc_use_krw'][k] for k in env.rules.cbdc_eligible_items}
                assert all(v >= 0 for v in room.values())
                available_after_actual_use = amount(opened['cbdc_lots'])-calc['cbdc_used_krw']
                assert available_after_actual_use >= 0
                upper = min(sum(room.values()), available_after_actual_use)
                probes = [payment_alternative(env, opened, obs, ex, upper, room, flag) for flag in (True, False)]
                # Zero-change probes must reproduce zero deltas, not create false opportunities.
                if upper == 0:
                    assert all(p['valid'] and p['financial_assets_delta_krw'] == 0 and p['extra_mandatory_paid_krw'] == 0 for p in probes)
                valid = [p for p in probes if p['valid']]
                row = dict(household=r['sample_id'], condition=condition, month=month,
                    eligible_cash_spending_krw=sum(room.values()), eligible_cash_by_item=room,
                    unused_cbdc_before_expiry_krw=available_after_actual_use,
                    actual_expired_krw=amount(ex['cbdc_expired'], 'expired_krw'),
                    actual_remaining_krw=amount(ex['closing_state']['cbdc_lots']),
                    additional_use_upper_bound_krw=upper, upper_bound_verified=bool(valid), probes=probes)
                row['classification'] = ('NO_ELIGIBLE_CASH_SPENDING' if not sum(room.values()) else
                    'NO_CBDC_LEFT_TO_REALLOCATE' if not available_after_actual_use else
                    'ADDITIONAL_USE_VERIFIED' if valid else 'UNRESOLVED_PREVIEW_CONSTRAINT')
                rows.append(row)
                assert frozen == agg.digest([opened, obs, ex])
            # Always advance using the original execution, never the alternative.
            state = ex['closing_state']
    assert replay_count == 4800 and len(rows) == 2400
    assert all(r.verify_unchanged() for r in readers)
    summary = {}
    from collections import Counter
    for condition in ('D0', 'D1'):
        rr = [r for r in rows if r['condition'] == condition]
        yes = [r for r in rr if r['classification'] == 'ADDITIONAL_USE_VERIFIED']
        exp = [r for r in rr if r['actual_expired_krw'] > 0]
        result = dict(households=50, months=len(rr), classifications=dict(Counter(r['classification'] for r in rr)),
            opportunity_households=len({r['household'] for r in yes}), opportunity_months=len(yes),
            actual_expiry_months=len(exp), actual_expiry_households=len({r['household'] for r in exp}),
            actual_expired_krw=sum(r['actual_expired_krw'] for r in rr),
            avoidable_current_expiry_months=sum(any(p['valid'] and p['expiry_avoided_now_krw'] > 0 for p in r['probes']) for r in rr),
            unresolved_months=sum(not r['upper_bound_verified'] for r in rr))
        result['local_opportunity_sums_not_a_24month_counterfactual'] = {}
        for key in ('additional_cbdc_use_krw','cash_retained_delta_krw','deposit_principal_preserved_krw','interest_delta_krw','extra_mandatory_paid_krw','expiry_avoided_now_krw'):
            result['local_opportunity_sums_not_a_24month_counterfactual'][key] = {
                'min_over_two_allocations':sum(min(p[key] for p in r['probes'] if p['valid']) for r in yes),
                'max_over_two_allocations':sum(max(p[key] for p in r['probes'] if p['valid']) for r in yes)}
        summary[condition] = result
    OUT.mkdir()
    for filename, data in [('rows_private.json',rows), ('summary.json',dict(conditions=summary,
        ledger_replays=replay_count, source_unchanged=True, paid_calls=0,
        scope='Independent original-month probes; fixed item consumption and voluntary financial actions; no carry-forward or global cash optimum claim')),
        ('source_hashes_private.json',{p:h for r in readers for p,h in r.hashes.items()})]:
        (OUT/filename).write_text(json.dumps(data,ensure_ascii=False,indent=2))
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
