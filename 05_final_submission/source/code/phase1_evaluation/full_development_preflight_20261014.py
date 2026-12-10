"""Prepare all A98/B41 inputs and audit retrieval without development targets.

Preserves the original pilot and comparison rules. Builds original and
summary-enhanced candidates, not two newly authorized live experiments.
"""
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import numpy as np

from core import DEFAULT_CPI, cpi
from phase1_rag_v1 import ROOT, ITEMS, load_task, read_jsonl, sha_file
import phase1_llm_v1 as old
import spending_median_v5 as median
import input_facts_v1 as facts

OUT = ROOT/'outputs/phase1_evaluation_v1/full_development_preflight_20261014'
PILOT = ROOT/'outputs/phase1_evaluation_v1/pilot_two_part_median_v5_kli_v2_cap70'


def income_directions(x, d):
    anchor = facts.history(x)[-1]['income']
    base = d(anchor['total_krw'], anchor['reference_year'])
    return [facts.direction(d(r['total_krw'], r['reference_year']), base) for r in facts.incomes(x)]


def retrieval_audit(rows, retrieval):
    d = cpi()
    counts = Counter()
    income_agreements, coverage = [], []
    per_query = []
    for r in rows:
        if r['key']['condition'] != 'rag':
            continue
        p = json.loads(r['messages'][1]['content'])
        x, refs = p['target_household'], p['reference_cases']
        anchor = facts.history(x)[-1]['consumption']['items']
        refanchors = [facts.history(z['input'])[-1]['consumption']['items'] for z in refs]
        mismatch = 0
        for item in ITEMS:
            if anchor[item] == 0:
                counts['query_past_zero_item_cells'] += 1
                no_match = all(v[item] > 0 for v in refanchors)
                counts['past_zero_cells_all_five_neighbors_past_positive'] += no_match
                mismatch += no_match
        dirs = income_directions(x, d)
        agreement = np.mean([a == b for z in refs for a, b in zip(dirs, income_directions(z['input'], d))])
        income_agreements.append(float(agreement))
        hits = retrieval[r['key']['case_id']]['hits']
        coverage += [z['compared_weight']/15 for z in hits]
        record = dict(case_id=r['key']['case_id'], past_zero_without_matching_neighbor=mismatch,
                      real_income_direction_agreement=float(agreement),
                      compared_weight_fractions=[z['compared_weight']/15 for z in hits])
        if 'supplied_realized_jobloss_path' in x:
            status = x['supplied_realized_jobloss_path']['employment_path']['status']
            matches = sum(z['input']['supplied_realized_jobloss_path']['employment_path']['status'] == status for z in refs)
            counts['queries_no_neighbor_with_same_reemployment_status'] += matches == 0
            record['same_reemployment_status_neighbors'] = matches
        per_query.append(record)
    return dict(queries=len(per_query), **counts,
                real_income_direction_agreement_mean=float(np.mean(income_agreements)),
                compared_weight_fraction_min=float(min(coverage)),
                compared_weight_fraction_mean=float(np.mean(coverage)),
                interpretation='Input-only descriptive diagnostics; no new weights, filters, cutoffs, or outcome-based selection.'), per_query


def build():
    if OUT.exists():
        raise ValueError('Preserve this snapshot; use a new version for changes')
    OUT.mkdir(parents=True)
    guide_path = median.PROMPTS/'kli_application_guidance_v2_approved.txt'
    literature = old.APPROVED_KLI+'\n\n'+guide_path.read_text().strip()
    original_hashes = {str(p): sha_file(p) for p in PILOT.rglob('*') if p.is_file()}
    report = dict(status='FULL_DEVELOPMENT_OFFLINE_PREFLIGHT', generation_calls=0,
                  final_targets_accessed=False, development_targets_accessed=False,
                  reasoning_effort='high', workers=4, output_cap=16384, repeats=5,
                  variants_are_alternatives_not_cumulative_authorization=True, tasks={})
    probes, answers = [], []
    for task, n in [('1a',98),('1b',41)]:
        raw = OUT/'source_preparation'/task
        m = old.prepare(task, 'development', old.CONDITIONS, cpi_path=DEFAULT_CPI, out_dir=raw)
        data = load_task(task)
        inputs = read_jsonl(data['base']/'development/inputs.jsonl')
        assert len(inputs) == n and len({data['families'][r['case_id']] for r in inputs}) == n
        train_families = {data['families'][r['case_id']] for r in data['corpus']}
        assert not train_families & {data['families'][r['case_id']] for r in inputs}
        rows = read_jsonl(raw/'requests.jsonl')
        retrieval = {r['case_id']:r for r in read_jsonl(raw/'retrieval.jsonl')}
        for record in retrieval.values():
            ids = [h['case_id'] for h in record['hits']]
            assert len(ids) == len({data['families'][i] for i in ids}) == 5
            assert all(data['splits'][i] == 'training' for i in ids)
        for r in rows:
            r['messages'][0]['content'] = median.system_prompt(task)
            p = json.loads(r['messages'][1]['content'])
            if r['key']['condition'] == 'rag_kli':
                p['literature_notes'] = literature
                r['messages'][1]['content'] = json.dumps(p, ensure_ascii=False, allow_nan=False)
        # Rebuilt retrieval agrees with all previously exposed pilot households.
        pilot = read_jsonl(PILOT/'prepared'/f'{task}_pilot_original'/'requests.jsonl')
        bykey = {old.digest(r['key']):r for r in rows}
        for r in pilot:
            assert r == bykey[old.digest(r['key'])]
        audit, private = retrieval_audit(rows, retrieval)
        old.write_jsonl(OUT/f'{task}_retrieval_diagnostics_private.jsonl', private)
        for x in inputs:
            expected = facts.facts(x['model_input'])
            probes.append(dict(key=dict(task=task, split='development', case_id=x['case_id']),
                               messages=facts.probe_messages(x['model_input'])))
            answers.append(dict(key=probes[-1]['key'], expected=expected))
            assert all(facts.score_probe(json.dumps(expected), expected)['fields_correct'].values())
        variants = {}
        for variant in ('original','input_summary'):
            dst = OUT/'prepared'/f'{task}_{variant}'
            dst.mkdir(parents=True)
            values = deepcopy(rows)
            if variant == 'input_summary':
                for r in values:
                    before = json.loads(r['messages'][1]['content'])
                    r['messages'] = facts.enhanced_messages(r['messages'])
                    after = json.loads(r['messages'][1]['content'])
                    assert after.pop('input_summary') == facts.summary(before['target_household'])
                    assert after == before
            # Exact target summary shared across all arms; same examples in RAG/KLI.
            for x in inputs:
                group = [json.loads(r['messages'][1]['content']) for r in values if r['key']['case_id']==x['case_id']]
                assert len(group)==3 and all(g['target_household']==x['model_input'] for g in group)
                assert 'reference_cases' not in group[0]
                assert group[1]['reference_cases']==group[2]['reference_cases']
                assert all('literature_notes' not in g for g in group[:2]) and group[2]['literature_notes']==literature
                if variant=='input_summary':
                    assert group[0]['input_summary']==group[1]['input_summary']==group[2]['input_summary']
            old.write_jsonl(dst/'requests.jsonl',values)
            shutil.copyfile(raw/'retrieval.jsonl',dst/'retrieval.jsonl')
            sizes = [len(json.dumps(r['messages'],ensure_ascii=False).encode())+1024 for r in values]
            cost = sum((b*.3+16384*1.2)/1e6 for b in sizes)*5
            manifest=deepcopy(m)
            manifest.update(status='PREPARED_OFFLINE_NO_NEW_LIVE_AUTHORIZATION',
                            output_schema=median.VERSION, decision_rule=median.RULE, wording='original',
                            input_variant=variant, prompt_version='v5_kli_v2_'+variant,
                            requests_sha256=sha_file(dst/'requests.jsonl'),
                            system_prompt_sha256=hashlib.sha256(values[0]['messages'][0]['content'].encode()).hexdigest(),
                            retrieval_file_sha256=sha_file(dst/'retrieval.jsonl'))
            manifest['sources'][str(DEFAULT_CPI)]=sha_file(DEFAULT_CPI)
            manifest['prompt_files_sha256']={str(p):sha_file(p) for p in [median.PROMPTS/'common_v5_two_part_median.txt',median.PROMPTS/f'task_{task}_v5_two_part_median.txt',old.PROMPT_FILES['consumption_items'],old.PROMPT_FILES['kli_approved'],guide_path]}
            manifest['code_sha256']={str(p):sha_file(p) for p in [Path(__file__),Path(facts.__file__),Path(median.__file__)]}
            old.write_json(dst/'manifest.json',manifest)
            variants[variant]=dict(requests=len(values),planned_calls=len(values)*5,max_attempts=len(values)*25,
                                   conservative_reservation_usd_first_attempts=cost,
                                   conservative_reservation_usd_all_five_attempts=cost*5,
                                   input_bound_max_bytes=max(sizes),
                                   manifest_sha256=sha_file(dst/'manifest.json'))
        report['tasks'][task]=dict(households=n,variants=variants,retrieval=audit,
                                  old_pilot_requests_exactly_reproduced=len(pilot),
                                  input_summary_lossless_checks=n*3)
    old.write_jsonl(OUT/'comprehension_requests.jsonl',probes)
    old.write_jsonl(OUT/'comprehension_answers_private.jsonl',answers)
    report['comprehension']=dict(requests=len(probes),llm_responses=0,
        note='Original target input only; expected answers kept separate, no prediction/chain-of-thought requested. Offline self-check is not LLM comprehension evidence.')
    report['prices']=dict(input=.3,output=1.2,per_tokens=1000000,as_of='2026-10-12 stored pilot rates',
                          note='Conservative byte reservation, not actual billing; recheck rates and approve full-run scope before live.')
    report['one_wording_calls']=sum(v['variants']['original']['planned_calls'] for v in report['tasks'].values())
    report['two_wordings_calls']=report['one_wording_calls']*2
    assert original_hashes == {p:sha_file(p) for p in original_hashes}
    report['frozen_pilot_files_unchanged']=True
    old.write_json(OUT/'preflight.json',report)
    old.write_json(ROOT/'docs/evidence/full_development_preflight_2026_10_14.json',report)
    return report


if __name__=='__main__':
    print(json.dumps(build(),ensure_ascii=False,indent=2))
