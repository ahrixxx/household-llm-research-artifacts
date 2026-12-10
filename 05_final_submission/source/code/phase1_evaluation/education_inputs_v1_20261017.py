"""Development-only, same-interview education enrichment; no API or target reads.

Build a new input/request version from the frozen current baseline. Never edit
historical cases, prompts or runs. Remove the education field to recover the
original input exactly. Private person/household links never enter requests.
"""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pandas as pd
from core import read_jsonl, sha_file, unique
from coupon_inputs import integer
from phase1_rag_v1 import TASKS
import event_improvements_live_20261016 as previous

ROOT = Path(__file__).resolve().parents[2]
VERSION = 'education_inputs_v1_20261017'
OUT = ROOT / 'outputs/phase1_evaluation_v1' / VERSION
PUBLIC = ROOT / 'docs/evidence/education_inputs_v1_2026_10_17.json'
AUDIT = ROOT / 'docs/evidence/education_information_2026_10_17.json'
STATE = {'1a': 'household_at_2022_interview', '1b': 'household_before_event'}
SCHOOL = {1: '미취학', 2: '무학', 3: '초등학교', 4: '중학교', 5: '고등학교',
          6: '2년제 대학/전문대학', 7: '4년제 대학', 8: '대학원 석사', 9: '대학원 박사'}
PROGRESS = {1: '졸업', 2: '수료', 3: '중퇴', 4: '재학중', 5: '휴학중'}


def education(school_raw, progress_raw, grade_raw, year):
    school, progress, grade = (integer(v, 1) for v in (school_raw, progress_raw, grade_raw))
    school = school if school in SCHOOL else None
    progress = progress if progress in PROGRESS else None
    not_applicable = school in (1, 2)
    # Preserve reported grade even for dropout/leave/completion. It is not a
    # current enrollment flag and is never advanced to the target year.
    return dict(
        observation_year=year, observation_timing='기존 가구 상태와 같은 조사 시점',
        school_level=dict(code=school, label=SCHOOL.get(school, '미확인'),
                          status='observed' if school is not None else 'unknown'),
        completion_status=dict(code=None if not_applicable else progress,
            label='해당 없음' if not_applicable else PROGRESS.get(progress, '미확인'),
            status='not_applicable' if not_applicable else 'observed' if progress is not None else 'unknown'),
        reported_grade=dict(value=None if not_applicable else grade,
            status='not_applicable' if not_applicable else 'observed' if grade is not None else 'unknown'),
        interpretation='학교급·이수 상태·보고 학년을 함께 읽는 조사 당시 정보. 목표연도 재학·진급·졸업을 관측한 값이 아니며, 이 정보만으로 연간 교육비 유무나 금액이 확정되지 않음.')


def enrich_record(record, task, member_education):
    result = deepcopy(record)
    x = result['model_input']; state = x[STATE[task]]
    targets = [x['target_year']] if task == '1a' else x['target_years']
    if not all(state['interview_year'] < y for y in targets):
        raise ValueError('Education must precede every target year')
    indices = [m['member_index'] for m in state['members']]
    if len(set(indices)) != len(indices) or set(indices) != set(member_education):
        raise ValueError('Education/member coverage mismatch')
    for member in state['members']:
        if 'education_at_interview' in member:
            raise ValueError('Refuse double enrichment')
        e = member_education[member['member_index']]
        if e['observation_year'] != state['interview_year']:
            raise ValueError('Education/state observation mismatch')
        member['education_at_interview'] = deepcopy(e)
    restored = deepcopy(result)
    for member in restored['model_input'][STATE[task]]['members']:
        del member['education_at_interview']
    assert restored == record
    return result


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def write_rows(path, rows):
    path.write_text(''.join(json.dumps(r, ensure_ascii=False, allow_nan=False) + '\n' for r in rows))


def verify():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    for path, digest in {**manifest['sources'], **manifest['outputs']}.items():
        if sha_file(path) != digest:
            raise ValueError('Source/output changed: ' + path)
    return manifest


def prepare():
    if OUT.exists() or PUBLIC.exists():
        raise ValueError('Preserve existing version; use verify')
    _, _, frozen_jobs = previous.verify()
    sources = {}

    def record(path):
        path = Path(path); sources[str(path)] = sha_file(path); return path

    for p in (Path(__file__), AUDIT, previous.OUT / 'manifest.json', previous.OUT / 'jobs.jsonl'):
        record(p)
    audit = json.loads(AUDIT.read_text())
    # Code labels were verified in the official workbook during the prior audit.
    assert {int(k): v for k, v in audit['codebook_reference']['school_codes'].items()} == SCHOOL
    assert {int(k): v for k, v in audit['codebook_reference']['progress_codes'].items()} == PROGRESS
    codebook = record(audit['codebook_reference']['path'])
    assert sources[str(codebook)] == audit['sources'][str(codebook)]
    datasets = {}; requested = defaultdict(set)
    for task, count in [('1a', 98), ('1b', 41)]:
        base = ROOT / 'outputs' / TASKS[task]['cases']
        path = record(base / 'development/inputs.jsonl')
        xs = unique(read_jsonl(path)); assert len(xs) == count
        links = {r['case_id']: r for r in read_jsonl(record(base / 'private/linkage_and_quality.jsonl')) if r['case_id'] in xs}
        assert set(links) == set(xs)
        assert all(v['split'] == 'development' for v in links.values())
        assert len({v['family'] for v in links.values()}) == count
        info = {}
        for cid, row in xs.items():
            state = row['model_input'][STATE[task]]; wave = state['interview_year'] - 1997
            link = links[cid]
            if task == '1a':
                hid = int(link['source_households'][str(wave)]); members = link['member_links']
            else:
                nodes = dict(tuple(map(int, n.split(':'))) if isinstance(n, str) else tuple(n) for n in link['household_nodes'])
                hid = int(nodes[wave]); members = link['state_audit']['member_links']
            by_index = {m['member_index']: m['pid'] for m in members}
            assert len(by_index) == len(members)
            info[cid] = (state, wave, hid, by_index); requested[wave].add(hid)
        datasets[task] = (xs, info)
    tables = {}; raw_columns = {}
    for wave, hids in sorted(requested.items()):
        s = f'{wave:02}'; path = record(ROOT / 'data/raw/klips_1_27차_stata' / f'klips{s}h.dta')
        assert sources[str(path)] == audit['sources'][str(path)]
        cols = [f'hhid{s}', f'hwave{s}'] + [f'h{s}{b+slot:04}' for b in (220, 360, 380, 660, 680, 700) for slot in range(1, 16)]
        raw_columns[s] = cols
        with pd.read_stata(path, columns=cols, convert_categoricals=False, chunksize=500) as reader:
            frame = pd.concat([z.loc[z[f'hhid{s}'].isin(hids) & z[f'hwave{s}'].eq(1)] for z in reader])
        assert frame[f'hhid{s}'].is_unique
        tables[wave] = {int(r[f'hhid{s}']): r for r in frame.to_dict('records')}
        assert set(tables[wave]) == hids
    artifacts = {}; reports = {}
    for task, (xs, info) in datasets.items():
        counters = Counter(); enriched = []; provenance = []
        for cid in sorted(xs):
            state, wave, hid, member_links = info[cid]; s = f'{wave:02}'; raw = tables[wave][hid]
            by_member = {}; cohab_enrolled = 0
            for member in state['members']:
                idx = member['member_index']; pid = member_links[idx]
                slots = [i for i in range(1, 16) if integer(raw[f'h{s}{220+i:04}'], 1) == pid]
                assert len(slots) == 1; slot = slots[0]
                assert integer(raw[f'h{s}{360+slot:04}'], 0) == member['age']
                assert integer(raw[f'h{s}{380+slot:04}'], 1) == member['residence']['code']
                variables = [f'h{s}{b+slot:04}' for b in (660, 680, 700)]
                e = education(*(raw[k] for k in variables), state['interview_year'])
                by_member[idx] = e
                counters['members'] += 1
                counters['school_' + e['school_level']['status']] += 1
                counters['completion_' + e['completion_status']['status']] += 1
                counters['grade_' + e['reported_grade']['status']] += 1
                enrolled = e['school_level']['code'] in range(3, 10) and e['completion_status']['code'] == 4
                if enrolled:
                    counters['enrolled_members'] += 1
                    counters['enrolled_grade_' + e['reported_grade']['status']] += 1
                    cohab_enrolled += member['residence']['code'] == 1
                provenance.append(dict(case_id=cid, member_index=idx, pid=pid, hhid=hid,
                    wave=wave, roster_slot=slot, variables=variables,
                    education_at_interview=e))
            counters['households'] += 1
            counters['households_with_cohabiting_enrolled'] += int(cohab_enrolled > 0)
            enriched.append(enrich_record(xs[cid], task, by_member))
        by_id = unique(enriched)
        original = [j for j in frozen_jobs if j['run'] == task and j['key']['condition'] == 'baseline' and j['key']['repeat'] == 0]
        assert len(original) == len(xs) and {j['key']['case_id'] for j in original} == set(xs)
        requests = []; byte_deltas = []
        for job in original:
            cid = job['key']['case_id']; messages = deepcopy(job['messages'])
            payload = json.loads(messages[1]['content']); assert payload['target_household'] == xs[cid]['model_input']
            assert not any(k in payload for k in ('reference_cases', 'literature_notes', 'structured_household_summary'))
            before = deepcopy(payload); payload['target_household'] = by_id[cid]['model_input']
            restored = deepcopy(payload); restored['target_household'] = xs[cid]['model_input']; assert restored == before
            messages[1]['content'] = json.dumps(payload, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
            assert messages[0] == job['messages'][0] and len(messages) == 2
            key = {k: v for k, v in job['key'].items() if k != 'repeat'}
            key['input_variant'] = VERSION
            requests.append(dict(key=key, messages=messages))
            # Canonical UTF-8 byte delta is NOT a token count or price estimate.
            byte_deltas.append(len(json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()) - len(json.dumps(before, ensure_ascii=False, separators=(',', ':')).encode()))
        system = requests[0]['messages'][0]['content']
        assert all(r['messages'][0]['content'] == system for r in requests)
        artifacts[task] = (enriched, requests, provenance, system)
        reports[task] = dict(counts=dict(counters), requests=len(requests),
            system_prompt_sha256=hashlib.sha256(system.encode()).hexdigest(),
            added_utf8_bytes=dict(min=min(byte_deltas), max=max(byte_deltas), mean=sum(byte_deltas)/len(byte_deltas)),
            original_input_roundtrip='PASS all households', same_interview_person_age_residence_join='PASS all members',
            system_prompt_unchanged=True, input_only_education_added=True)
    assert all(sha_file(p) == h for p, h in sources.items())
    OUT.mkdir(parents=True); outputs = {}
    for task, (inputs, requests, provenance, system) in artifacts.items():
        dst = OUT / task; dst.mkdir()
        for name, rows in [('inputs', inputs), ('requests', requests), ('private_provenance', provenance)]:
            p = dst / f'{name}.jsonl'; write_rows(p, rows); outputs[str(p)] = sha_file(p)
        p = dst / 'system_prompt.txt'; p.write_text(system); outputs[str(p)] = sha_file(p)
    result = dict(version=VERSION, status='PREPARED_INPUTS_AND_REQUESTS_NO_GENERATION',
        tasks=reports, sources=sources, outputs=outputs, raw_columns=raw_columns,
        api_calls=0, refits=0, target_values_loaded=False, final_evaluation_accessed=False,
        scope='All development 1A98 and 1B41, current baseline instruction unchanged, education input only.',
        live_launch_prepared=False, repeats=None,
        limitations=['No measured effect before new generations.',
            'Historical education is not target-year enrollment or tuition/scholarship information.',
            'No automatic progression, graduation, zero education costs or student inference from age/employment.',
            'Reported grade retains survey values including dropout/leave; missing is unknown, not zero.',
            'Training/RAG/statistical baselines/final evaluation/phase2 not rebuilt; enriched LLM would have extra fields versus old benchmarks.'])
    write_json(OUT / 'manifest.json', result)
    # Only aggregates and hashes outside ignored outputs; no member/case identifiers.
    write_json(PUBLIC, result)
    verify()
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'verify'])
    args = parser.parse_args()
    result = prepare() if args.command == 'prepare' else verify()
    print(json.dumps(dict(status=result['status'], tasks=result['tasks'], api_calls=0), ensure_ascii=False, indent=2))
