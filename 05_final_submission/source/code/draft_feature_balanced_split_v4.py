"""Local, unfrozen input-stratified proposal; no target consumption is read.

Uses the approved v3 universe, never edits old memberships, and exports only
aggregate evidence. No model fit, retrieval tuning, generation or API calls.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
import pandas as pd

from kr_consumption_validation_data import annual_income, income_specs
from audit_klips_person_household_income_2022_v1 import roster, money
from audit_consumption12_completeness_v1 import ITEMS

ROOT = Path(__file__).resolve().parents[1]
VERSION = 'feature_balanced_split_v4_draft'
SEED = '2026-10-06-input-distribution-1'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def order(stage, value):
    return hashlib.sha256(f'{SEED}:{stage}:{value}'.encode()).hexdigest()


def band(x, cuts, names):
    if x is None or not np.isfinite(x):
        return 'unknown'
    return names[int(np.searchsorted(cuts, x, side='right'))]


def counts(values):
    return dict(sorted(Counter(values).items()))


def stratified(rows, n, stage):
    """Largest-remainder allocation on prior income x household size."""
    groups = {}
    for r in rows:
        groups.setdefault((r['income_band'], r['size_band']), []).append(r)
    assert n <= len(rows)
    goals = {k: n * len(v) / len(rows) for k, v in groups.items()}
    quotas = {k: int(v) for k, v in goals.items()}
    for k in sorted(groups, key=lambda k: (-(goals[k]-quotas[k]), k))[:n-sum(quotas.values())]:
        quotas[k] += 1
    selected = [r for k in sorted(groups) for r in sorted(groups[k], key=lambda r: order(stage, r['record_id']))[:quotas[k]]]
    assert len(selected) == n == len({r['group_id'] for r in selected})
    return selected


FEATURES = ['income_band', 'size_band', 'composition', 'consumption_band',
            'deposit_band', 'income_change_band', 'education_positive',
            'health_share_band', 'financial_asset_band', 'income_input_review']


def tokens(r):
    result = {f'{k}:{r[k]}' for k in FEATURES}
    result.update(f'combo:{k}' for k, value in r['combinations'].items() if value)
    return result


def summarize(rows):
    return dict(households=len(rows), families=len({r['group_id'] for r in rows}),
                occupation_scope=counts(r['occupation_scope'] for r in rows),
                marginals={k: counts(str(r[k]) for r in rows) for k in FEATURES},
                combinations={k: sum(r['combinations'][k] for r in rows)
                              for k in rows[0]['combinations']} if rows else {})


def main():
    base = ROOT/'outputs/fullpool_split_v3_draft/private'
    raw = ROOT/'data/raw/klips_1_27차_stata'
    sources = [base/'membership.jsonl', base/'linked_white_collar_people.csv',
               *[raw/f'klips{w}h.dta' for w in (25, 26, 27)]]
    hashes = {str(p.relative_to(ROOT)): sha(p) for p in sources}
    members = [json.loads(x) for x in sources[0].read_text().splitlines()]
    people = pd.read_csv(sources[1], dtype={'record_id': str, 'group_id': str,
                        'ksco7': str, 'representative_keco': str}, float_precision='round_trip')
    ready = people.loc[people.residence.eq(1) & people.age.ge(15) & ~people.accounting_review]
    high_groups = set(people.loc[people.representative_band.eq('high'), 'group_id'])
    missing_groups = set(people.loc[people.representative_band.eq('missing_score'), 'group_id'])
    white_groups = set(people.group_id)
    hi = ready.loc[ready.representative_band.eq('high')]
    lo = ready.loc[ready.representative_band.eq('below_cutoff') & ~ready.group_id.isin(high_groups | missing_groups)]
    target = {}
    for frame in (hi, lo):
        for r in sorted(frame.to_dict('records'), key=lambda r: order('person', f"{r['record_id']}:{int(r['pid'])}")):
            target.setdefault(r['group_id'], r)
    assert len(set(hi.group_id)) == 681 and len(set(lo.group_id)) == 2069

    columns = {25: ['h250150', 'h252561', 'h252562', 'h252563', 'h252564'] +
               [f'h25{b+s:04d}' for b in (220, 360, 380, 420) for s in range(1, 16)]}
    for w in (26, 27):
        columns[w] = sorted({c for flag, fields in income_specs(w).values() for c in [flag, *fields]} |
                            {f'h{w}{s}' for s in (2132, 4001, 4003)})
    columns[26] += [f'h26{s}' for s in ITEMS]  # Historical consumption only.
    assert not any(c.startswith('h27') and c[3:5] == '23' for c in columns[27])
    tables = {}
    for w, cols in columns.items():
        f = pd.read_stata(raw/f'klips{w}h.dta', columns=[f'hhid{w}', f'hwave{w}', *cols], convert_categoricals=False)
        f = f.loc[f[f'hwave{w}'].eq(1)]
        assert f[f'hhid{w}'].is_unique
        tables[w] = {int(r[f'hhid{w}']): r for r in f.to_dict('records')}

    rows = []
    for m in members:
        a, b, c = [tables[w][m[f'hhid{w}']] for w in (25, 26, 27)]
        i0, i1 = annual_income(b, 26)['total_krw'], annual_income(c, 27)['total_krw']
        assert (i0 is None or i1 is None) == m['income_input_review']
        cons = sum(float(b[f'h26{s}']) for s in ITEMS)  # 10,000 KRW/month.
        deposit = money(a['h252561'], a['h252562'])
        assets = money(a['h252563'], a['h252564'])
        cohab = [p for p in roster(a, 25) if p['residence'] == 1]
        ages_known = bool(cohab) and all(p['age'] is not None and p['age'] >= 0 for p in cohab)
        children = sum(p['age'] < 18 for p in cohab) if ages_known else None
        elderly = sum(p['age'] >= 65 for p in cohab) if ages_known else None
        composition = 'unknown' if children is None else 'child_and_elder' if children and elderly else 'child' if children else 'elder' if elderly else 'neither'
        change = None if i0 is None or i1 is None or i0 == 0 else (i1-i0)/i0
        change_band = 'unknown' if i0 is None or i1 is None else ('zero_to_zero' if i1 == 0 else 'zero_to_positive') if i0 == 0 else band(change, [-.2, -.05, .05, .2], ['drop20plus', 'drop5to20', 'within5', 'rise5to20', 'rise20plus'])
        size = a['h250150']
        r = dict(record_id=m['record_id'], group_id=m['group_id'],
                 income_input_review=m['income_input_review'],
                 income_band=band(i0, [20000000, 40000000, 60000000, 100000000], ['under20m', '20to40m', '40to60m', '60to100m', '100mplus']),
                 size_band=band(size if pd.notna(size) and size >= 1 else None, [2, 3, 4], ['1', '2', '3', '4plus']),
                 composition=composition,
                 consumption_band=band(cons, [100, 200, 300, 500], ['under1m', '1to2m', '2to3m', '3to5m', '5mplus']),
                 deposit_band=band(deposit, [1e-9, 1000, 5000, 10000], ['zero', 'under10m', '10to50m', '50to100m', '100mplus']),
                 financial_asset_band=band(assets, [1e-9], ['zero', 'positive']),
                 income_change_band=change_band,
                 education_positive=bool(b['h262313']+b['h262314'] > 0),
                 health_share_band='20pct_plus' if b['h262318']/cons >= .2 else 'under20pct',
                 occupation_scope='high_ready' if m['group_id'] in high_groups else 'other_linked_white' if m['group_id'] in white_groups else 'no_linked_white',
                 cohab_count_matches_official_size=len(cohab) == size)
        r['combinations'] = dict(low_income_single_elder=bool(i0 is not None and i0 < 20000000 and size == 1 and elderly),
                                 child_with_education=bool(children and r['education_positive']),
                                 child_without_education=bool(children and not r['education_positive']),
                                 income_drop_low_deposit=bool(change is not None and change < -.05 and deposit is not None and deposit < 1000),
                                 high_income_low_deposit=bool(i0 is not None and i0 >= 60000000 and deposit is not None and deposit < 1000),
                                 low_consumption_high_deposit=bool(cons < 100 and deposit is not None and deposit >= 5000))
        rows.append(r)
    by_id = {r['record_id']: r for r in rows}
    reps = {}
    for r in sorted(rows, key=lambda r: order('family', r['record_id'])):
        reps.setdefault(r['group_id'], r)
    # A shock-ready family's representative is its randomly ordered ready person's household.
    for g, t in target.items():
        reps[g] = by_id[t['record_id']]
    families = list(reps.values())
    assert len(families) == 10763

    dev = stratified(families, 150, 'dev-proportional')
    seen = {r['group_id'] for r in dev}
    coverage = Counter(t for r in dev for t in tokens(r))
    availability = Counter(t for r in families for t in tokens(r))
    # Proposed operational coverage target, not a power claim. Missingness gets
    # one diagnostic case, rather than being enriched as a substantive trait.
    desired = {t: 1 if n < 5 or t.endswith(':unknown') or t == 'income_input_review:True' else 5
               for t, n in availability.items()}
    for j in range(50):
        remaining = [r for r in families if r['group_id'] not in seen]
        def gain(r):
            return sum(max(0, desired[t]-coverage[t])/desired[t] for t in tokens(r))
        selected = min(remaining, key=lambda r: (-gain(r), order('dev-coverage', r['record_id'])))
        dev.append(selected)
        seen.add(selected['group_id'])
        coverage.update(tokens(selected))
    dev_groups = set(seen)
    high_available = set(hi.group_id)-seen
    low_available = set(lo.group_id)-seen
    high = stratified([r for g, r in reps.items() if g in high_available], 400, 'policy-high')
    low = stratified([r for g, r in reps.items() if g in low_available], 100, 'policy-low')
    seen.update(r['group_id'] for r in high+low)
    broad_pool = [r for r in families if r['group_id'] not in seen]
    broad = stratified(broad_pool, 500, 'broad-evaluation')
    evaluation = high+low+broad
    seen.update(r['group_id'] for r in broad)
    train = [r for r in rows if r['group_id'] not in seen]
    eval_groups = {r['group_id'] for r in evaluation}
    train_groups = {r['group_id'] for r in train}
    assert len(dev_groups) == 200 and len(eval_groups) == 1000
    assert not dev_groups & eval_groups and not train_groups & (dev_groups | eval_groups)
    assert len(train_groups) == 9563
    assert set(r['group_id'] for r in high+low) <= eval_groups
    assigned = {r['record_id']: ('development', 'coverage' if n >= 150 else 'proportional') for n, r in enumerate(dev)}
    for label, block in [('policy_high', high), ('policy_below', low), ('broad', broad)]:
        assigned.update({r['record_id']: ('evaluation', label) for r in block})
    membership = [dict(record_id=r['record_id'], group_id=r['group_id'],
                       split=assigned.get(r['record_id'], ('family_reserved' if r['group_id'] in seen else 'training', ''))[0],
                       component=assigned.get(r['record_id'], ('', ''))[1], status='UNFROZEN_PROPOSAL') for r in rows]
    cases = [dict(record_id=r['record_id'], group_id=r['group_id'], target_pid=int(target[r['group_id']]['pid']),
                  band='high' if r in high else 'below_cutoff') for r in high+low]
    out = ROOT/'outputs'/VERSION/'private'
    assert subprocess.run(['git', 'check-ignore', '-q', str(out/'membership.jsonl')], cwd=ROOT).returncode == 0
    out.mkdir(parents=True, exist_ok=True)
    for name, data in [('membership', membership), ('input_features', rows), ('phase2_cases', cases)]:
        (out/f'{name}.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False, allow_nan=False)+'\n' for r in data))
    groups = dict(full_household_records=rows, family_representatives=families, development=dev,
                  policy_high=high, policy_below=low, broad_remaining_pool=broad_pool, broad_evaluation=broad,
                  phase1=evaluation, phase2=high+low, training_records=train)
    summary = dict(version=VERSION, status='UNFROZEN_PROPOSAL', seed=SEED,
                   summaries={k: summarize(v) for k, v in groups.items()},
                   capacities=dict(high_families=len(set(hi.group_id)), below_ready_families=len(set(lo.group_id)),
                                   linked_white_families=len(white_groups)),
                   split_records=counts(r['split'] for r in membership),
                   training_high_families=len(train_groups & set(hi.group_id)),
                   development_high_families=len(dev_groups & set(hi.group_id)),
                   coverage_unmet={t: dict(selected=coverage[t], desired=n, available=availability[t]) for t, n in desired.items() if coverage[t] < n},
                   roster_size_mismatch_records=sum(not r['cohab_count_matches_official_size'] for r in rows),
                   source_columns=columns, source_sha256=hashes, code_sha256=sha(Path(__file__)),
                   dependency_sha256={p: sha(ROOT/'code'/p) for p in ['kr_consumption_validation_data.py',
                       'audit_klips_person_household_income_2022_v1.py', 'audit_consumption12_completeness_v1.py', 'coupon_inputs.py']},
                   private_output_sha256={p.name: sha(p) for p in sorted(out.iterdir())},
                   checks=['No h27 consumption columns read; selection uses allowed inputs only',
                           'Old universe and draft hashes unchanged', 'One evaluation/development record per linked family',
                           'Train/dev/eval family sets disjoint', 'Phase2 400+100 nested in phase1',
                           'Unknown income/assets retained, never imputed as zero'],
                   limitations=['Proposed bins, counts and coverage targets are not approved/frozen',
                                'Broad500 describes remaining eligible families after development and targeted selection, not a national probability sample',
                                'Family-level representative rule affects descriptive distributions',
                                'No minimum quota guaranteed for every cross-combination',
                                'Occupation scope is income-linked wage-worker screen, not all occupations',
                                'Asset observations at 2022 interview are not opening 2023 liquid balances'])
    assert all(sha(p) == hashes[str(p.relative_to(ROOT))] for p in sources)
    (ROOT/'docs/evidence'/f'{VERSION}.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    print(json.dumps({k: summary[k] for k in ['capacities', 'split_records', 'training_high_families', 'development_high_families', 'coverage_unmet', 'roster_size_mismatch_records']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
