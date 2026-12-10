"""Local availability audit, not a frozen 1-B cohort or an income reconstruction.

Only completeness flags, event dates and linkage are used for selection. No
consumption amounts are exported. Historical family components are conservative
leakage groups, not a claim of statistically independent biological families.
"""
from pathlib import Path
from collections import Counter, defaultdict
import hashlib
import json
import pandas as pd
from kr_consumption_validation_data import Groups, digest

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/klips_1_27차_stata'
OUT = ROOT / 'outputs/phase1b_jobloss_candidates_v1/private'
ITEMS = [2311,2312,2313,2314,2316,2318,2319,2320,2321,2326,2329,2330]

def integer(x):
    return int(x) if pd.notna(x) and x > 0 else None

def month(y, m):
    return int(y)*12+int(m)-1 if pd.notna(y) and pd.notna(m) and 1900 <= y <= 2024 and 1 <= m <= 12 else None

def has_clear_month_gap(event, jobs):
    """Certify the calendar month following termination has no recorded job.

    An unknown start/end that could cover that month is rejected. This is NOT
    an exact >30-day unemployment definition, nor active-job-search evidence.
    """
    target = event['end'] + 1
    for j in jobs:
        if j['jobseq'] == event['jobseq']:
            continue
        if j['end'] is not None and j['end'] < target:
            continue
        if j['start'] is not None and j['start'] > target:
            continue
        return False
    return True

def describe(rows):
    return dict(events=len(rows), people=len({r['pid'] for r in rows}),
                families=len({r['family'] for r in rows}))

def main():
    membership = ROOT/'outputs/disjoint_phase2_split_v6/private/membership.jsonl'
    source_hash = hashlib.sha256(membership.read_bytes()).hexdigest()
    groups, first_pid = Groups(), {}
    households, persons, schema = {}, {}, {}
    for w in range(1,28):
        s = f'{w:02d}'
        path = RAW/f'klips{s}h.dta'
        labels = pd.read_stata(path, iterator=True).variable_labels()
        historical = [f'hhid{k:02d}' for k in range(1,w+1) if f'hhid{k:02d}' in labels]
        roster = [f'h{s}{k:04d}' for k in range(221,236) if f'h{s}{k:04d}' in labels]
        items = [f'h{s}{k}' for k in ITEMS]
        flags = [f'h{s}{k}' for k in [2101,2111,2121,2131,2151,2181]]
        cols = list(dict.fromkeys(historical+roster+[f'hwave{s}']+[c for c in items+flags if c in labels]))
        frame = pd.read_stata(path, columns=cols, convert_categoricals=False)
        schema[s] = dict(reference_year=1996+w, all_12_columns=all(c in labels for c in items),
                         missing=[c for c in items if c not in labels],
                         culture_label=labels.get(f'h{s}2319'))
        for r in frame.to_dict('records'):
            hid = integer(r.get(f'hhid{s}'))
            if hid is None: continue
            node = f'{s}:{hid}'
            groups.root(node)
            for c in historical:
                old = integer(r[c])
                if old: groups.join(node, f'{c[-2:]}:{old}')
            for c in roster:
                pid = integer(r[c])
                if pid: groups.join(node, first_pid.setdefault(pid,node))
            complete = schema[s]['all_12_columns'] and all(pd.notna(r[c]) and r[c]>=0 for c in items)
            households[(w,hid)] = dict(node=node, response=r[f'hwave{s}']==1,
                complete=bool(complete), income_flags=all(r.get(c) in (1,2) for c in flags))
        if w >= 10:
            pcols = ['pid',f'hhid{s}',f'p{s}0107',f'p{s}0108']
            p = pd.read_stata(RAW/f'klips{s}p.dta', columns=pcols, convert_categoricals=False)
            persons[w] = {int(r['pid']):dict(hid=integer(r[f'hhid{s}']),age=r[f'p{s}0107'],
                cohabit=r[f'p{s}0108']==1) for r in p.to_dict('records')}
    print('Household and person linkage loaded', flush=True)
    # Use the most recently observed nonmissing positive value per episode.
    # Conflicting event-defining responses are flagged and excluded below.
    fields = ['jobtype','j001','j002','j004','j005','j601']
    raw = pd.read_stata(RAW/'klips27w.dta', columns=['pid','jobseq','jobwave']+fields,
                       convert_categoricals=False).sort_values('jobwave')
    cleaned = raw.copy()
    cleaned[fields] = cleaned[fields].where(cleaned[fields]>0)
    grouped = cleaned.groupby(['pid','jobseq'],sort=False)
    last = grouped[fields].last()
    conflicts = grouped[['jobtype','j004','j005','j601']].nunique().gt(1).any(axis=1)
    jobs = defaultdict(list)
    for key,r in last.iterrows():
        jobs[int(key[0])].append(dict(pid=int(key[0]),jobseq=int(key[1]),
            start=month(r.j001,r.j002),end=month(r.j004,r.j005),
            jobtype=r.jobtype,reason=r.j601,conflict=bool(conflicts.loc[key])))
    roles = defaultdict(set)
    old_groups = defaultdict(set)
    current_rows=[]
    record_nodes={digest(h['node']):h['node'] for (w,hid),h in households.items() if w==27}
    for line in membership.read_text().splitlines():
        r=json.loads(line)
        family=groups.root(record_nodes[r['record_id']])
        current_rows.append(dict(r, historical_family=family))
        roles[family].add(r['split'])
        old_groups[family].add(r['group_id'])
    stages=defaultdict(list)
    for pid,episodes in jobs.items():
        for e in episodes:
            if e['jobtype']!=1 or e['reason']!=1 or e['end'] is None: continue
            year=e['end']//12
            if not 2007<=year<=2022: continue
            # Consumption reference years Y-1,Y,Y+1 are observed at waves
            # Y-1997,Y-1996,Y-1995, respectively. Never equate survey/ref year.
            waves=list(range(year-1997,year-1994))
            pp=[persons.get(w,{}).get(pid) for w in waves]
            if not all(pp) or not all(p['cohabit'] for p in pp): continue
            if not 15<=pp[0]['age']<=64: continue
            hh=[households.get((w,p['hid'])) for w,p in zip(waves,pp)]
            if not all(hh) or not all(h['response'] for h in hh): continue
            family=groups.root(hh[0]['node'])
            if any(groups.root(h['node'])!=family for h in hh): continue
            rec=dict(pid=pid,jobseq=e['jobseq'],event_year=year,family=family,
                household_nodes=[h['node'] for h in hh], roles=sorted(roles[family]),
                conflict=e['conflict'],income_source_flags_complete=all(h['income_flags'] for h in hh))
            stages['linked_three_years'].append(rec)
            if not all(h['complete'] for h in hh): continue
            stages['consumption12_complete'].append(rec)
            if e['conflict']: continue
            stages['unambiguous_event'].append(rec)
            if not has_clear_month_gap(e,episodes): continue
            stages['one_full_month_no_recorded_job'].append(rec)
    chosen=stages['one_full_month_no_recorded_job']
    years={str(y):describe([r for r in chosen if r['event_year']==y]) for y in range(2007,2023)}
    periods={f'{a}-{b}':describe([r for r in chosen if a<=r['event_year']<=b])
             for a,b in [(2007,2014),(2015,2019),(2020,2022),(2015,2022),(2022,2022)]}
    selected_roles={role:describe([r for r in chosen if role in r['roles']])
                    for role in sorted({x for r in chosen for x in r['roles']})}
    no_train_dev=[r for r in chosen if not {'training','development'}&set(r['roles'])]
    no_train_dev_excluded=[r for r in no_train_dev if 'excluded_income_input' not in r['roles']]
    outside_periods={f'{a}-{b}':describe([r for r in no_train_dev_excluded if a<=r['event_year']<=b])
                    for a,b in [(2007,2022),(2015,2019),(2020,2022),(2015,2022),(2022,2022)]}
    training=[r for r in current_rows if r['split']=='training']
    def training_counts(rows):
        return dict(records=len(rows), v6_families=len({r['group_id'] for r in rows}),
                    historical_family_components=len({r['historical_family'] for r in rows}),
                    income_input_complete_records=sum(not r['income_input_review'] for r in rows))
    removal_scenarios={}
    for a,b in [(2007,2022),(2015,2022),(2015,2019),(2020,2022),(2022,2022)]:
        fam={r['family'] for r in chosen if a<=r['event_year']<=b}
        remove=[r for r in training if r['historical_family'] in fam]
        retain=[r for r in training if r['historical_family'] not in fam]
        removal_scenarios[f'{a}-{b}']=dict(candidate_families=len(fam),
            removed=training_counts(remove), retained=training_counts(retain),
            development_records_linked=sum(r['split']=='development' and r['historical_family'] in fam for r in current_rows))
    summary=dict(version='phase1b_jobloss_candidates_v1',
        status='availability_candidates_not_frozen_not_fully_income_audited',
        source_membership_sha256=source_hash,
        current_training_counts=training_counts(training),
        hypothetical_remove_all_candidate_families_from_training=removal_scenarios,
        raw_job_rows=len(raw), unique_job_episodes=len(last),
        stages={k:describe(v) for k,v in stages.items()},by_event_year=years,by_period=periods,
        current_v6_roles_nonexclusive=selected_roles,
        outside_current_training_and_development=describe(no_train_dev),
        outside_training_development_and_six_excluded=describe(no_train_dev_excluded),
        outside_training_development_and_six_excluded_by_period=outside_periods,
        outside_all_current_membership_roles=describe([r for r in chosen if not r['roles']]),
        existing_v6_family_components_merged_by_historical_links=sum(len(v)>1 for v in old_groups.values()),
        existing_v6_components_spanning_train_and_evaluation=sum('training' in v and bool({'phase1_evaluation','phase2_evaluation'}&v) for v in roles.values()),
        income_source_flags_complete=describe([r for r in chosen if r['income_source_flags_complete']]),
        consumption_schema=schema,
        limitations=['Full household income reconstruction pending; six source-presence flags are not income amounts.',
          'One full calendar month without recorded employment is not exact >30 days or active job search.',
          'Historical shared-member/history family components are leakage groups, not statistical independence proof.',
          'Three-year consumption coverage; not KLI five-year balanced employment/event design.',
          'Cohabitation at interviews does not prove constant household composition throughout a reference year.',
          'Event-year interview composition/age can be observed after job loss; genuinely pre-event asset/composition input timing is pending.',
          'Remaining occupation-specific exclusions and complete asset/benefit inputs are not applied.'])
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'candidates.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in chosen))
    dest=ROOT/'docs/evidence/phase1b_jobloss_candidates_v1.json'
    dest.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    assert hashlib.sha256(membership.read_bytes()).hexdigest()==source_hash
    print(json.dumps({k:v for k,v in summary.items() if k!='consumption_schema'},ensure_ascii=False,indent=2))

if __name__=='__main__':
    # Interval edge cases: simultaneous other job, next-month employment,
    # missing dates and a later reemployment after a complete gap month.
    e=dict(jobseq=1,end=24000)
    assert has_clear_month_gap(e,[e,dict(jobseq=2,start=24002,end=None)])
    assert not has_clear_month_gap(e,[e,dict(jobseq=2,start=24001,end=None)])
    assert not has_clear_month_gap(e,[e,dict(jobseq=2,start=None,end=None)])
    assert has_clear_month_gap(e,[e,dict(jobseq=2,start=None,end=23999)])
    main()
