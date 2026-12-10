"""Prepare both full-development wordings with whitespace-only JSON compaction.

Keeps original files immutable. No table encoding, field deletion, live calls,
consumption labels, or implicit budget authorization. Optional synthetic run.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
from statistics import mean

from core import CONDITIONS
from phase1_rag_v1 import ROOT, read_jsonl, sha_file
import phase1_llm_v1 as old
import spending_median_v5 as median
import input_facts_v1 as facts
import pooled_runner_v2 as pool
from full_development_preflight_20261014 import OUT as SOURCE, PILOT
from full_development_pool_v2 import SyntheticTransport

OUT=ROOT/'outputs/phase1_evaluation_v1/full_two_wording_summary_compact_20261014'


def compact_messages(source, task, wording):
    messages=deepcopy(source)
    messages[0]['content']=median.system_prompt(task,wording)
    messages=facts.enhanced_messages(messages)
    before=json.loads(messages[1]['content'])
    messages[1]['content']=json.dumps(before,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    # Type/string content, all fields and object/array order survive JSON roundtrip.
    assert json.dumps(json.loads(messages[1]['content']),ensure_ascii=False,allow_nan=False)==json.dumps(before,ensure_ascii=False,allow_nan=False)
    return messages


def prepare():
    if OUT.exists():raise ValueError('Preserve existing preparation; choose a new version')
    source_report=json.loads((SOURCE/'preflight.json').read_text())
    report=dict(status='TWO_WORDINGS_PREPARED_COMPACT_CANDIDATE_NO_LIVE_CALLS',
                generation_calls=0,wordings=['original','paraphrase'],repeats=5,
                conditions=list(CONDITIONS),thinking='enabled/high',concurrency=4,max_output_tokens=16384,
                input_variant='input_summary_compact_json',format_adoption='candidate_not_user_frozen',
                format='JSON whitespace outside strings removed; all fields and ordering retained; no tables',
                llm_comprehension_tested=False,development_target_files_read=False,final_target_files_read=False,
                source_preflight_sha256=sha_file(SOURCE/'preflight.json'),runs={},b_sizes={})
    OUT.mkdir(parents=True)
    for task,n in [('1a',98),('1b',41)]:
        src=SOURCE/'prepared'/f'{task}_original'
        m=json.loads((src/'manifest.json').read_text())
        assert sha_file(src/'manifest.json')==source_report['tasks'][task]['variants']['original']['manifest_sha256']
        assert sha_file(src/'requests.jsonl')==m['requests_sha256']
        rows=read_jsonl(src/'requests.jsonl')
        assert len(rows)==n*3
        users={};systems={}
        for wording in report['wordings']:
            name=f'{task}_{wording}'
            values=[];measurements={c:[] for c in CONDITIONS}
            for row in rows:
                r=deepcopy(row);r['messages']=compact_messages(row['messages'],task,wording)
                assert r['key']==row['key']
                decoded=json.loads(r['messages'][1]['content'])
                summary=decoded.pop('input_summary')
                original=json.loads(row['messages'][1]['content'])
                assert decoded==original and summary==facts.summary(original['target_household'])
                values.append(r)
                regular=facts.enhanced_messages([dict(role='system',content=median.system_prompt(task,wording)),row['messages'][1]])
                measurements[row['key']['condition']].append([
                    sum(len(x['content'].encode()) for x in regular),
                    sum(len(x['content'].encode()) for x in r['messages'])])
            users[wording]=[r['messages'][1] for r in values]
            systems[wording]=values[0]['messages'][0]['content']
            # The established information treatment is unchanged in both wordings.
            for cid in {r['key']['case_id'] for r in values}:
                group={r['key']['condition']:json.loads(r['messages'][1]['content']) for r in values if r['key']['case_id']==cid}
                assert set(group)==set(CONDITIONS)
                assert 'reference_cases' not in group['baseline'] and 'literature_notes' not in group['baseline']
                assert 'literature_notes' not in group['rag']
                assert group['rag']['reference_cases']==group['rag_kli']['reference_cases']
                assert len(group['rag']['reference_cases'])==5
                assert len({old.digest(g['input_summary']) for g in group.values()})==1
            dst=OUT/'prepared'/name;dst.mkdir(parents=True)
            old.write_jsonl(dst/'requests.jsonl',values)
            shutil.copyfile(src/'retrieval.jsonl',dst/'retrieval.jsonl')
            manifest=deepcopy(m)
            sizes=[len(json.dumps(r['messages'],ensure_ascii=False).encode()) for r in values]
            manifest.update(status=report['status'],wording=wording,input_variant=report['input_variant'],
                            prompt_version='v5_kli_v2_summary_compact_two_wording_v1',
                            requests_sha256=sha_file(dst/'requests.jsonl'),
                            system_prompt_sha256=hashlib.sha256(systems[wording].encode()).hexdigest(),
                            message_utf8_bytes=dict(max=max(sizes),mean=mean(sizes)),
                            parent_manifest_sha256=sha_file(src/'manifest.json'))
            manifest['code_sha256'][str(Path(__file__).resolve())]=sha_file(Path(__file__))
            old.write_json(dst/'manifest.json',manifest)
            report['runs'][name]=dict(households=n,requests=len(values),planned_calls=len(values)*5,
                                     manifest_sha256=sha_file(dst/'manifest.json'),
                                     lossless_checks=len(values),
                                     conservative_first_attempt_reservation_usd=sum((b+1024)*.3+16384*1.2 for b in sizes)*5/1e6)
            if task=='1b' and wording=='original':
                report['b_sizes']={c:dict(summary_bytes=mean(x[0] for x in vs),compact_bytes=mean(x[1] for x in vs),
                                        reduction_pct=100*(1-sum(x[1] for x in vs)/sum(x[0] for x in vs))) for c,vs in measurements.items()}
        assert users['original']==users['paraphrase']
        assert systems['original'].splitlines()[2:]==systems['paraphrase'].splitlines()[2:]
        assert systems['original'].splitlines()[:2]!=systems['paraphrase'].splitlines()[:2]
    report['planned_calls']=sum(r['planned_calls'] for r in report['runs'].values())
    assert report['planned_calls']==4170
    report['max_attempts']=report['planned_calls']*5
    report['all_wording_pairs_identical_household_data']=True
    old.write_json(OUT/'plan.json',report)
    old.write_json(ROOT/'docs/evidence/full_two_wording_compact_2026_10_14.json',report)
    return report


def offline():
    report=json.loads((OUT/'plan.json').read_text())
    preps={name:OUT/'prepared'/name for name in report['runs']}
    for name,path in preps.items():
        if sha_file(path/'manifest.json')!=report['runs'][name]['manifest_sha256']:
            raise ValueError('Preparation changed')
    s=json.loads((PILOT/'epochs/output16384_v2/1a_pilot_original_settings.json').read_text())
    s.update(max_calls=20850,max_cost_usd=100000,_note='OFFLINE SYNTHETIC ONLY; not live budget authorization')
    return pool.run_pool(OUT/'offline',preps,s,SyntheticTransport,SyntheticTransport.identity)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['prepare','offline'])
    a=p.parse_args()
    print(json.dumps(prepare() if a.command=='prepare' else offline(),ensure_ascii=False,indent=2))
