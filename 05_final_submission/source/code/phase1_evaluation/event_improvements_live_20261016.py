"""Authorized final-candidate experiment: 1390 consumption + 82 timing draws.

One new USD50 operational cap, four slots, immutable journals; never retry an
unknown transport outcome. Factually wrong probe answers are scored, not retried.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import threading

import core
from phase1_rag_v1 import ROOT, sha_file, read_jsonl
import phase1_llm_v1 as old
import pooled_runner_v4 as pool
import spending_median_v5 as median
from deepseek_observable_transport_v1 import DeepSeekTransport
from full_two_wording_live_v1 import load_key
from full_development_pool_v2 import SyntheticTransport
from event_improvements_mixed_pool_20261016 import MixedRun, parse_probe

OUT = ROOT/'outputs/phase1_evaluation_v1/event_improvements_live_20261016'
SOURCE = ROOT/'outputs/phase1_evaluation_v1/event_improvements_20261015'
PRIOR = ROOT/'outputs/phase1_evaluation_v1/full_two_wording_summary_compact_20261014/epochs/continuous_recovery_v3/settings.json'


def prepare():
    if OUT.exists():
        raise ValueError('Already prepared; verify or run the same directory')
    report = json.loads((SOURCE/'plan.json').read_text())
    hashes = {str(SOURCE/'plan.json'): sha_file(SOURCE/'plan.json'), str(PRIOR):sha_file(PRIOR)}
    groups = {}
    for task, count in [('1a',98),('1b',41)]:
        name = f'step3_distribution_{task}_original'
        p = SOURCE/'prepared'/name
        m = json.loads((p/'manifest.json').read_text())
        assert sha_file(p/'manifest.json') == report['runs'][name]['manifest_sha256']
        assert sha_file(p/'requests.jsonl') == m['requests_sha256']
        assert sha_file(p/'retrieval.jsonl') == m['retrieval_file_sha256']
        assert m['split']=='development' and m['output_schema']==median.VERSION and m['decision_rule']==median.RULE
        for field in ('sources','code_sha256','prompt_files_sha256'):
            hashes.update(m.get(field,{}))
        for fn in ('manifest.json','requests.jsonl','retrieval.jsonl'):
            hashes[str(p/fn)] = sha_file(p/fn)
        rows = [r for r in read_jsonl(p/'requests.jsonl') if r['key']['condition'] in ('baseline','rag')]
        assert len(rows)==count*2 and len({r['key']['case_id'] for r in rows})==count
        assert all(r['key']['task']==task and r['key']['split']=='development' for r in rows)
        groups[task] = [dict(key=dict(r['key'],repeat=rep),messages=r['messages']) for rep in range(5) for r in rows]
    probes = read_jsonl(SOURCE/'timing_probes.jsonl')
    assert len(probes)==82
    hashes[str(SOURCE/'timing_probes.jsonl')] = sha_file(SOURCE/'timing_probes.jsonl')
    groups['timing'] = [dict(key=dict(task='timing',split='development',case_id=r['case_id'],condition=r['variant'],repeat=0),messages=r['messages'],expected=r['expected']) for r in probes]
    jobs = [dict(run=name,**rows[i]) for i in range(max(map(len,groups.values()))) for name,rows in groups.items() if i<len(rows)]
    assert len(jobs)==1472 and len({old.digest(j['key']) for j in jobs})==1472
    settings = json.loads(PRIOR.read_text())
    settings.pop('plan_sha256',None)
    settings.update(max_cost_usd=50,max_calls=7360,input_variant='step3_distribution_and_timing_probe',wordings=['original'],_note='New authorized improvement experiment; separate from prior budgets; 1472 planned draws, max5 schema attempts each')
    assert settings['max_output_tokens']==16384 and settings['timeout_seconds']==600 and settings['reasoning_effort']=='high'
    old.validate_settings(settings); DeepSeekTransport(settings)
    assert all(len(json.dumps(j['messages'],ensure_ascii=False).encode())+1024<=settings['max_input_tokens'] for j in jobs)
    for module in (pool,old,median,core): hashes[str(Path(module.__file__).resolve())]=sha_file(module.__file__)
    for p in (Path(__file__),Path(MixedRun.call.__code__.co_filename),Path(DeepSeekTransport.__call__.__code__.co_filename),Path(load_key.__code__.co_filename),Path(pool.runner.__file__)):
        hashes[str(p.resolve())]=sha_file(p)
    for p,h in hashes.items():
        if sha_file(p)!=h: raise ValueError('Source changed: '+p)
    OUT.mkdir(parents=True)
    old.write_jsonl(OUT/'jobs.jsonl',jobs)
    old.write_json(OUT/'settings.json',settings)
    old.write_json(OUT/'manifest.json',dict(version='event_improvements_live_20261016',planned=1472,consumption=1390,probes=82,conditions=['baseline','rag'],wording='original',repeats=5,probe_repeats=1,max_schema_attempts=5,concurrency=4,max_cost_usd=50,authorization='User: 응 지금 돌려보자, after confirming1472 improved requests',jobs_sha256=sha_file(OUT/'jobs.jsonl'),settings_sha256=sha_file(OUT/'settings.json'),sources_sha256=hashes))
    return dict(status='PREPARED',planned=1472,max_cost_usd=50)


def verify():
    m=json.loads((OUT/'manifest.json').read_text())
    for fn in ('jobs','settings'):
        p=OUT/(fn+('.jsonl' if fn=='jobs' else '.json'))
        if sha_file(p)!=m[fn+'_sha256']:raise ValueError('Contract changed')
    for p,h in m['sources_sha256'].items():
        if sha_file(p)!=h:raise ValueError('Frozen source changed: '+p)
    return m,json.loads((OUT/'settings.json').read_text()),read_jsonl(OUT/'jobs.jsonl')


class OfflineTransport(SyntheticTransport):
    identity='synthetic_improvement_pipeline_only'
    def __call__(self,messages):
        p=json.loads(messages[1]['content'])
        if 'output_specification' in p:
            import event_timing_v1 as timing
            _,expected=timing.probe_messages(p['target_household'])
            result=dict(text=json.dumps(expected),finish_reason='stop')
        else:result=super().__call__(messages)
        result.update(input_tokens=1000,output_tokens=2000)
        return result


def execute(live=False):
    manifest,settings,jobs=verify()
    dst=OUT/('live' if live else 'offline')
    if live:
        load_key()
        factory=lambda:DeepSeekTransport(settings)
        identity=DeepSeekTransport.identity
    else:factory=OfflineTransport;identity=OfflineTransport.identity
    dst.mkdir(parents=True,exist_ok=True)
    fd=os.open(dst/'.batch.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.write(fd,str(os.getpid()).encode())
    stop=threading.Event();handlers={};states={};failures=[]
    try:
        for sig in (signal.SIGINT,signal.SIGTERM):handlers[sig]=signal.signal(sig,lambda *_:stop.set())
        ledger=pool.Ledger(settings,[dst/'runs'/n for n in ('1a','1b','timing')],stop)
        transport=pool.ThreadTransport(factory,identity)
        def checkpoint(status):
            with ledger.lock:
                counts=Counter(states.values())
                state=dict(status=status,pid=os.getpid(),planned=1472,parsed=counts['PARSED'],final_failed=counts['FINAL_FAILED'],processed=len(states),attempts=ledger.calls,budget_accounted_usd=float(ledger.usd),max_cost_usd=50,accounting='peak-cache-miss token estimate plus pending reservations; not invoice',updated_at=datetime.now(timezone.utc).isoformat())
                old.write_json(dst/'status.json',state)
                return state
        with ExitStack() as stack:
            runs={}
            for name in ('1a','1b','timing'):
                group=[j for j in jobs if j['run']==name]
                m=dict(requests_sha256=manifest['jobs_sha256'],system_prompt_sha256=old.digest([j['messages'][0] for j in group]),sources=manifest['sources_sha256'])
                run=stack.enter_context(MixedRun(dst/'runs'/name,settings,transport,m,ledger,dst/'.pause_requested'))
                runs[name]=run
                expected=[j['key'] for j in group]
                ep=run.dir/'expected.jsonl'
                if ep.exists() and read_jsonl(ep)!=expected:raise ValueError('Schedule changed')
                if not ep.exists():old.write_jsonl(ep,expected)
            def draw(j):
                for attempt in range(5):
                    res=runs[j['run']].call(dict(j['key'],attempt=attempt),j['messages'])
                    if res is None:return None
                    if res['status']=='PARSED':return 'PARSED'
                    if res['status']=='TRANSPORT_FAILED':
                        stop.set();raise RuntimeError('Transport failure: reconcile; no automatic replay')
                return 'FINAL_FAILED'
            checkpoint('RUNNING')
            todo=iter(jobs);exhausted=False
            with ThreadPoolExecutor(max_workers=4) as workers:
                pending={}
                while pending or not exhausted:
                    if (dst/'.pause_requested').exists():stop.set()
                    while len(pending)<4 and not exhausted and not stop.is_set():
                        j=next(todo,None)
                        if j is None:exhausted=True
                        else:pending[workers.submit(draw,j)]=j
                    if stop.is_set():exhausted=True
                    if pending:
                        done,_=wait(pending,return_when=FIRST_COMPLETED)
                        for future in done:
                            j=pending.pop(future)
                            try:
                                value=future.result()
                                if value:states[old.digest(j['key'])]=value
                            except BaseException as exc:stop.set();failures.append(type(exc).__name__)
                        checkpoint('DRAINING' if stop.is_set() else 'RUNNING')
            for name in ('1a','1b'):pool.runner.collect(runs[name].dir)
            probe_results=[]
            entries={old.digest(r['key']):s for r,s in old.journal_entries(runs['timing'].dir)}
            for j in [j for j in jobs if j['run']=='timing']:
                r=next((entries.get(old.digest(dict(j['key'],attempt=a))) for a in range(5) if (entries.get(old.digest(dict(j['key'],attempt=a))) or {}).get('status')=='PARSED'),None)
                probe_results.append(dict(key=j['key'],status='PARSED' if r else 'UNRESOLVED',answer=r['answer'] if r else None,expected=j['expected'],exact_match=r['answer']==j['expected'] if r else None))
            old.write_jsonl(dst/'timing_results.jsonl',probe_results)
            status='STOPPED' if stop.is_set() else ('COMPLETE_WITH_FAILURES' if 'FINAL_FAILED' in states.values() else 'COMPLETE')
            result=checkpoint(status)
            if failures:raise RuntimeError('Stopped; inspect private journal. '+','.join(failures))
            return result
    finally:
        for sig,h in handlers.items():signal.signal(sig,h)
        os.close(fd);(dst/'.batch.lock').unlink()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['prepare','verify','offline','run']);p.add_argument('--approve-transmission',action='store_true');a=p.parse_args()
    if a.command=='prepare':result=prepare()
    elif a.command=='verify':m,_,_=verify();result=dict(status='VERIFIED',planned=m['planned'])
    elif a.command=='run':
        if not a.approve_transmission:p.error('Explicit live authorization flag required')
        result=execute(True)
    else:result=execute(False)
    print(json.dumps(result),flush=True)
