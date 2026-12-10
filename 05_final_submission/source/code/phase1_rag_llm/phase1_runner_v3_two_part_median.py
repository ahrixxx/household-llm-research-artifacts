"""Versioned schema retries: one initial + four fresh identical requests. No API retries."""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import time
import phase1_llm_v1 as old
import spending_median_v5 as median
from phase1_rag_v1 import sha_file, read_jsonl

REPEATS, MAX_ATTEMPTS = 5, 5


class DeepSeekTransport(old.DeepSeekTransport):
    """Explicit reasoning settings; provider defaults must not silently choose the experiment."""
    def __init__(self, settings):
        super().__init__(settings)
        if settings.get('thinking_mode') not in ('enabled','disabled'):
            raise ValueError('Choose thinking_mode explicitly before live execution')
        if settings['thinking_mode']=='enabled' and settings.get('reasoning_effort') not in ('low','high','max'):
            raise ValueError('Choose reasoning_effort explicitly')
        if settings['thinking_mode']=='enabled' and settings.get('temperature') is not None:
            raise ValueError('Temperature is ignored in thinking mode; use null')

    def __call__(self, messages):
        if self.client is None:
            from openai import OpenAI
            key=old.os.environ.get('DEEPSEEK_API_KEY')
            if not key: raise RuntimeError('DEEPSEEK_API_KEY is not set')
            self.client=OpenAI(api_key=key,base_url=self.s['base_url'])
        s=self.s
        kwargs=dict(model=s['model'],messages=messages,stream=False,max_tokens=s['max_output_tokens'],
                    extra_body={'thinking':{'type':s['thinking_mode']}})
        if s['thinking_mode']=='enabled':kwargs['reasoning_effort']=s['reasoning_effort']
        if s['temperature'] is not None:kwargs['temperature']=s['temperature']
        if s['response_format']:kwargs['response_format']={'type':s['response_format']}
        try:
            r=self.client.with_options(max_retries=0,timeout=float(s['timeout_seconds'])).chat.completions.create(**kwargs)
        except Exception as exc:
            raise RuntimeError(f'Provider failure: {type(exc).__name__}; status={getattr(exc,"status_code",None)}') from None
        choice=r.choices[0] if len(r.choices)==1 else None
        u=r.usage
        return dict(text=choice.message.content if choice else None,model=r.model,request_id=r.id,
                    finish_reason=choice.finish_reason if choice else 'MULTIPLE_CHOICES',
                    input_tokens=getattr(u,'prompt_tokens',None),output_tokens=getattr(u,'completion_tokens',None),
                    cache_hit_tokens=getattr(u,'prompt_cache_hit_tokens',None),cache_miss_tokens=getattr(u,'prompt_cache_miss_tokens',None),
                    reasoning_tokens=getattr(getattr(u,'completion_tokens_details',None),'reasoning_tokens',None),
                    system_fingerprint=getattr(r,'system_fingerprint',None))


class Run(old.Run):
    def __init__(self, directory, settings, transport, manifest):
        super().__init__(directory, settings, transport, manifest)
        if any(not math.isfinite(float(settings[k])) for k in ('usd_per_million_input_tokens','usd_per_million_output_tokens','max_cost_usd','timeout_seconds')):
            raise ValueError('Finite prices/budget/timeout required')
        self.manifest.update(version='phase1_runner_v3_two_part_median', application_retries=4, repeats=5,
                             code_sha256=sha_file(Path(__file__)), prepared_manifest_sha256=old.digest(manifest),
                             parser_sha256=sha_file(Path(median.__file__)),
                             base_parser_sha256=sha_file(Path(old.__file__)),
                             component_validator_sha256=sha_file(Path(median.validate_components.__code__.co_filename)),
                             output_schema=median.VERSION, decision_rule=median.RULE,
                             input_sources=manifest.get('sources',{}))

    def usage(self):
        entries = old.journal_entries(self.dir)
        return dict(reserved_calls=len(entries), reserved_usd=sum(r['reserved_usd'] for r,_ in entries),
                    pending=sum(s is None for _,s in entries),
                    failed=sum(s is not None and s['status']=='TRANSPORT_FAILED' for _,s in entries))

    def call(self, key, messages):
        h = old.digest(dict(key=key, messages=messages, settings=self.s))
        stem = old.digest(key)[:32]
        req_path, res_path = [self.dir/'journal'/f'{stem}.{kind}.json' for kind in ('request','response')]
        if req_path.exists():
            if json.loads(req_path.read_text())['request_sha256'] != h:
                raise RuntimeError('Request changed; use a new run directory')
            if not res_path.exists():
                raise RuntimeError('UNCERTAIN dispatch; reconcile before resuming')
            return json.loads(res_path.read_text())
        u = self.usage()
        if u['pending'] or u['failed']:
            raise RuntimeError('Uncertain/transport outcome blocks new calls; no automatic transport retry')
        bound = len(json.dumps(messages, ensure_ascii=False).encode())+1024
        if bound > self.s['max_input_tokens']:
            raise RuntimeError('Input bound exceeded')
        cost = old.reserve_usd(self.s, bound, self.s['max_output_tokens'])
        if u['reserved_calls']+1 > self.s['max_calls'] or u['reserved_usd']+cost > self.s['max_cost_usd']:
            raise RuntimeError('Call/cost budget exhausted; unfinished repeats remain pending')
        old.write_json(req_path,dict(key=key,request_sha256=h,reserved_usd=cost,input_bound=bound))
        started = time.monotonic()
        try:
            resp = self.transport(deepcopy(messages))
        except Exception as exc:
            result = dict(status='TRANSPORT_FAILED', error=f'{type(exc).__name__}: transport failed; manual reconciliation required')
        else:
            result = dict(provider_response=resp)
            try:
                if resp.get('finish_reason') != 'stop':
                    raise ValueError('non-final provider response')
                result.update(median.parse_output(key['task'],resp.get('text')))
                result['status'] = 'PARSED'
            except (ValueError, TypeError, KeyError) as exc:
                result.update(status='SCHEMA_INVALID',error=f'{type(exc).__name__}: {exc}')
        result.update(request_sha256=h,elapsed_seconds=time.monotonic()-started)
        old.write_json(res_path,result)
        return result


def execute(run_dir, prepared_dir, settings, transport):
    prepared = Path(prepared_dir)
    manifest = json.loads((prepared/'manifest.json').read_text())
    if sha_file(prepared/'requests.jsonl') != manifest['requests_sha256']:
        raise ValueError('Prepared requests changed')
    if manifest.get('output_schema') != median.VERSION or manifest.get('decision_rule') != median.RULE:
        raise ValueError('Require prepared v5 median schema and decision rule')
    requests = read_jsonl(prepared/'requests.jsonl')
    for row in requests:
        if row['messages'][0]['content'] != median.system_prompt(row['key']['task'], manifest.get('wording', 'original')):
            raise ValueError('Prepared system prompt does not match v5')
    keys = [old.digest(r['key']) for r in requests]
    if len(keys) != len(set(keys)) or not keys:
        raise ValueError('Empty/duplicate request keys')
    with Run(run_dir,settings,transport,manifest) as run:
        expected = [dict(r['key'],repeat=rep) for rep in range(REPEATS) for r in requests]
        path = Path(run_dir)/'expected.jsonl'
        if path.exists() and read_jsonl(path) != expected:
            raise ValueError('Expected schedule changed')
        old.write_jsonl(path,expected)
        for rep in range(REPEATS):
            for r in requests:
                for attempt in range(MAX_ATTEMPTS):
                    result = run.call(dict(r['key'],repeat=rep,attempt=attempt),r['messages'])
                    if result['status']=='PARSED':
                        break
                    if result['status']=='TRANSPORT_FAILED':
                        raise RuntimeError('Transport failure; no automatic retry or final-failure classification')
        return run.usage()


def collect(run_dir):
    root = Path(run_dir)
    expected = read_jsonl(root/'expected.jsonl')
    attempts = {}
    for req,res in old.journal_entries(root):
        k = dict(req['key']); a = k.pop('attempt')
        attempts.setdefault(old.digest(k),{})[a] = res
    rows = []
    for key in expected:
        series = attempts.get(old.digest(key),{})
        row = dict(key=key,status='NOT_RUN',attempts=len(series))
        if series and sorted(series) != list(range(len(series))):
            raise ValueError('Noncontiguous retry journal')
        for a,res in sorted(series.items()):
            if res is None:
                row['status']='PENDING'; break
            if res['status']=='TRANSPORT_FAILED':
                row['status']='TRANSPORT_FAILED'; break
            if res['status']=='PARSED':
                if a != len(series)-1:
                    raise ValueError('Unexpected attempts after success')
                row.update(status='PARSED', prediction=res['prediction'], components=res['components'],
                           decision_rule=res['decision_rule'], version=res['version']); break
            row['status']='FINAL_FAILED' if a==MAX_ATTEMPTS-1 else 'PENDING'
        rows.append(row)
    old.write_jsonl(root/'predictions.jsonl',rows)
    old.write_json(root/'collection_manifest.json',dict(predictions_sha256=sha_file(root/'predictions.jsonl'),
                  run_manifest_sha256=sha_file(root/'run_manifest.json'),expected_sha256=sha_file(root/'expected.jsonl'),
                  collector_sha256=sha_file(Path(__file__))))
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['run','collect'])
    p.add_argument('--run-dir',required=True)
    p.add_argument('--prepared'); p.add_argument('--settings')
    p.add_argument('--offline',action='store_true'); p.add_argument('--live',action='store_true')
    p.add_argument('--approve-transmission',action='store_true')
    a=p.parse_args()
    if a.command=='collect':
        rows=collect(a.run_dir); print(json.dumps(dict(rows=len(rows),valid=sum(r['status']=='PARSED' for r in rows))));return
    if a.offline==a.live or not a.prepared or not a.settings:
        p.error('Choose offline/live and provide prepared/settings')
    if a.live and not a.approve_transmission:
        p.error('Live transmission requires explicit authorization and --approve-transmission')
    s=old.validate_settings(json.loads(Path(a.settings).read_text()))
    transport=median.OfflineTransport() if a.offline else DeepSeekTransport(s)
    print(json.dumps(execute(a.run_dir,a.prepared,s,transport)))
    collect(a.run_dir)

if __name__=='__main__': main()
