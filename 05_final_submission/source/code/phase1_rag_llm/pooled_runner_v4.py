"""Four shared slots across development runs, with one durable global budget.

No frozen pilot code is changed. Reservations are made before dispatch, under
one mutex; unknown/transport outcomes stop dispatch and are never auto-retried.
Only schema failures receive the existing five-attempt, first-valid policy.
"""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from collections import Counter
from datetime import datetime, timezone
from contextlib import ExitStack
from copy import deepcopy
from decimal import Decimal
import json
import os
from pathlib import Path
import signal
import threading
import time

import phase1_llm_v1 as old
import phase1_runner_v3_two_part_median as runner
import spending_median_v5 as median
from phase1_rag_v1 import read_jsonl, sha_file

WORKERS = 4


def accounted_cost(settings, req, res):
    """Peak/cache-miss token cost, or full reservation if usage is unknown.

    This is a conservative accounting bound, not the provider's invoice.
    Pending requests retain their full reservation; schema failures also pay.
    """
    reserved=Decimal(str(req['reserved_usd']))
    u=(res or {}).get('provider_response',{})
    inp,out=u.get('input_tokens'),u.get('output_tokens')
    if type(inp) is not int or type(out) is not int or inp<0 or out<0:
        return reserved
    return (Decimal(inp)*Decimal(str(settings['usd_per_million_input_tokens']))+
            Decimal(out)*Decimal(str(settings['usd_per_million_output_tokens'])))/Decimal(1000000)


class Ledger:
    def __init__(self, settings, directories, stop):
        self.lock = threading.RLock()
        self.stop = stop
        self.limit_calls = settings['max_calls']
        self.limit_usd = Decimal(str(settings['max_cost_usd']))
        self.calls = 0
        self.usd = Decimal(0)
        self.gross_reserved_usd = Decimal(0)
        for directory in directories:
            for req, res in old.journal_entries(directory):
                self.calls += 1
                self.usd += accounted_cost(settings, req, res)
                self.gross_reserved_usd += Decimal(str(req['reserved_usd']))
                if res is None or res['status'] == 'TRANSPORT_FAILED':
                    raise RuntimeError('Uncertain/transport outcome requires reconciliation')
        if self.calls > self.limit_calls or self.usd > self.limit_usd:
            raise RuntimeError('Recorded reservations exceed the shared budget')


class PooledRun(runner.Run):
    def __init__(self, directory, settings, transport, manifest, ledger, pause_path):
        super().__init__(directory, settings, transport, manifest)
        self.ledger, self.pause_path = ledger, pause_path
        self.manifest.update(scheduler='pooled_runner_v4', concurrency=WORKERS,
                             scheduler_sha256=sha_file(Path(__file__)),
                             budget_scope='shared_across_all_runs',
                             budget_accounting='settle observed tokens at peak cache-miss rates; unknown retains full reservation',
                             prepared_manifest_sha256=old.digest(manifest))

    def call(self, key, messages):
        h = old.digest(dict(key=key, messages=messages, settings=self.s))
        stem = old.digest(key)[:32]
        req_path = self.dir/'journal'/f'{stem}.request.json'
        res_path = self.dir/'journal'/f'{stem}.response.json'
        with self.ledger.lock:
            if req_path.exists():
                req = json.loads(req_path.read_text())
                if req['request_sha256'] != h:
                    raise RuntimeError('Request changed')
                if not res_path.exists():
                    raise RuntimeError('Uncertain dispatch; never send it again automatically')
                res = json.loads(res_path.read_text())
                if res['request_sha256'] != h:
                    raise RuntimeError('Response/request hash mismatch')
                return res
            if self.ledger.stop.is_set() or self.pause_path.exists():
                self.ledger.stop.set()
                return None
            bound = len(json.dumps(messages, ensure_ascii=False).encode()) + 1024
            if bound > self.s['max_input_tokens']:
                raise RuntimeError('Input reservation bound exceeded')
            cost = (Decimal(bound)*Decimal(str(self.s['usd_per_million_input_tokens']))
                    + Decimal(self.s['max_output_tokens'])*Decimal(str(self.s['usd_per_million_output_tokens'])))/Decimal(1000000)
            if self.ledger.calls + 1 > self.ledger.limit_calls or self.ledger.usd + cost > self.ledger.limit_usd:
                self.ledger.stop.set()
                raise RuntimeError('Shared call/cost budget exhausted')
            old.write_json(req_path, dict(key=key, request_sha256=h,
                                         reserved_usd=float(cost), input_bound=bound))
            self.ledger.calls += 1
            self.ledger.usd += cost
            self.ledger.gross_reserved_usd += cost
        started = time.monotonic()
        try:
            response = self.transport(deepcopy(messages))
        except Exception as exc:
            self.ledger.stop.set()
            result = dict(status='TRANSPORT_FAILED',
                          error=f'{type(exc).__name__}: manual reconciliation required',
                          transport_error=getattr(exc,'safe_details',dict(exception_type=type(exc).__name__)))
        else:
            result = dict(provider_response=response)
            try:
                if response.get('finish_reason') != 'stop':
                    raise ValueError('non-final provider response')
                result.update(median.parse_output(key['task'], response.get('text')))
                result['status'] = 'PARSED'
            except (ValueError, TypeError, KeyError) as exc:
                result.update(status='SCHEMA_INVALID', error=f'{type(exc).__name__}: {exc}')
        result.update(request_sha256=h, elapsed_seconds=time.monotonic()-started)
        with self.ledger.lock:
            charge=accounted_cost(self.s, dict(reserved_usd=float(cost)), result)
            result['budget_accounted_usd']=float(charge)
            result['cost_basis']='peak_cache_miss_token_bound_not_invoice'
            # Persist before releasing the reservation to the shared ledger.
            old.write_json(res_path, result)
            self.ledger.usd += charge-cost
            if charge>cost:
                self.ledger.stop.set()
        return result


class ThreadTransport:
    """Each pool thread owns its client; all use the same frozen settings."""
    def __init__(self, factory, identity):
        self.factory, self.identity = factory, identity
        self.local = threading.local()

    def __call__(self, messages):
        if not hasattr(self.local, 'transport'):
            self.local.transport = self.factory()
        return self.local.transport(messages)


def run_pool(out, preparations, settings, transport_factory, transport_identity,
             stop=None, schedules=None):
    """Preparations: ordered {run_name: path}; all repeats share four slots.

    This library entrypoint accepts an injected transport for offline tests.
    A future live launcher must supply the reviewed full-development budget;
    it must not inherit the completed pilot's budget as new authorization.
    """
    out = Path(out)
    settings = old.validate_settings(settings)
    runner.DeepSeekTransport(settings)  # validates reasoning, never connects
    if settings.get('thinking_mode') != 'enabled' or settings.get('reasoning_effort') != 'high':
        raise ValueError('Keep the user-selected high reasoning')
    stop = stop if stop is not None else threading.Event()
    rows, manifests = {}, {}
    for name, directory in preparations.items():
        if Path(name).name != name or name in ('.', '..'):
            raise ValueError('Invalid run name')
        directory = Path(directory)
        m = json.loads((directory/'manifest.json').read_text())
        if m['split'] != 'development' or m.get('output_schema') != median.VERSION:
            raise ValueError('Only versioned development median requests allowed')
        if m.get('decision_rule') != median.RULE or sha_file(directory/'requests.jsonl') != m['requests_sha256']:
            raise ValueError('Request contract changed')
        for source, digest in m['sources'].items():
            if sha_file(source) != digest:
                raise ValueError('Input/retrieval source changed')
        for field in ('prompt_files_sha256', 'code_sha256'):
            for source, digest in m.get(field, {}).items():
                if sha_file(source) != digest:
                    raise ValueError('Prepared prompt/code source changed')
        if m.get('retrieval_file_sha256') and sha_file(directory/'retrieval.jsonl') != m['retrieval_file_sha256']:
            raise ValueError('Prepared retrieval changed')
        values = read_jsonl(directory/'requests.jsonl')
        if any(len(json.dumps(r['messages'], ensure_ascii=False).encode()) + 1024 > settings['max_input_tokens'] for r in values):
            raise ValueError('Input reservation bound exceeded before dispatch')
        keys = [old.digest(r['key']) for r in values]
        if not keys or len(keys) != len(set(keys)):
            raise ValueError('Empty/duplicate requests')
        if any(r['key']['split'] != 'development' or r['key']['task'] != m['task'] for r in values):
            raise ValueError('Task/split mismatch')
        if any(old.hashlib.sha256(r['messages'][0]['content'].encode()).hexdigest() != m['system_prompt_sha256'] for r in values):
            raise ValueError('System prompt changed')
        rows[name], manifests[name] = values, m
    if schedules is not None:
        if set(schedules)!=set(rows):raise ValueError('Schedule/run mismatch')
        for name,values in rows.items():
            allowed={old.digest(dict(r['key'],repeat=rep)) for rep in range(5) for r in values}
            requested=[old.digest(k) for k in schedules[name]]
            if len(requested)!=len(set(requested)) or not set(requested)<=allowed:
                raise ValueError('Invalid continuation schedule')
    if not rows:
        raise ValueError('No preparations')
    out.mkdir(parents=True, exist_ok=True)
    fd = os.open(out/'.batch.lock', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    handlers = {}
    failures = []
    runs = {}
    try:
        batch = dict(version='pooled_runner_v4', settings=settings, transport=transport_identity,
                     preparations={n: old.digest(m) for n, m in manifests.items()},
                     scheduler_sha256=sha_file(Path(__file__)),
                     schedules_sha256=old.digest(schedules) if schedules is not None else None)
        bp = out/'batch_manifest.json'
        if bp.exists() and json.loads(bp.read_text()) != batch:
            raise ValueError('Batch settings/preparations changed')
        if not bp.exists():
            old.write_json(bp, batch)
        ledger = Ledger(settings, [out/'runs'/n for n in rows], stop)
        def checkpoint(status, counts=None):
            with ledger.lock:
                state = dict(status=status, counts=counts, reserved_calls=ledger.calls,
                             budget_accounted_usd=float(ledger.usd),
                             gross_lifetime_reserved_usd=float(ledger.gross_reserved_usd),
                             accounting='observed peak-rate token costs plus full pending/unknown reservations; not invoice',
                             updated_at=datetime.now(timezone.utc).isoformat())
                old.write_json(out/'status.json', state)
                return state
        transport = ThreadTransport(transport_factory, transport_identity)
        if threading.current_thread() is threading.main_thread():
            for sig in (signal.SIGINT, signal.SIGTERM):
                handlers[sig] = signal.signal(sig, lambda *_: stop.set())
        with ExitStack() as stack:
            for name in rows:
                run = stack.enter_context(PooledRun(out/'runs'/name, settings, transport,
                                                    manifests[name], ledger, out/'.pause_requested'))
                runs[name] = run
                expected = schedules[name] if schedules is not None else [dict(r['key'], repeat=rep) for rep in range(5) for r in rows[name]]
                ep = run.dir/'expected.jsonl'
                if ep.exists() and read_jsonl(ep) != expected:
                    raise ValueError('Expected schedule changed')
                if not ep.exists():
                    old.write_jsonl(ep, expected)

            checkpoint('RUNNING')

            def draw(job):
                name, row, rep = job
                try:
                    for attempt in range(5):
                        res = runs[name].call(dict(row['key'], repeat=rep, attempt=attempt), row['messages'])
                        if res is None or res['status'] == 'PARSED':
                            return
                        if res['status'] == 'TRANSPORT_FAILED':
                            raise RuntimeError('Transport failure; stop and reconcile')
                except BaseException:
                    stop.set()
                    raise

            # Interleave all runs, with an explicitly pinned recovery subset.
            if schedules is None:
                jobs = iter((name, rows[name][i], rep) for rep in range(5)
                            for i in range(max(map(len, rows.values()))) for name in rows
                            if i < len(rows[name]))
            else:
                scheduled={}
                for name in rows:
                    lookup={old.digest(r['key']):r for r in rows[name]}
                    scheduled[name]=[]
                    for key in schedules[name]:
                        request_key=dict(key);rep=request_key.pop('repeat')
                        scheduled[name].append((name,lookup[old.digest(request_key)],rep))
                jobs=iter(scheduled[name][i] for i in range(max(map(len,scheduled.values())))
                          for name in scheduled if i<len(scheduled[name]))
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                pending = set()
                exhausted = False
                while pending or not exhausted:
                    if (out/'.pause_requested').exists():
                        stop.set()
                    while len(pending) < WORKERS and not exhausted and not stop.is_set():
                        job = next(jobs, None)
                        if job is None:
                            exhausted = True
                        else:
                            pending.add(pool.submit(draw, job))
                    if stop.is_set():
                        exhausted = True
                    if pending:
                        done, pending = wait(pending, return_when=FIRST_COMPLETED)
                        for future in done:
                            try:
                                future.result()
                            except BaseException as exc:
                                failures.append(exc)
                        checkpoint('DRAINING' if stop.is_set() else 'RUNNING')
            counts = {}
            for name, run in runs.items():
                collected = runner.collect(run.dir)
                states = Counter(r['status'] for r in collected)
                counts[name] = dict(planned=len(collected), parsed=states['PARSED'],
                                    final_failed=states['FINAL_FAILED'],
                                    unfinished=sum(n for k,n in states.items() if k not in ('PARSED','FINAL_FAILED')),
                                    statuses=dict(states))
            if stop.is_set():
                status = 'STOPPED'
            elif any(c['unfinished'] for c in counts.values()):
                status = 'INCOMPLETE'
            elif any(c['final_failed'] for c in counts.values()):
                status = 'COMPLETE_WITH_FAILURES'
            else:
                status = 'COMPLETE'
            result = checkpoint(status, counts)
            if failures:
                raise RuntimeError('Pool stopped; inspect durable journals') from failures[0]
            return result
    finally:
        for sig, handler in handlers.items():
            signal.signal(sig, handler)
        os.close(fd)
        (out/'.batch.lock').unlink()
