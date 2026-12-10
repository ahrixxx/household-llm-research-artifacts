"""Add dated member earnings to local phase-1 inputs and training RAG, never call APIs.

Keep source case IDs, assignment and outcomes. Allocation changes are separate.
Only read personal income columns and private household/member linkage. Target
files are byte-copied, not opened for choosing features, samples or settings.
"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import shutil

import pandas as pd
from coupon_inputs import conditional_amount, integer
from build_phase1a_cases_v1 import read, write, jsave, assert_safe_input as safe_a
from build_phase1b_cases_v1 import assert_safe_input as safe_b
from draft_feature_balanced_split_v4 import sha

ROOT = Path(__file__).resolve().parents[1]
VERSION = 'phase1_member_earnings_v2_2026_10_12'
CONFIG = {
    '1a': ('phase1a_consumption12_cases_v1', 'phase1a_consumption12_cases_v2_member_earnings', 'general_cases.jsonl'),
    '1b': ('phase1b_consumption12_cases_v1', 'phase1b_consumption12_cases_v2_member_earnings', 'jobloss_cases.jsonl'),
}
CONTRACT = {
    'version': VERSION,
    'annual': 'A:2022; B:Y-2,Y-1; personal after-tax annual labor income, all jobs, nominal KRW/year',
    'monthly': 'Main wage job at household-state interview (A:2022,B:Y-1), reported after-tax monthly wage, nominal KRW/month',
    'linkage': 'Same PID and expected household at the source survey; no global IDs exposed in model input',
    'missing': 'Missing respondent/household mismatch/unknown flag/conflict stays null; explicit no-income may be zero',
    'interpretation': 'Annual earnings are not salary of the displayed occupation; snapshot main job is not proven to be the later lost job',
    'accounting': 'Components of supplied household income, never added again or forced to reconcile',
    'future_personal_income': 'Not added; existing realized household-income conditions unchanged',
}


def money(row, wave, flag, value, reference_year, expected_household):
    s = f'{wave:02}'
    mismatch = row is not None and integer(row.get(f'hhid{s}'), 1) != expected_household
    if row is None or mismatch:
        val = dict(value_krw=None, basis='unknown', reason='household_link_mismatch' if mismatch else 'person_record_missing')
    else:
        val = conditional_amount(row.get(f'p{s}{flag}'), row.get(f'p{s}{value}'))
    return dict(reference_year=reference_year, survey_year=wave+1997,
                amount_krw=val['value_krw'], status=val['basis'], missing_reason=val['reason'])


def annual(row, wave, expected_household):
    return dict(money(row,wave,1701,1703,wave+1996,expected_household),
                unit='nominal_KRW_per_year', definition='personal_after_tax_labor_income_all_jobs')


def monthly(row, wave, expected_household):
    v = money(row,wave,1641,1642,wave+1997,expected_household)
    if row is not None and integer(row.get(f'hhid{wave:02}'),1)==expected_household:
        employed = integer(row.get(f'p{wave:02}0201'),1)
        kind = integer(row.get(f'p{wave:02}0211'),1)
        if employed != 1 or kind != 1:
            v.update(amount_krw=None, status='not_applicable' if employed==2 or (employed==1 and kind in (2,3)) else 'unknown',
                     missing_reason='not_a_current_wage_job' if employed==2 or (employed==1 and kind in (2,3)) else 'employment_status_unknown')
    return dict(v,unit='nominal_KRW_per_month',definition='main_wage_job_after_tax_monthly_pay_at_interview')


class PersonalData:
    def __init__(self):
        self.rows = {}; self.sources = {}; self.columns = {}

    def get(self,wave):
        if wave not in self.rows:
            s=f'{wave:02}'; path=ROOT/'data/raw/klips_1_27차_stata'/f'klips{s}p.dta'
            with pd.read_stata(path,iterator=True) as r: labels=r.variable_labels()
            fields=['pid',f'hhid{s}']+[f'p{s}{x}' for x in ('0201','0211','1641','1642','1701','1703')]
            assert all(k in labels for k in fields)
            assert '세후' in labels[f'p{s}1703'] and '연간' in labels[f'p{s}1703']
            assert '월평균임금' in labels[f'p{s}1642']
            frame=pd.read_stata(path,columns=fields,convert_categoricals=False)
            assert frame.pid.is_unique
            self.rows[wave]={int(r['pid']):r for r in frame.to_dict('records')}
            self.sources[str(path.relative_to(ROOT))]=sha(path)
            self.columns[s]=fields
        return self.rows[wave]


def enrich(task,x,link,data):
    x=deepcopy(x)
    state=x['household_at_2022_interview' if task=='1a' else 'household_before_event']
    state_wave=state['interview_year']-1997
    if task=='1a':
        member_links=link['member_links']
        households={int(w):h for w,h in link['source_households'].items()}
        annual_waves=[26]
    else:
        member_links=link['state_audit']['member_links']
        households={int(w):int(h) for w,h in (n.split(':') if isinstance(n,str) else n for n in link['household_nodes'])}
        annual_waves=[state_wave,state_wave+1]
    people={r['member_index']:r['pid'] for r in member_links}
    assert len(people)==len(state['members'])
    for m in state['members']:
        pid=people[m['member_index']]
        m['personal_earnings']={
            'annual_after_tax_labor_income': [annual(data.get(w).get(pid),w,households[w]) for w in annual_waves],
            'main_job_monthly_pay_at_interview': monthly(data.get(state_wave).get(pid),state_wave,households[state_wave]),
        }
        if task=='1b':
            m['is_observed_jobloss_member']=m['member_index']==x['supplied_realized_jobloss_path']['person_member_index']
    if task=='1b':assert sum(m['is_observed_jobloss_member'] for m in state['members'])==1
    (safe_a if task=='1a' else safe_b)(x)
    return x


def build(task,data):
    parent_name,out_name,rag_name=CONFIG[task]
    parent=ROOT/'outputs'/parent_name;out=ROOT/'outputs'/out_name
    if out.exists():raise ValueError(f'Immutable output exists: {out}')
    manifest=json.loads((parent/'manifest.json').read_text())
    for name,digest in manifest.get('files_sha256',manifest.get('file_sha256')).items():assert sha(parent/name)==digest
    links=read(parent/'private/linkage_and_quality.jsonl');by={r['case_id']:r for r in links}
    packets={};stats={};indexes={}
    for split in ('training','development','evaluation'):
        inputs=read(parent/split/'inputs.jsonl');counter=Counter();new=[]
        for r in inputs:
            x=enrich(task,r['model_input'],by[r['case_id']],data)
            state=x['household_at_2022_interview' if task=='1a' else 'household_before_event']
            for m in state['members']:
                counter['member_records']+=1
                pe=m['personal_earnings']
                for a in pe['annual_after_tax_labor_income']:
                    counter['annual_records']+=1;counter['annual_'+a['status']]+=1
                counter['monthly_'+pe['main_job_monthly_pay_at_interview']['status']]+=1
                if m.get('is_observed_jobloss_member'):
                    counter['jobloss_members']+=1
                    counter['jobloss_prior_year_annual_known']+=int(pe['annual_after_tax_labor_income'][-1]['amount_krw'] is not None)
            new.append(dict(case_id=r['case_id'],model_input=x))
        packets[split]=new;stats[split]=dict(cases=len(new),**counter)
        indexes[split]={r['case_id']:r['model_input'] for r in new}
    # Read outcomes only for the already-existing TRAINING RAG corpus.
    rag=read(parent/'rag'/rag_name)
    assert len(rag)==len(indexes['training'])
    for r in rag:r['model_input']=indexes['training'][r['case_id']]
    out.mkdir(parents=True)
    for split,rows in packets.items():
        write(out/split/'inputs.jsonl',rows)
        shutil.copyfile(parent/split/'targets.jsonl',out/split/'targets.jsonl')
        assert sha(parent/split/'targets.jsonl')==sha(out/split/'targets.jsonl')
    shutil.copytree(parent/'private',out/'private')
    write(out/'rag'/rag_name,rag)
    schema=json.loads((parent/'schema.json').read_text())
    schema.update(version=out_name,member_earnings=CONTRACT)
    jsave(out/'schema.json',schema)
    report=dict(version=out_name,contract=CONTRACT,parent_manifest_sha256=sha(parent/'manifest.json'),
                by_split=stats,raw_sources_sha256=data.sources.copy(),personal_columns=data.columns.copy(),
                case_ids_preserved=True,targets_byte_identical=True,external_calls=0,
                shared_with_1a_evaluation_families=0,
                files_sha256={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()},
                code_sha256=sha(Path(__file__)))
    jsave(out/'manifest.json',report)
    return report


def main():
    data=PersonalData();reports={}
    for task,(_,name,_) in CONFIG.items():
        out=ROOT/'outputs'/name
        if out.exists():
            # Resume only a fully written, unchanged artifact; never overwrite.
            report=json.loads((out/'manifest.json').read_text())
            assert report['contract']==CONTRACT
            for path,digest in report['files_sha256'].items():assert sha(out/path)==digest
            for path,digest in report['raw_sources_sha256'].items():assert sha(ROOT/path)==digest
            reports[task]=report
        else:reports[task]=build(task,data)
    families={}
    for task,(_,name,_) in CONFIG.items():
        rows=read(ROOT/'outputs'/name/'private/linkage_and_quality.jsonl')
        families[task]={s:{r['family'] for r in rows if r['split']==s} for s in ('training','development','evaluation')}
    train=families['1a']['training']|families['1b']['training']
    dev=families['1a']['development']|families['1b']['development']
    evaluation=families['1a']['evaluation']|families['1b']['evaluation']
    assert not train&dev and not train&evaluation and not dev&evaluation
    overlap=families['1a']['evaluation']&families['1b']['evaluation'];assert len(overlap)==0
    policy={r['family'] for r in read(ROOT/'data/allocated/v17_snapshot_2026_10_08/phase2_cases.jsonl')}
    assert not policy&(train|dev|evaluation)
    for path,digest in data.sources.items():assert sha(ROOT/path)==digest
    report=dict(version=VERSION,tasks={k:{f:v for f,v in r.items() if f not in ('files_sha256','raw_sources_sha256','personal_columns')} for k,r in reports.items()},
                unique_evaluation_families=len(evaluation),shared_a_b_evaluation_families=len(overlap),
                train_development_evaluation_leakage=0,phase2_overlap=0,external_calls=0)
    jsave(ROOT/'docs/evidence'/f'{VERSION}.json',report)
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
