"""Frozen mixed-schema adapter; budget/reservation call copied from pooled_runner_v4.
Factual correctness never controls timing-probe retries.
"""
from copy import deepcopy
from decimal import Decimal
import json
import time
from pathlib import Path
import pooled_runner_v4 as pool
from pooled_runner_v4 import accounted_cost
import phase1_llm_v1 as old
import spending_median_v5 as median
from phase1_rag_v1 import sha_file


def parse_probe(text):
    obj=json.loads(text,object_pairs_hook=old._pairs)
    if not isinstance(obj,dict) or set(obj)!={'first_observed_start_same_event_year','gap_status','years'}:raise ValueError('Probe fields')
    if not isinstance(obj['first_observed_start_same_event_year'],str) or not isinstance(obj['gap_status'],str):raise ValueError('Probe category types')
    if not isinstance(obj['years'],list):raise ValueError('Probe years')
    for row in obj['years']:
        if not isinstance(row,dict) or set(row)!={'reference_year','days_in_year','days_after_termination','observed_start_gap_days'}:raise ValueError('Year fields')
        if any(type(row[k]) is not int for k in ('reference_year','days_in_year')):raise ValueError('Year types')
        for k in ('days_after_termination','observed_start_gap_days'):
            v=row[k]
            if v is not None and (not isinstance(v,dict) or set(v)!={'min','max'} or any(type(n) is not int for n in v.values())):raise ValueError('Interval types')
    return obj


class MixedRun(pool.PooledRun):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.manifest.update(scheduler='event_improvements_mixed_pool_20261016',scheduler_sha256=sha_file(Path(__file__)),output_schema='median_v5_or_timing_facts_by_task',repeats='consumption5_timing1')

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
                result.update(dict(answer=parse_probe(response.get('text'))) if key['task']=='timing' else median.parse_output(key['task'], response.get('text')))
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

