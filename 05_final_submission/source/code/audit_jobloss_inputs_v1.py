"""Local event-input linkage audit; no final RAG serialization or imputation.

Keep Y/Y+1 consumption in a separate outcome file. Read annual income using
each wave's actual schema. Preserve missingness, provenance and job conflicts.
"""
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import pandas as pd

from kr_consumption_validation_data import INCOME_GROUPS, annual_income, digest
from coupon_inputs import amount, conditional_amount, integer
from audit_phase1b_jobloss_candidates_v1 import ITEMS, month
from draft_feature_balanced_split_v4 import sha

ROOT = Path(__file__).resolve().parents[1]
VERSION = 'jobloss_input_linkage_v1'
ALLOCATION = 'joint_allocation_v15_development_resolved'


def read(p):
    return [json.loads(x) for x in p.read_text().splitlines()]


def write(p, rows):
    p.write_text(''.join(json.dumps(r, ensure_ascii=False, allow_nan=False)+'\n' for r in rows))


def num(v):
    return float(v) if v is not None and pd.notna(v) and v >= 0 else None


def historical_income(row, wave, labels):
    """Same six-source policy as current inputs, with historical field coverage."""
    def var(s): return f'h{wave:02}{s:04}'
    specs = {k: (var(flag), [var(s) for s in fields if var(s) in labels])
             for k, (flag, fields) in INCOME_GROUPS.items()}
    if var(2162) in labels:
        specs['transfers'][1].append(var(2162))
    groups = {}
    for name, (flag, fields) in specs.items():
        presence = integer(row.get(flag))
        reasons, skips = [], []
        if presence == 2:
            if any(num(row.get(c)) is not None and num(row[c]) > 0 for c in fields):
                reasons.append('absence_positive_amount_conflict')
            total = 0 if not reasons else None
        elif presence == 1:
            relevant = list(fields)
            if name == 'social_insurance':
                n = integer(row.get(var(2132)), 1)
                if n is None or n > len(fields):
                    reasons.append('invalid_recipient_count')
                else:
                    relevant = fields[:n]
                    if any(num(row.get(c)) is not None and num(row[c]) > 0 for c in fields[n:]):
                        reasons.append('positive_amount_outside_recipient_count')
            vals = []
            for c in relevant:
                v = row.get(c)
                if pd.isna(v) and name in ('transfers', 'other'):
                    vals.append(0); skips.append(c)
                else:
                    vals.append(amount(v)['value_krw'])
            if name == 'transfers':
                for f, a in ((4001, 4002), (4003, 4004)):
                    if var(a) in labels:
                        vals[relevant.index(var(a))] = conditional_amount(row.get(var(f)), row.get(var(a)))['value_krw']
            if not vals or any(v is None for v in vals): reasons.append('missing_or_negative_amount')
            if vals and all(v == 0 for v in vals): reasons.append('present_group_without_positive_amount')
            total = None if reasons else sum(vals)
        else:
            total = None; reasons.append('unknown_presence_flag')
        if name == 'transfers' and presence == 2:
            for f in (4001, 4003):
                if var(f) in labels and integer(row.get(var(f))) == 1:
                    total = None; reasons.append('absent_transfers_with_reported_tax_credit')
        groups[name] = dict(value_krw=total, issues=reasons, source_variables=[flag, *fields],
                            system_missing_subitems_as_zero=skips)
    vals = [g['value_krw'] for g in groups.values()]
    return dict(reference_year=wave+1996, total_krw=sum(vals) if all(v is not None for v in vals) else None,
                components=groups, source_wave=wave)


def setup_allocation():
    base = ROOT/'outputs/joint_allocation_v14_training_income_complete/private'
    out = ROOT/'outputs'/ALLOCATION/'private'
    assert subprocess.run(['git','check-ignore','-q',str(out/'family_roles.jsonl')],cwd=ROOT).returncode == 0
    out.mkdir(parents=True,exist_ok=True)
    hashes = {p.name: sha(p) for p in base.glob('*.jsonl')}
    for p in base.glob('*.jsonl'): (out/p.name).write_bytes(p.read_bytes())
    old_recent = read(ROOT/'outputs/joint_allocation_v12_recent_b/private/development_recent_events.jsonl')
    recent = read(out/'development_recent_events.jsonl')
    lost = {e['family'] for e in old_recent} - {e['family'] for e in recent}
    features = {r['record_id']:r for r in read(ROOT/'outputs/jobloss_allocation_capacity_v5_event_cutoff/private/current_all.jsonl')}
    added = {}
    for e in old_recent:
        if e['family'] in lost: added[e['family']] = features[e['record_id']]
    general = read(out/'development_general.jsonl')+list(added.values())
    assert len(general) == len({r['group_id'] for r in general}) == 159
    event_f = {e['family'] for e in recent+read(out/'development_earlier_events.jsonl')}
    assert len(event_f) == 41 and not event_f & {r['group_id'] for r in general}
    write(out/'development_general.jsonl',general)
    decisions = [dict(family=r['family'], pid=r['pid'], jobseq=r['jobseq'],
                     include=True, detail_reason='unknown', authorization='user_2026_10_07')
                 for r in read(out/'phase1_b.jsonl') if r['exit_reason_code'] is None]
    assert len(decisions) == 1
    write(out/'included_unknown_reason_events.jsonl',decisions)
    assert all(sha(base/n)==h for n,h in hashes.items())
    assert all(sha(out/n)==h for n,h in hashes.items() if n!='development_general.jsonl')
    return out, hashes


def main():
    allocation, allocation_hashes = setup_allocation()
    raw = ROOT/'data/raw/klips_1_27차_stata'
    out = ROOT/'outputs'/VERSION/'private'
    assert subprocess.run(['git','check-ignore','-q',str(out/'event_inputs.jsonl')],cwd=ROOT).returncode == 0
    out.mkdir(parents=True,exist_ok=True)
    original = {(e['pid'],e['jobseq'],e['event_year']):e for e in read(ROOT/'outputs/phase1b_jobloss_candidates_v1/private/candidates.jsonl')}
    cases, unmatched = [], []
    for role, names in [('phase1_b',['phase1_b']), ('development',['development_recent_events','development_earlier_events']),
                        ('training',['training_earlier_candidates','training_recent_events']), ('phase1_a_diagnostic',['phase1_a_recent_events'])]:
        for name in names:
            for e in read(allocation/f'{name}.jsonl'):
                key = (e['pid'],e['jobseq'],e['event_year'])
                if key not in original:
                    unmatched.append(dict(e,audit_role=role,issue='no_original_three_year_consumption_window'))
                    continue
                cases.append(dict(e, household_nodes=original[key]['household_nodes'], audit_role=role))
    hh, people, labels, hashes, schema = {}, {}, {}, {}, {}
    needed_pids = {e['pid'] for e in cases}
    nodes = {n for e in cases for n in e['household_nodes']}
    for w in range(9,28):
        s = f'{w:02}'
        path = raw/f'klips{s}h.dta'
        with pd.read_stata(path,iterator=True) as reader: labs = reader.variable_labels()
        labels[w] = labs
        cols = {f'hhid{s}',f'hwave{s}'} | {c for c in labs if c.startswith('hhid')}
        cols |= {f'h{s}{v:04}' for v in list(range(2101,2192))+[4001,4002,4003,4004,150,2561,2562,2563,2564]+ITEMS}
        cols |= {f'h{s}{v:04}' for v in list(range(221,236))+list(range(361,376))+list(range(421,436))}
        frame = pd.read_stata(path,columns=sorted(cols & labs.keys()),convert_categoricals=False)
        frame = frame.loc[frame[f'hwave{s}'].eq(1)]
        hh[w] = {int(r[f'hhid{s}']):r for r in frame.to_dict('records')}
        pp = raw/f'klips{s}p.dta'
        with pd.read_stata(pp,iterator=True) as reader: plabs = reader.variable_labels()
        pc = ['pid',f'hhid{s}',f'p{s}0107',f'p{s}0108',f'p{s}1701',f'p{s}1703']
        p = pd.read_stata(pp,columns=[c for c in pc if c in plabs],convert_categoricals=False)
        people[w] = {int(r['pid']):r for r in p.loc[p.pid.isin(needed_pids)].to_dict('records')}
        hashes[path.name], hashes[pp.name] = sha(path), sha(pp)
        schema[s] = {f'h{s}{v}':labs.get(f'h{s}{v}') for v in (4001,4002,4003,4004,2162)}
    print('Loaded annual household/person records and historical income schemas.',flush=True)
    fields = ['jobtype','j001','j002','j004','j005','j601','j602','j604','j605','j606','j611','j612','j613','j614',
              'j2302','j2303','j2304','j2305','j2306','j2307','j2308']
    jp = raw/'klips27w.dta'
    jobs = pd.read_stata(jp,columns=['pid','jobseq','jobwave']+fields,convert_categoricals=False)
    jobs = jobs.loc[jobs.pid.isin(needed_pids)].sort_values('jobwave')
    # Missing codes are never carried forward as observed values; preserve zero amounts.
    for c in fields:
        jobs[c] = jobs[c].where(jobs[c]>=0 if c in ('j605','j606','j613','j614') else jobs[c]>0)
    histories = {}
    for w in sorted({e['event_year']-1995 for e in cases}):
        g = jobs.loc[jobs.jobwave<=w].groupby(['pid','jobseq'],sort=False)
        last, conflicts = g[fields].last(), g[fields].nunique().gt(1)
        bypid = defaultdict(list)
        for (pid,seq),r in last.iterrows():
            bypid[int(pid)].append(dict(pid=int(pid),jobseq=int(seq), values=r.to_dict(),
                conflicting_fields=[c for c in fields if conflicts.loc[(pid,seq),c]]))
        histories[w] = bypid
    hashes[jp.name] = sha(jp)
    inputs, targets, counts = [], [], defaultdict(Counter)
    for e in cases:
        y, pid, role = e['event_year'], e['pid'], e['audit_role']
        key = digest(f"{role}:{pid}:{e['jobseq']}:{y}")
        annuals, cons = [], []
        for node in e['household_nodes']:
            ws, hs = node.split(':'); w, hid = int(ws),int(hs); r=hh[w][hid]
            income=historical_income(r,w,labels[w])
            if w in (26,27): assert income['total_krw']==annual_income(r,w)['total_krw']
            annuals.append(dict(household_node=node, income=income,
                person_annual_labor_income_krw=conditional_amount(people[w][pid].get(f'p{w:02}1701'),people[w][pid].get(f'p{w:02}1703'))['value_krw']))
            values={str(s):amount(r[f'h{w:02}{s}'])['value_krw'] for s in ITEMS}
            assert all(v is not None for v in values.values())
            cons.append(dict(reference_year=w+1996,monthly_mean_krw=values))
        assert [a['income']['reference_year'] for a in annuals]==[y-1,y,y+1]
        # State from the interview in the calendar year BEFORE the loss.
        sw=y-1998; person=people[sw].get(pid); state=None
        first=hh[y-1997][int(e['household_nodes'][0].split(':')[1])]
        hid=integer(first.get(f'hhid{sw:02}'),1)
        prior_row=hh[sw].get(hid)
        roster_cohabit=prior_row is not None and any(prior_row.get(f'h{sw:02}{220+i:04}')==pid and prior_row.get(f'h{sw:02}{420+i:04}')==1 for i in range(1,16))
        person_cohabit=person is not None and integer(person.get(f'hhid{sw:02}'),1)==hid and person[f'p{sw:02}0108']==1
        person_conflict=person is not None and (integer(person.get(f'hhid{sw:02}'),1)!=hid or person[f'p{sw:02}0108']!=1)
        if prior_row is not None and not person_conflict and (roster_cohabit or person_cohabit):
            r=hh[sw][hid]
            members=[dict(pid=integer(r.get(f'h{sw:02}{220+i:04}'),1),age=num(r.get(f'h{sw:02}{360+i:04}')))
                     for i in range(1,16) if r.get(f'h{sw:02}{420+i:04}')==1]
            state=dict(source_wave=sw,interview_calendar_year=y-1,household_size=integer(r.get(f'h{sw:02}0150'),1),
                cohabit_members=members,cohabitation_source='person_and_or_household_roster',bank_deposit=conditional_amount(r.get(f'h{sw:02}2561'),r.get(f'h{sw:02}2562')),
                stocks_bonds_trusts=conditional_amount(r.get(f'h{sw:02}2563'),r.get(f'h{sw:02}2564')))
        history=histories[y-1995].get(pid,[])
        job=next((j for j in history if j['jobseq']==e['jobseq']),None)
        assert job is not None
        v=job['values']; end=month(v['j004'],v['j005']); assert end is not None and end//12==y
        assert integer(v['jobtype'])==1
        max_month=(y+1)*12+11
        next_jobs=[]; ambiguity=False
        for j in history:
            if j['jobseq']==e['jobseq']: continue
            start=month(j['values']['j001'],j['values']['j002']); finish=month(j['values']['j004'],j['values']['j005'])
            if start is None:
                if finish is None or finish>end: ambiguity=True
            elif end<start<=max_month:
                if any(c in j['conflicting_fields'] for c in ('j001','j002')): ambiguity=True
                else: next_jobs.append(start)
        nxt=min(next_jobs) if next_jobs else None
        receipt=integer(v['j612']); application=integer(v['j611'])
        bconf=[c for c in job['conflicting_fields'] if c in ('j611','j612','j613','j614')]
        if receipt==1: bs='reported_received'
        elif receipt==2 or application==2: bs='reported_not_received_or_not_applied'
        else: bs='unknown'
        if bconf or (bs=='reported_not_received_or_not_applied' and (num(v['j613']) or 0)>0): bs='conflicting_reports'
        benefit=dict(status=bs,application_code=application,receipt_code=receipt,
            daily_amount_krw=None if num(v['j613']) is None else num(v['j613'])*1000,
            duration_days=num(v['j614']),duration_unit='days',
            unit_source='KLIPS integrated questionnaire I type2 Q23-2/Q23-3, printed pp141-142; wage jobs only',
            severance_actual_krw=None if num(v['j606']) is None else num(v['j606'])*10000,
            conflicting_fields=bconf,not_added_to_household_income=True,
            dated_fields={c:num(v[c]) for c in fields if c.startswith('j230')})
        reemp=dict(status='date_ambiguous' if ambiguity else 'observed_later_start' if nxt is not None else 'no_later_start_observed_in_window',
            first_observed_start_year=None if nxt is None else nxt//12,
            first_observed_start_month=None if nxt is None else nxt%12+1,
            calendar_months_from_exit=None if nxt is None else nxt-end,
            fully_intervening_calendar_months=None if nxt is None else nxt-end-1,
            window_end_year=y+1,uses_job_records_through_wave=y-1995,
            note='Not exact unemployment days or job-search duration; absence of a recorded start is not proof of no reemployment.')
        flags=dict(three_year_income_complete=all(a['income']['total_krw'] is not None for a in annuals),
            pre_and_following_year_income_complete=all(annuals[i]['income']['total_krw'] is not None for i in (0,2)),
            pre_event_calendar_year_state_linked=state is not None,
            pre_event_size_and_deposit_complete=state is not None and state['household_size'] is not None and state['bank_deposit']['value_krw'] is not None,
            individual_labor_income_complete=all(a['person_annual_labor_income_krw'] is not None for a in annuals),
            unknown_detail_reason_included=e['exit_reason_code'] is None)
        rec=dict(case_id=key,family=e['family'],role=role,pid=pid,jobseq=e['jobseq'],event_year=y,
            event_month=end%12+1,involuntary_reason_code=integer(v['j601']),detail_reason_code=e['exit_reason_code'],
            pre_event_consumption=cons[0],annual_income_observations=annuals,pre_event_state=state,
            reemployment=reemp,benefit=benefit,availability=flags)
        assert rec['involuntary_reason_code']==1 and rec['detail_reason_code']!=5
        inputs.append(rec)
        targets.append(dict(case_id=key,role=role,family=e['family'],outcomes=cons[1:]))
        c=counts[role]; c['events']+=1
        for name,ok in flags.items(): c[name]+=int(ok)
        c['benefit_'+bs]+=1; c['reemployment_'+reemp['status']]+=1
        c['benefit_received_with_daily_and_duration_days']+=int(bs=='reported_received' and benefit['daily_amount_krw'] is not None and benefit['duration_days'] is not None)
        c['income_plus_pre_event_size_deposit_complete']+=int(flags['three_year_income_complete'] and flags['pre_event_size_and_deposit_complete'])
    write(out/'event_inputs.jsonl',inputs);write(out/'heldout_consumption_outcomes.jsonl',targets)
    write(out/'unmatched_three_year_window.jsonl',unmatched)
    assert len(inputs)==len(targets)==len({r['case_id'] for r in inputs})
    fs={role:{r['family'] for r in inputs if r['role']==role} for role in counts}
    assert all(not fs[a]&fs[b] for a in fs for b in fs if a!=b)
    for role in counts: counts[role]['families']=len(fs[role])
    summary=dict(version=VERSION,allocation=ALLOCATION,status='LINKAGE_AUDIT_COMPLETE_MISSINGNESS_PRESERVED_NOT_FINAL_RAG',
        development_general=159,development_jobloss=41,unknown_detail_reason_explicitly_included=1,
        by_role={r:dict(c) for r,c in counts.items()},unmatched_windows_by_role=dict(Counter(e['audit_role'] for e in unmatched)),
        household_income_schema_by_wave=schema,raw_sha256=hashes,parent_allocation_sha256=allocation_hashes,
        allocation_output_sha256={p.name:sha(p) for p in allocation.glob('*.jsonl')},
        audit_output_sha256={p.name:sha(p) for p in out.glob('*.jsonl')},code_sha256=sha(Path(__file__)),
        limitations=['No cases dropped or imputed due to missing inputs. Unknown detailed reason explicitly included.',
            'Annual income aggregates retain actual observed irregular receipts; job benefits/severance are not added again.',
            'Missing historical schema tax-credit columns are absent instruments, not missing responses; COVID receipts included where present.',
            'Wage-job benefit duration verified as days in the integrated questionnaire. No annual allocation or re-addition to total household income.',
            'Pre-event state uses prior-calendar-year interview; annual consumption is retrospective, not observed monthly trajectories.',
            'Reemployment dates are job-history observations censored at end of Y+1, not measured search duration.',
            'Final input allowlist, RAG corpus/index and model runs not constructed.'])
    (ROOT/'docs/evidence'/f'{VERSION}.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:summary[k] for k in ('by_role','unmatched_windows_by_role')},ensure_ascii=False,indent=2))


if __name__=='__main__': main()
