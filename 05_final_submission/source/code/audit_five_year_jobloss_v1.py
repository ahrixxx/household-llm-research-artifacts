"""Full-pool five-reference-year audit with a >=30 elapsed-day job gap.

No split reassignment. Missing dates are bounded, not imputed; unknown gaps
are reported separately. Compare the current B cohort against the new audit.
"""
from collections import Counter, defaultdict
from datetime import date
import calendar
import json
from pathlib import Path
import subprocess
import numpy as np
import pandas as pd
from kr_consumption_validation_data import Groups, digest
from audit_jobloss_inputs_v1 import historical_income
from audit_phase1b_jobloss_candidates_v1 import ITEMS
from draft_feature_balanced_split_v4 import sha

ROOT=Path(__file__).resolve().parents[1]
VERSION='five_year_jobloss_capacity_v1'


def read(p):return [json.loads(x) for x in p.read_text().splitlines()]


def pos(x):return int(x) if x is not None and pd.notna(x) and x>0 else None


def bounds(v,prefix,conflicts):
    yc,mc,dc=('j001','j002','j003') if prefix=='start' else ('j004','j005','j006')
    y,m,d=pos(v.get(yc)),pos(v.get(mc)),pos(v.get(dc))
    if not y or not m or not 1900<=y<=2024 or not 1<=m<=12 or {yc,mc}&set(conflicts):return None
    last=calendar.monthrange(y,m)[1]
    if d and 1<=d<=last and dc not in conflicts:return (date(y,m,d),date(y,m,d))
    return (date(y,m,1),date(y,m,last))


def gap_status(e,episodes):
    end=e['end']
    if end is None:return dict(status='unresolved_dates',days_min=None,days_max=None)
    starts=[]
    for j in episodes:
        if j['jobseq']==e['jobseq']:continue
        if j['end'] and j['end'][1]<=end[0]:continue
        if j['start'] and j['start'][0]>end[1]:starts.append(j['start'])
        else:return dict(status='unresolved_or_overlapping_job',days_min=None,days_max=None)
    if not starts:return dict(status='no_later_job_record',days_min=None,days_max=None)
    low=min(s[0] for s in starts);high=min(s[1] for s in starts)
    minimum=(low-end[1]).days;maximum=(high-end[0]).days
    status='at_least_30_days' if minimum>=30 else 'under_30_days' if maximum<30 else 'unresolved_30_day_boundary'
    return dict(status=status,days_min=minimum,days_max=maximum,
                exact=minimum==maximum,next_start_min=low.isoformat(),next_start_max=high.isoformat())


def main():
    raw=ROOT/'data/raw/klips_1_27차_stata'
    src=ROOT/'outputs/joint_allocation_v16_jobloss_income_complete/private'
    roles={r['family']:r['role'] for r in read(src/'family_roles.jsonl')}
    old_b=read(src/'phase1_b.jsonl');old_b_keys={(r['pid'],r['jobseq']):r for r in old_b}
    membership=read(ROOT/'outputs/disjoint_phase2_split_v6/private/membership.jsonl')
    forbidden_rids={r['record_id'] for r in membership if r['split']=='excluded_income_input'}
    hashes={p.name:sha(p) for p in (src/'family_roles.jsonl',src/'phase1_b.jsonl')}
    groups,first_pid,nodes=Groups(),{},set()
    hh,people,labels={},{},{}
    for w in range(1,28):
        s=f'{w:02}';hp=raw/f'klips{s}h.dta'
        with pd.read_stata(hp,iterator=True) as reader:labs=reader.variable_labels()
        labels[w]=labs
        hist=[f'hhid{k:02}' for k in range(1,w+1) if f'hhid{k:02}' in labs]
        roster=[f'h{s}{k:04}' for k in range(221,236) if f'h{s}{k:04}' in labs]
        cols=set(hist+roster+[f'hwave{s}'])
        if w>=9:cols|={f'h{s}{k:04}' for k in list(range(2101,2192))+[4001,4002,4003,4004]+ITEMS}
        frame=pd.read_stata(hp,columns=sorted(cols&labs.keys()),convert_categoricals=False)
        hh[w]={}
        for r in frame.to_dict('records'):
            hid=pos(r.get(f'hhid{s}'))
            if hid is None:continue
            node=f'{s}:{hid}';nodes.add(node);groups.root(node)
            for c in hist:
                if pos(r[c]):groups.join(node,f'{c[-2:]}:{pos(r[c])}')
            for c in roster:
                if pos(r[c]):groups.join(node,first_pid.setdefault(pos(r[c]),node))
            if w>=9 and r[f'hwave{s}']==1:hh[w][hid]=r
        hashes[hp.name]=sha(hp)
        if w>=9:
            pp=raw/f'klips{s}p.dta'
            p=pd.read_stata(pp,columns=['pid',f'hhid{s}',f'p{s}0107',f'p{s}0108'],convert_categoricals=False)
            people[w]={int(r['pid']):r for r in p.to_dict('records')};hashes[pp.name]=sha(pp)
    canonical={}
    for n in sorted(nodes):canonical.setdefault(groups.root(n),n)
    def family(node):return digest('historical-family:'+canonical[groups.root(node)])
    permanent_block={family(n) for n in nodes if n.startswith('27:') and digest(n) in forbidden_rids}
    print('Loaded all household links and five-year input fields.',flush=True)
    fields=['jobtype','j001','j002','j003','j004','j005','j006','j601','j602']
    jp=raw/'klips27w.dta'
    frame=pd.read_stata(jp,columns=['pid','jobseq','jobwave']+fields,convert_categoricals=False).sort_values('jobwave')
    frame[fields]=frame[fields].where(frame[fields]>0);g=frame.groupby(['pid','jobseq'],sort=False)
    last=g[fields].last();conf=g[fields].nunique().gt(1);jobs=defaultdict(list);bykey={}
    for (pid,seq),r in last.iterrows():
        v=r.to_dict();cf=[c for c in fields if conf.loc[(pid,seq),c]]
        j=dict(pid=int(pid),jobseq=int(seq),values=v,conflicts=cf,start=bounds(v,'start',cf),end=bounds(v,'end',cf))
        jobs[int(pid)].append(j);bykey[(int(pid),int(seq))]=j
    hashes[jp.name]=sha(jp)
    # Recheck every currently allocated, already consumption/income-complete event.
    active=[]
    for role,name in [('phase1_b','phase1_b'),('development','development_earlier_events'),('development','development_recent_events'),('training','training_earlier_candidates')]:
        for e in read(src/f'{name}.jsonl'):
            k=(e['pid'],e['jobseq']);j=bykey[k]
            active.append(dict(pid=e['pid'],jobseq=e['jobseq'],family=e['family'],role=role,**gap_status(j,jobs[e['pid']])))
    stage=defaultdict(list);checks=[];income_cache={};full=[]
    for pid,episodes in jobs.items():
        for j in episodes:
            v=j['values'];y=pos(v['j004']);key=(pid,j['jobseq'])
            if pos(v['jobtype'])!=1 or pos(v['j601'])!=1 or pos(v['j602'])==5 or not y or not 2007<=y<=2022:continue
            if {'jobtype','j004','j005','j601'}&set(j['conflicts']):continue
            result=dict(pid=pid,jobseq=j['jobseq'],event_year=y,in_current_b=key in old_b_keys)
            if y>2021:
                result['status']='no_Yplus2_consumption';checks.append(result);continue
            waves=list(range(y-1998,y-1993));pp=[people[w].get(pid) for w in waves]
            if not all(pp) or not all(r[f'p{w:02}0108']==1 for w,r in zip(waves,pp)):
                result['status']='person_not_cohabiting_all_five_waves';checks.append(result);continue
            age=pp[1][f'p{waves[1]:02}0107']
            if pd.isna(age) or not 15<=age<=64:continue
            hs=[pos(r[f'hhid{w:02}']) for w,r in zip(waves,pp)]
            if any(h not in hh[w] for w,h in zip(waves,hs)):
                result['status']='household_not_responding_all_five_waves';checks.append(result);continue
            ns=[f'{w:02}:{h}' for w,h in zip(waves,hs)];fs={family(n) for n in ns}
            if len(fs)!=1:result['status']='family_link_mismatch';checks.append(result);continue
            f=next(iter(fs));role=roles.get(f,'unassigned');result.update(family=f,role=role)
            if f in permanent_block or role=='excluded_jobloss_income':
                result['status']='previously_excluded_family';checks.append(result);continue
            rec=dict(result,household_nodes=ns,exit_reason_code=pos(v['j602']))
            stage['five_year_household_link'].append(rec)
            gap=gap_status(j,episodes);rec['gap']=gap
            if gap['status'] not in ('at_least_30_days','no_later_job_record'):
                result['status']=gap['status'];checks.append(result);continue
            stage['gap_at_least_30_or_no_new_job_observed'].append(rec)
            records=[hh[w][h] for w,h in zip(waves,hs)]
            valid=True
            for w,r in zip(waves,records):
                vals=np.array([r.get(f'h{w:02}{s}',np.nan) for s in ITEMS],dtype=float)
                if not(np.isfinite(vals).all() and (vals>=0).all()):valid=False;break
            if not valid:result['status']='five_year_consumption_incomplete';checks.append(result);continue
            stage['five_year_consumption12_complete'].append(rec)
            incomes=[]
            for w,h,r in zip(waves,hs,records):
                if (w,h) not in income_cache:income_cache[w,h]=historical_income(r,w,labels[w])
                incomes.append(income_cache[w,h])
            if any(i['total_krw'] is None for i in incomes):
                result['status']='five_year_income_incomplete';checks.append(result);continue
            rec['status']='eligible_five_year_data';full.append(rec);checks.append(dict(result,status=rec['status']))
    stage['five_year_consumption_and_income_complete']=full
    def counts(rr):return dict(events=len(rr),families=len({r['family'] for r in rr}))
    current_status={}
    for r in checks:
        if r['in_current_b']:current_status[(r['pid'],r['jobseq'])]=r['status']
    assert len(current_status)==1300
    out=ROOT/'outputs'/VERSION/'private'
    assert subprocess.run(['git','check-ignore','-q',str(out/'eligible_events.jsonl')],cwd=ROOT).returncode==0
    out.mkdir(parents=True,exist_ok=True)
    for name,rows in [('eligible_events',full),('candidate_checks',checks),('current_allocated_gap_recheck',active)]:
        (out/f'{name}.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in rows))
    old_early=read(ROOT/'outputs/jobloss_allocation_capacity_v5_event_cutoff/private/earlier_candidates.jsonl')
    oldkeys={(r['pid'],r['jobseq']) for r in old_early}
    byrole={r:counts([e for e in full if e['role']==r]) for r in sorted({e['role'] for e in full})}
    summary=dict(version=VERSION,status='FIVE_YEAR_CAPACITY_AUDIT_NO_REALLOCATION',
        event_years=[2007,2021],consumption_reference_years=[2005,2023],
        stages={s:counts(rr) for s,rr in stage.items()},eligible_by_current_role=byrole,
        eligible_by_year={str(y):counts([e for e in full if e['event_year']==y]) for y in range(2007,2022)},
        current_b_status_counts=dict(Counter(current_status.values())),
        current_allocated_gap_recheck={role:dict(Counter(e['status'] for e in active if e['role']==role)) for role in sorted({e['role'] for e in active})},
        eligible_events_not_in_previous_full_calendar_month_pool=sum((e['pid'],e['jobseq']) not in oldkeys for e in full),
        day_30_rule='Elapsed days between termination date and next job start must be >=30; same-date endpoint difference, not a count of full jobless dates. Month bounds allowed only if minimum>=30. No later job record tracked separately.',
        date_completeness_current_b=dict(valid_unconflicted_exit_day=sum(bykey[k]['end'] is not None and bykey[k]['end'][0]==bykey[k]['end'][1] for k in old_b_keys)),
        raw_and_membership_sha256=hashes,code_sha256=sha(Path(__file__)),
        output_sha256={p.name:sha(p) for p in out.glob('*.jsonl')},
        limitations=['Five-year consumption and annual household-income completeness, not final RAG readiness or asset/benefit completeness.',
            'No two-year same-job tenure restriction imposed. Current baseline age definition retained at Y-1 reference-year survey.',
            'Cohabitation checked at five interview waves; not proof of continuous household membership between interviews.',
            'Unknown/overlapping dates not accepted in confirmed gap pool. Absence of later job record is not proof of no unrecorded employment.',
            'Latest cumulative history used for retrospective eligibility, not an input to forecast future employment.',
            'Permanent six-family exclusions and v16 excluded jobloss-income families respected; existing split preserved.',
            'New date-based gap test can admit >=30-day spells excluded by previous entire-next-calendar-month screen.'])
    (ROOT/'docs/evidence'/f'{VERSION}.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:summary[k] for k in ('stages','eligible_by_current_role','current_b_status_counts','current_allocated_gap_recheck','eligible_events_not_in_previous_full_calendar_month_pool')},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
