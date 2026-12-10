"""Phase-1 LLM input/output: prompts, RAG requests, DeepSeek calls, strict parsing.

Conditions: baseline / rag / rag_kli (same system prompt, same model settings,
same target input; RAG arms add the same retrieved cases; rag_kli adds a
approved fixed KLI literature block). Output is 12 items (1-A) or 3 x 12 (1-B);
totals are computed in code. Imports never touch the network.

Live calls send household microdata to DeepSeek and therefore require explicit
--live --approve-transmission flags, an API key in DEEPSEEK_API_KEY and a
settings file with model, prices and budget. Nothing here has a default model.
"""
import argparse
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import time

from phase1_rag_v1 import (ITEMS, ROOT, TASKS, CaseIndex, Deflator, RetrievalConfig, load_task,
                           read_jsonl, sha_file, sha_json)

VERSION = 'phase1_llm_v1'
CONDITIONS = ('baseline', 'rag', 'rag_kli')
OUT = ROOT / 'outputs' / VERSION
# Reviewed wording is stored separately from research commentary/history.
PROMPT_VERSION = 'phase1_prompt_v2_member_earnings_2026_10_12'
PROMPT_DIR = Path(__file__).with_name('prompts')
PROMPT_FILES = {name: PROMPT_DIR / f'{name}_v1.txt' for name in
                ('common', 'task_1a', 'task_1b', 'consumption_items', 'kli_approved')}
PROMPT_FILES['common'] = PROMPT_DIR / 'common_v2_member_earnings.txt'
PROMPT_TEXT = {name: path.read_text(encoding='utf-8').strip() for name, path in PROMPT_FILES.items()}
APPROVED_KLI = PROMPT_TEXT['kli_approved']

_INPUT_GUIDE = (
    '사용자 메시지는 JSON이며 target_household가 대상 가구의 입력이다. '
    'reference_cases가 있으면 다른 학습 가구의 입력(input)과 실제 소비(observed_consumption)다. '
    '이 사례들은 대상 가구의 정답이 아니며 평균하거나 복사하라는 지시가 아니다. '
    '각 사례의 관측 시점과 단위를 구분하여 판단 근거로 사용하라. '
    'literature_notes가 있으면 집단 수준의 문헌 참고 정보이며 개별 가구의 정답이 아니다.\n'
    'output_unit이 nominal_KRW_per_month_annual_average이면 해당 연도 당시 가격의 원/월평균이다. '
    '모델이 물가지수를 추측하여 환산하지 말라. 연간 소득은 원/년이며 과거 자산 잔액이 '
    '목표연도에 사용 가능한 현금과 같다고 가정하지 말라.'
)
SYSTEM = {task: '\n\n'.join((PROMPT_TEXT['common'], _INPUT_GUIDE,
                              PROMPT_TEXT['consumption_items'], PROMPT_TEXT[f'task_{task}']))
          for task in TASKS}


def digest(value):
    return sha_json(value)


# ---------------------------------------------------------------- requests

def user_payload(model_input, hits=None, kli_notes=None):
    payload = {'target_household': model_input}
    if hits is not None:
        # No case IDs, families or distances are shown to the model.
        payload['reference_cases'] = [dict(rank=i + 1, input=h['case']['model_input'],
                                           observed_consumption=h['case']['observed_output'])
                                      for i, h in enumerate(hits)]
    if kli_notes is not None:
        payload['literature_notes'] = kli_notes
    return payload


def build_messages(task, condition, model_input, hits=None, kli_notes=None):
    if condition not in CONDITIONS:
        raise ValueError('unknown condition')
    if (condition == 'baseline') != (hits is None):
        raise ValueError('RAG conditions need retrieved cases; baseline must not receive them')
    if condition == 'rag_kli':
        if kli_notes is not None and kli_notes.strip() != APPROVED_KLI:
            raise ValueError('literature notes must match the approved fixed KLI text')
        kli_notes = APPROVED_KLI
    elif kli_notes is not None:
        raise ValueError('only rag_kli receives literature notes')
    content = json.dumps(user_payload(model_input, hits, kli_notes), ensure_ascii=False, allow_nan=False)
    return [dict(role='system', content=SYSTEM[task]), dict(role='user', content=content)]


def prepare(task, split, conditions, cases_dir=None, kli_path=None, cpi_path=None, allow_nominal=False,
            config=None, out_dir=None, allow_evaluation=False, limit=None):
    """Write request messages + retrieval log locally. No network."""
    if split == 'evaluation' and not allow_evaluation:
        raise ValueError('evaluation requests require frozen settings and --final-evaluation')
    kli = None
    kli_source = None
    if kli_path and 'rag_kli' not in conditions:
        raise ValueError('--kli-notes requires the rag_kli condition')
    if 'rag_kli' in conditions:
        kli_source = Path(kli_path) if kli_path else PROMPT_FILES['kli_approved']
        kli = kli_source.read_text(encoding='utf-8').strip()
        if kli != APPROVED_KLI:
            raise ValueError('literature notes must match the approved fixed KLI text')
    data = load_task(task, cases_dir)
    split_path = data['base'] / split / 'inputs.jsonl'
    queries = read_jsonl(split_path)
    if limit:
        queries = queries[:limit]
    deflator = Deflator.from_file(cpi_path) if cpi_path else Deflator()
    index = None
    if any(c != 'baseline' for c in conditions):
        index = CaseIndex(task, data['corpus'], data['families'], config, deflator, allow_nominal)
    out = Path(out_dir)
    if out.exists() and any(out.iterdir()):
        raise ValueError('output directory exists; choose a new run name')
    out.mkdir(parents=True, exist_ok=True)
    requests, retrievals = [], []
    for q in queries:
        cid = q['case_id']
        if data['splits'].get(cid) != split:
            raise ValueError('query split does not match linkage')
        hits = None
        if index is not None:
            hits = index.query(q['model_input'], query_family=data['families'][cid])
            retrievals.append(dict(case_id=cid, hits=[dict(case_id=h['case_id'], distance=h['distance'],
                                                           compared_weight=h['compared_weight']) for h in hits]))
        for cond in conditions:
            msgs = build_messages(task, cond, q['model_input'], None if cond == 'baseline' else hits,
                                  kli if cond == 'rag_kli' else None)
            requests.append(dict(key=dict(task=task, split=split, case_id=cid, condition=cond), messages=msgs))
    write_jsonl(out / 'requests.jsonl', requests)
    write_jsonl(out / 'retrieval.jsonl', retrievals)
    sizes = [len(json.dumps(r['messages'], ensure_ascii=False).encode()) for r in requests]
    manifest = dict(version=VERSION, status='PREPARED_NO_CALLS', task=task, split=split, conditions=list(conditions),
                    queries=len(queries), requests=len(requests),
                    message_utf8_bytes=dict(max=max(sizes), mean=sum(sizes) / len(sizes)),
                    system_prompt_sha256=hashlib.sha256(SYSTEM[task].encode()).hexdigest(),
                    prompt_version=PROMPT_VERSION,
                    prompt_files_sha256={name: sha_file(path) for name, path in PROMPT_FILES.items()
                                         if name in ('common', 'consumption_items', f'task_{task}')
                                         or (name == 'kli_approved' and kli is not None)},
                    kli_notes=dict(path=str(kli_source), sha256=sha_file(kli_source)) if kli_source else None,
                    retrieval=index.describe() if index else None,
                    sources={**data['sources'], str(split_path): sha_file(split_path)},
                    code_sha256={p.name: sha_file(p) for p in (Path(__file__), Path(__file__).with_name('phase1_rag_v1.py'))},
                    requests_sha256=sha_file(out / 'requests.jsonl'))
    write_json(out / 'manifest.json', manifest)
    return manifest


# ---------------------------------------------------------------- parsing

def _pairs(items):
    out = {}
    for k, v in items:
        if k in out:
            raise ValueError('duplicate JSON key')
        out[k] = v
    return out


def _items(obj, where):
    if not isinstance(obj, dict) or set(obj) != set(ITEMS):
        raise ValueError(f'{where}: exactly the 12 item keys are required')
    for k, v in obj.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            raise ValueError(f'{where}.{k}: non-negative finite number required')
    return {k: obj[k] for k in ITEMS}


def parse_output(task, text):
    """Strict: no repair, no clipping. Totals are computed here, never by the model."""
    def bad_constant(_):
        raise ValueError('non-finite JSON constant')
    obj = json.loads(text, object_pairs_hook=_pairs, parse_constant=bad_constant)
    if task == '1a':
        items = _items(obj, 'output')
        return dict(items=items, total_12_items_krw=sum(items.values()))
    if not isinstance(obj, dict) or set(obj) != {'year_0', 'year_1', 'year_2'}:
        raise ValueError('output: exactly year_0, year_1, year_2 required')
    years = []
    for i in range(3):
        items = _items(obj[f'year_{i}'], f'year_{i}')
        years.append(dict(year_offset=i, items=items, total_12_items_krw=sum(items.values())))
    return dict(years=years)


# ---------------------------------------------------------------- runtime

REQUIRED_SETTINGS = ('provider', 'base_url', 'model', 'temperature', 'max_output_tokens', 'max_input_tokens',
                     'timeout_seconds', 'response_format', 'usd_per_million_input_tokens',
                     'usd_per_million_output_tokens', 'max_calls', 'max_cost_usd')


def validate_settings(s):
    missing = [k for k in REQUIRED_SETTINGS if k not in s]
    if missing:
        raise ValueError(f'settings missing {missing}')
    if s['provider'] != 'deepseek':
        raise ValueError('only the DeepSeek provider is implemented')
    if s['response_format'] not in ('json_object', None):
        raise ValueError('DeepSeek chat supports json_object mode only')
    if not (isinstance(s['model'], str) and s['model'].strip()):
        raise ValueError('model must be set explicitly (no default model)')
    for k in ('usd_per_million_input_tokens', 'usd_per_million_output_tokens', 'max_cost_usd', 'timeout_seconds'):
        if isinstance(s[k], bool) or not isinstance(s[k], (int, float)) or not s[k] > 0:
            raise ValueError(f'{k} must be a positive number')
    for k in ('max_output_tokens', 'max_input_tokens', 'max_calls'):
        if not (isinstance(s[k], int) and s[k] > 0):
            raise ValueError(f'{k} must be a positive integer')
    return deepcopy(s)


def reserve_usd(s, input_tokens, output_tokens):
    return (input_tokens * s['usd_per_million_input_tokens'] + output_tokens * s['usd_per_million_output_tokens']) / 1e6


class DeepSeekTransport:
    """OpenAI-compatible DeepSeek chat endpoint. Client is constructed lazily on first live call."""
    identity = 'deepseek_chat_completions'

    def __init__(self, settings):
        self.s = settings
        self.client = None

    def __call__(self, messages):
        if self.client is None:
            from openai import OpenAI  # optional dependency, live runs only
            key = os.environ.get('DEEPSEEK_API_KEY')
            if not key:
                raise RuntimeError('DEEPSEEK_API_KEY is not set')
            self.client = OpenAI(api_key=key, base_url=self.s['base_url'])
        s = self.s
        kwargs = dict(model=s['model'], messages=messages, stream=False, max_tokens=s['max_output_tokens'])
        if s['temperature'] is not None:
            kwargs['temperature'] = s['temperature']
        if s['response_format']:
            kwargs['response_format'] = dict(type=s['response_format'])
        try:
            r = self.client.with_options(max_retries=0, timeout=float(s['timeout_seconds'])).chat.completions.create(**kwargs)
        except Exception as exc:  # never persist provider bodies that may echo credentials
            raise RuntimeError(f'Provider failure: {type(exc).__name__}; status={getattr(exc, "status_code", None)}') from None
        choice = r.choices[0] if len(r.choices) == 1 else None
        u = r.usage
        return dict(text=choice.message.content if choice else None, model=r.model, request_id=r.id,
                    finish_reason=choice.finish_reason if choice else 'MULTIPLE_CHOICES',
                    input_tokens=getattr(u, 'prompt_tokens', None), output_tokens=getattr(u, 'completion_tokens', None),
                    cache_hit_tokens=getattr(u, 'prompt_cache_hit_tokens', None),
                    cache_miss_tokens=getattr(u, 'prompt_cache_miss_tokens', None),
                    reasoning_tokens=getattr(getattr(u, 'completion_tokens_details', None), 'reasoning_tokens', None),
                    system_fingerprint=getattr(r, 'system_fingerprint', None))


class OfflineTransport:
    """Pipeline check only: echoes the target's most recent observed consumption.
    NEVER a behavioral baseline or a substitute for model output."""
    identity = 'offline_echo_not_llm'

    def __call__(self, messages):
        x = json.loads(messages[1]['content'])['target_household']
        if 'past_2022' in x:
            out = x['past_2022']['consumption']['items']
        else:
            last = x['past_observations'][-1]['consumption']['items']
            out = {f'year_{i}': last for i in range(3)}
        return dict(text=json.dumps(out), model='offline_echo_not_llm', request_id='offline',
                    finish_reason='stop', input_tokens=0, output_tokens=0)


def journal_entries(run_dir):
    out = []
    for req in sorted((Path(run_dir) / 'journal').glob('*.request.json')):
        res = req.with_name(req.name.replace('.request.json', '.response.json'))
        out.append((json.loads(req.read_text(encoding='utf-8')),
                    json.loads(res.read_text(encoding='utf-8')) if res.exists() else None))
    return out


class Run:
    """Durable per-request journal with a pre-dispatch budget reservation.

    A request file written without a response means an uncertain call: it blocks
    the run instead of retrying automatically (the provider may have billed it).
    Windows-compatible exclusive lock file instead of fcntl.
    """

    def __init__(self, directory, settings, transport, requests_manifest):
        self.dir = Path(directory)
        self.s = validate_settings(settings)
        self.transport = transport
        self.manifest = dict(version=VERSION, settings=self.s, transport=transport.identity,
                             requests_sha256=requests_manifest['requests_sha256'],
                             system_prompt_sha256=requests_manifest['system_prompt_sha256'],
                             retrieval_config_sha256=(requests_manifest.get('retrieval') or {}).get('config_sha256'),
                             application_retries=0, sdk_retries=0, reservation='input UTF-8 bytes + max_output_tokens, no refunds')
        self.lock_path = self.dir / '.lock'

    def __enter__(self):
        (self.dir / 'journal').mkdir(parents=True, exist_ok=True)
        try:
            self.lock_fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise RuntimeError(f'run is locked ({self.lock_path}); remove only if no other process is running') from None
        path = self.dir / 'run_manifest.json'
        if path.exists():
            if json.loads(path.read_text(encoding='utf-8')) != self.manifest:
                self.__exit__()
                raise RuntimeError('settings/requests/code changed; start a new run directory')
        else:
            write_json(path, self.manifest)
        return self

    def __exit__(self, *args):
        if getattr(self, 'lock_fd', None) is not None:
            os.close(self.lock_fd)
            self.lock_fd = None
            self.lock_path.unlink(missing_ok=True)

    def usage(self):
        e = journal_entries(self.dir)
        return dict(reserved_calls=len(e), reserved_usd=sum(r['reserved_usd'] for r, _ in e),
                    pending=sum(x is None for _, x in e),
                    failed=sum(x is not None and x['status'] != 'COMPLETED' for _, x in e))

    def call(self, key, messages):
        s = self.s
        h = digest(dict(key=key, messages=messages, settings=s))
        stem = digest(key)[:32]
        req_path = self.dir / 'journal' / f'{stem}.request.json'
        res_path = req_path.with_name(f'{stem}.response.json')
        if req_path.exists():
            if json.loads(req_path.read_text(encoding='utf-8'))['request_sha256'] != h:
                raise RuntimeError('journal entry belongs to a different request')
            if not res_path.exists():
                raise RuntimeError('UNCERTAIN request without response; reconcile with provider before resuming')
            return json.loads(res_path.read_text(encoding='utf-8'))
        u = self.usage()
        if u['pending'] or u['failed']:
            raise RuntimeError('run halted by an uncertain or failed request')
        bound = len(json.dumps(messages, ensure_ascii=False).encode()) + 1024
        if bound > s['max_input_tokens']:
            raise RuntimeError('input exceeds max_input_tokens preflight bound')
        cost = reserve_usd(s, bound, s['max_output_tokens'])
        if u['reserved_calls'] + 1 > s['max_calls'] or u['reserved_usd'] + cost > s['max_cost_usd']:
            raise RuntimeError('call or cost budget exhausted')
        write_json(req_path, dict(key=key, request_sha256=h, reserved_usd=cost, input_bound=bound))
        started = time.monotonic()
        resp = None
        try:
            resp = self.transport(deepcopy(messages))
            if resp.get('finish_reason') != 'stop':
                raise ValueError(f"non-final response: {resp.get('finish_reason')}")
            if not isinstance(resp.get('text'), str) or not resp['text'].strip():
                raise ValueError('empty response text')
            result = dict(status='COMPLETED', request_sha256=h, provider_response=resp)
        except Exception as exc:
            result = dict(status='FAILED', request_sha256=h, provider_response=resp, error=f'{type(exc).__name__}: {exc}')
        result['elapsed_seconds'] = time.monotonic() - started
        write_json(res_path, result)  # raw text is kept even when it later fails parsing
        return result


def execute(run_dir, prepared_dir, settings, repeats, transport):
    prepared = Path(prepared_dir)
    manifest = json.loads((prepared / 'manifest.json').read_text(encoding='utf-8'))
    if sha_file(prepared / 'requests.jsonl') != manifest['requests_sha256']:
        raise RuntimeError('requests.jsonl changed after preparation')
    requests = read_jsonl(prepared / 'requests.jsonl')
    with Run(run_dir, settings, transport, manifest) as run:
        for rep in range(repeats):
            for r in requests:
                result = run.call(dict(r['key'], repeat=rep), r['messages'])
                if result['status'] != 'COMPLETED':
                    raise RuntimeError(result.get('error', 'provider failure'))
        return run.usage()


def collect(run_dir, task):
    """Parse journal responses into predictions; parse failures are kept, never repaired."""
    rows, failures = [], 0
    for req, res in journal_entries(run_dir):
        row = dict(key=req['key'], status=res['status'] if res else 'PENDING')
        if res and res['status'] == 'COMPLETED':
            try:
                row['prediction'] = parse_output(task, res['provider_response']['text'])
                row['status'] = 'PARSED'
            except Exception as exc:
                row['status'], row['error'] = 'PARSE_FAILED', f'{type(exc).__name__}: {exc}'
        failures += row['status'] != 'PARSED'
        rows.append(row)
    write_jsonl(Path(run_dir) / 'predictions.jsonl', rows)
    return dict(rows=len(rows), not_parsed=failures)


# ---------------------------------------------------------------- io / cli

def write_json(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    os.replace(tmp, path)


def write_jsonl(path, rows):
    Path(path).write_text(''.join(json.dumps(r, ensure_ascii=False, allow_nan=False) + '\n' for r in rows),
                          encoding='utf-8')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('prepare', help='retrieve cases and write request messages (no network)')
    a.add_argument('--task', choices=sorted(TASKS), required=True)
    a.add_argument('--split', choices=['training', 'development', 'evaluation'], required=True)
    a.add_argument('--conditions', nargs='+', choices=CONDITIONS, default=list(CONDITIONS))
    a.add_argument('--name', required=True, help='new directory under outputs/phase1_llm_v1/prepared/')
    a.add_argument('--cases-dir', help='override outputs/<case version>/')
    a.add_argument('--kli-notes', help='optional copy of the approved KLI text; rag_kli uses the bundled fixed text by default')
    a.add_argument('--cpi', help='JSON {"source": ..., "index_by_year": {"2023": ...}} for 2023 purchasing power')
    a.add_argument('--allow-nominal', action='store_true', help='1-B without CPI; non-final checks only')
    a.add_argument('--k', type=int, default=RetrievalConfig.k)
    a.add_argument('--max-per-family', type=int, default=RetrievalConfig.max_per_family)
    a.add_argument('--limit', type=int, help='first N queries only (pipeline checks)')
    a.add_argument('--final-evaluation', action='store_true', help='required for the evaluation split')
    r = sub.add_parser('run', help='send prepared requests (DeepSeek) or exercise the offline echo')
    r.add_argument('--prepared', required=True)
    r.add_argument('--name', required=True, help='run directory under outputs/phase1_llm_v1/runs/')
    r.add_argument('--settings', required=True)
    r.add_argument('--repeats', type=int, required=True)
    r.add_argument('--offline', action='store_true')
    r.add_argument('--live', action='store_true')
    r.add_argument('--approve-transmission', action='store_true',
                   help='confirms explicit approval to send KLIPS household inputs to DeepSeek')
    c = sub.add_parser('collect', help='parse responses into predictions.jsonl')
    c.add_argument('--run', required=True)
    c.add_argument('--task', choices=sorted(TASKS), required=True)
    args = p.parse_args(argv)

    if args.cmd == 'prepare':
        config = RetrievalConfig(k=args.k, max_per_family=args.max_per_family)
        m = prepare(args.task, args.split, args.conditions, args.cases_dir, args.kli_notes, args.cpi,
                    args.allow_nominal, config, OUT / 'prepared' / args.name, args.final_evaluation, args.limit)
        print(json.dumps({k: m[k] for k in ('status', 'task', 'split', 'conditions', 'queries', 'requests',
                                            'message_utf8_bytes')}, ensure_ascii=False, indent=2))
    elif args.cmd == 'run':
        if args.offline == args.live:
            p.error('choose exactly one of --offline or --live')
        if args.live and not args.approve_transmission:
            p.error('--live requires --approve-transmission (household data leaves this machine)')
        settings = json.loads(Path(args.settings).read_text(encoding='utf-8'))
        transport = OfflineTransport() if args.offline else DeepSeekTransport(validate_settings(settings))
        prepared = Path(args.prepared)
        if not prepared.is_absolute():
            prepared = OUT / 'prepared' / args.prepared
        print(json.dumps(execute(OUT / 'runs' / args.name, prepared, settings, args.repeats, transport), indent=2))
    else:
        print(json.dumps(collect(OUT / 'runs' / args.run, args.task), indent=2))


if __name__ == '__main__':
    main()
