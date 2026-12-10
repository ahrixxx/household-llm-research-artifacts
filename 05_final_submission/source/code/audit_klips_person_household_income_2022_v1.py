"""Read-only input audit; aggregate output only, no consumption labels or API calls.

Uses the frozen cohort membership, but does not change its eligibility or splits.
All money comparisons are in source units (10,000 KRW/year).
"""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/klips_1_27차_stata'
OUT = ROOT / 'docs/evidence/klips_person_household_income_2022_audit_v1.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def integer(x):
    return int(x) if pd.notna(x) and float(x).is_integer() else None


def money(flag, value):
    """Explicit absence permits zero; missing respondent never does."""
    if flag == 2 and (pd.isna(value) or value == 0):
        return 0.0
    if flag == 1 and pd.notna(value) and value >= 0:
        return float(value)
    return None


def roster(row, wave):
    out = []
    for slot in range(1, 16):
        pid = integer(row[f'h{wave}{220+slot:04d}'])
        if pid is None or pid <= 0:
            continue
        res = integer(row[f'h{wave}{380+slot:04d}'])
        member = integer(row[f'h{wave}{420+slot:04d}'])
        if res in (3, 4) or member in (3, 4):
            continue
        out.append(dict(pid=pid, age=integer(row[f'h{wave}{360+slot:04d}']), residence=res))
    assert len({r['pid'] for r in out}) == len(out), 'Duplicate roster PID'
    return out


def main():
    membership_path = ROOT / 'outputs/klips_annual_prediction_v1/private/membership.jsonl'
    manifest_path = ROOT / 'outputs/klips_annual_prediction_v1/manifest.json'
    manifest = json.loads(manifest_path.read_text())
    assert sha(membership_path) == manifest['file_sha256']['private/membership.jsonl']
    members = [json.loads(line) for line in membership_path.read_text().splitlines()]
    paths = [membership_path, manifest_path]
    tables, labels = {}, {}
    columns = {}
    for w in (25, 26):
        columns[f'klips{w}h.dta'] = [f'hhid{w}', f'hwave{w}', f'h{w}0150'] + [
            f'h{w}{base+slot:04d}' for base in (220, 360, 380, 420) for slot in range(1, 16)]
    columns['klips26h.dta'] += ['hhid25', 'h262101', 'h262102']
    columns['klips27h.dta'] = ['hhid27', 'hhid26', 'hhid25', 'hwave27']
    columns['klips25p.dta'] = ['pid', 'hhid25', 'jobnum', 'p250201', 'p250211',
        'p250352', 'p250301', 'p250302', 'p251642', 'p251643', 'p252104']
    columns['klips26p.dta'] = ['pid', 'hhid25', 'hhid26', 'p261701', 'p261702', 'p261703']
    for name, cols in columns.items():
        path = RAW / name
        with pd.io.stata.StataReader(path) as reader:
            all_labels = reader.variable_labels()
        labels[name] = {c: all_labels[c] for c in cols}
        df = pd.read_stata(path, columns=cols, convert_categoricals=False)
        if name.endswith('h.dta'):
            wave = name[5:7]
            df = df.loc[df[f'hwave{wave}'].eq(1) & df[f'hhid{wave}'].gt(0)]
            key = f'hhid{wave}'
        else:
            key = 'pid'
        assert df[key].is_unique
        tables[name] = {int(r[key]): r for r in df.to_dict('records')}
        paths.append(path)
    occ_path = ROOT / 'data/reference/KSCO7차_직업코드표.csv'
    occ = pd.read_csv(occ_path, dtype=str)
    valid_occ = set(occ.loc[occ['분류수준'].eq('소분류'), '코드'].str.zfill(3))
    paths.append(occ_path)
    h25, h26, h27 = (tables[f'klips{w}h.dta'] for w in (25, 26, 27))
    p25, p26 = tables['klips25p.dta'], tables['klips26p.dta']
    job_path = RAW / 'klips27w.dta'
    job_cols = ['pid', 'jobwave', 'jobseq', 'jobnum', 'jobcens', 'jobclass', 'mainjob', 'jobtype']
    with pd.io.stata.StataReader(job_path) as reader:
        all_labels = reader.variable_labels()
    labels[job_path.name] = {c: all_labels[c] for c in job_cols}
    jobs = pd.read_stata(job_path, columns=job_cols, convert_categoricals=False)
    # The combined file includes later waves: use ONLY wave-25 observations.
    jobs = jobs.loc[jobs.jobwave.eq(25)].copy()
    assert not jobs.duplicated(['pid', 'jobseq']).any()
    active_jobs = jobs.loc[jobs.jobcens.isin([1, 3])]
    jobs_by_person = {int(k): v.to_dict('records') for k, v in active_jobs.groupby('pid')}
    paths.append(job_path)
    counts = defaultdict(Counter)
    differences = defaultdict(list)
    relative = defaultdict(list)
    seen_h26 = set()

    for entry in members:
        r27 = h27[entry['hhid27']]
        id26, id25 = integer(r27['hhid26']), integer(r27['hhid25'])
        assert id26 not in seen_h26, 'Repeated cohort household'
        seen_h26.add(id26)
        assert integer(h26[id26]['hhid25']) == id25
        r25, r26 = h25[id25], h26[id26]
        rosters = {25: roster(r25, 25), 26: roster(r26, 26)}
        stable = {x['pid'] for x in rosters[25]} == {x['pid'] for x in rosters[26]}
        c = Counter(households=1, same_member_set_25_26=int(stable))
        wage_count = employed_count = missing_occ = 0
        for m in rosters[25]:
            c['members_2022'] += 1
            adult = m['age'] is not None and m['age'] >= 15
            c['members_2022_age15plus'] += int(adult)
            c['members_2022_noncohabiting'] += int(m['residence'] == 2)
            person = p25.get(m['pid'])
            if person is None or integer(person['hhid25']) != id25:
                c['members_2022_person_unlinked'] += 1
                c['members_2022_age15plus_person_unlinked'] += int(adult)
                continue
            c['members_2022_person_linked'] += 1
            if person['p250201'] != 1:
                c['members_2022_not_employed'] += int(person['p250201'] == 2)
                continue
            employed_count += 1
            c['employed_2022'] += 1
            code = integer(person['p250352'])
            has_occ = code is not None and str(code).zfill(3) in valid_occ
            c['employed_occupation_named'] += int(has_occ)
            missing_occ += int(not has_occ)
            if person['p250211'] != 1:
                continue
            wage_count += 1
            c['wage_workers_2022'] += 1
            c['wage_workers_occupation_named'] += int(has_occ)
            c['wage_workers_positive_monthly_wage'] += int(pd.notna(person['p251642']) and person['p251642'] > 0)
            c['wage_workers_insured_yes'] += int(person['p252104'] == 1)
            jrows = jobs_by_person.get(m['pid'], [])
            c['wage_workers_no_current_job_history_match'] += int(not jrows)
            c['wage_workers_one_current_job'] += int(len(jrows) == 1)
            c['wage_workers_multiple_current_jobs'] += int(len(jrows) > 1)
            jmatch = [j for j in jrows if integer(j['jobnum']) == integer(person['jobnum']) and j['mainjob'] == 1]
            c['wage_workers_main_job_history_linked'] += int(len(jmatch) == 1)
            q = p26.get(m['pid'])
            if q is None:
                c['wage_workers_no_2023_person_response'] += 1
                continue
            c['wage_workers_linked_annual_response'] += 1
            c['wage_workers_p26_historical_hhid_mismatch'] += int(integer(q['hhid25']) != id25)
            c['wage_workers_changed_household_by_2023'] += int(integer(q['hhid26']) != id26)
            net = money(q['p261701'], q['p261703'])
            gross = money(q['p261701'], q['p261702'])
            c['wage_workers_valid_annual_net'] += int(net is not None)
            c['wage_workers_positive_annual_net'] += int(net is not None and net > 0)
            c['wage_workers_zero_annual_net'] += int(net == 0)
            c['wage_workers_net_above_gross'] += int(net is not None and gross is not None and net > gross)
            c['wage_workers_named_occ_and_positive_annual_net'] += int(has_occ and net is not None and net > 0)
            if net is not None and pd.notna(person['p251642']) and person['p251642'] > 0:
                c['wage_workers_annual_net_equals_monthly_times12'] += int(abs(net-person['p251642']*12) < 1e-8)
        c['households_with_employed'] += int(employed_count > 0)
        c['households_with_employed_all_occupations_named'] += int(employed_count > 0 and missing_occ == 0)
        c['households_with_wage_worker'] += int(wage_count > 0)
        c['households_with_multiple_wage_workers'] += int(wage_count > 1)

        household_labor = money(r26['h262101'], r26['h262102'])
        c['households_valid_annual_labor'] += int(household_labor is not None)
        c['households_positive_annual_labor'] += int(household_labor is not None and household_labor > 0)
        local_diffs = {}
        for wave in (25, 26):
            amounts, missing_adults, missing_any = [], 0, 0
            for m in rosters[wave]:
                q = p26.get(m['pid'])
                value = None
                # For the 2022 roster, follow PID even after a move; flag it above.
                # For the 2023 roster, enforce same-household reporting.
                if q is not None and (wave == 25 or integer(q['hhid26']) == id26):
                    value = money(q['p261701'], q['p261703'])
                if value is None:
                    missing_any += 1
                    missing_adults += int(m['age'] is None or m['age'] >= 15)
                else:
                    amounts.append(value)
            prefix = f'roster{wave}'
            c[f'{prefix}_households_missing_adult_income'] += int(missing_adults > 0)
            c[f'{prefix}_households_missing_any_member_income'] += int(missing_any > 0)
            if missing_adults == 0 and household_labor is not None and amounts:
                # Sum available respondents; unobserved under-15 earnings remain unverified.
                diff = sum(amounts) - household_labor
                local_diffs[prefix] = (diff, household_labor)
                c[f'{prefix}_adult_complete_comparisons'] += 1
                c[f'{prefix}_exact_match'] += int(abs(diff) < 1e-8)
                c[f'{prefix}_personal_sum_above_household'] += int(diff > 1e-8)
                c[f'{prefix}_personal_sum_below_household'] += int(diff < -1e-8)
                if household_labor > 0:
                    c[f'{prefix}_positive_household_comparisons'] += 1
                    c[f'{prefix}_within_10pct_diagnostic_only'] += int(abs(diff)/household_labor <= .1)
                if stable and wave == 25:
                    c['stable_roster_adult_complete_comparisons'] += 1
                    c['stable_roster_exact_match'] += int(abs(diff) < 1e-8)
        for group in ('all', entry['split']):
            counts[group].update(c)
            for prefix, (d, base) in local_diffs.items():
                differences[(group, prefix)].append(abs(d)*10000)
                if base > 0:
                    relative[(group, prefix)].append(abs(d)/base)

    def quantiles(values):
        return {str(q): float(np.quantile(values, q)) for q in (.5, .9)} if values else {}

    summary = dict(
        version='klips_person_household_income_2022_audit_v1',
        scope='Frozen existing cohort including held-out linked records; NOT final phase-2 sample',
        labels_read=False, paid_calls=0, income_reference_year=2022,
        roster_policy='Retain slots except residence/member status 3 or 4; includes noncohabiting members',
        annual_income_policy='p261703; explicit p261701=2 maps to zero, missing respondent remains unknown',
        comparison_policy='Sum linked annual net incomes when every age>=15/unknown-age roster member is observed; missing under-15 income is NOT established zero',
        diagnostic_tolerance='10% is a descriptive bin, not an inclusion or reconciliation rule',
        job_history_policy='klips27w contains many waves; retain jobwave=25 and jobcens in (1,3), count unique PID/jobseq; link mainjob=1 by PID/jobnum',
        counts={k: dict(v) for k, v in counts.items()},
        differences={g: {f'roster{w}': dict(absolute_gap_annual_krw=quantiles(differences[(g, f'roster{w}')]),
            absolute_gap_over_household=quantiles(relative[(g, f'roster{w}')])) for w in (25, 26)} for g in counts},
        source_variables=labels,
        source_sha256={str(p.relative_to(ROOT)): sha(p) for p in paths},
        code_sha256=sha(Path(__file__)),
        limitations=['Annual personal total does not identify the lost job share.',
            'Wave-25 concurrent jobs counted; no full calendar of jobs/earnings across all of 2022 reconstructed.',
            'Occupation name is a KSCO7 category, not a free-text detailed task description.',
            'No AI indicator assigned; no income discrepancies repaired; no sample exclusions changed.'])
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({k: summary[k] for k in ('counts', 'differences')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
