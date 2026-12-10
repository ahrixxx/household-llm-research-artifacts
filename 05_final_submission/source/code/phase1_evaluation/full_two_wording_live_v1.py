"""Frozen full-development two-wording launcher with explicit live dispatch."""
import argparse
import json
import os
from pathlib import Path

from core import ITEMS
from phase1_rag_v1 import ROOT, sha_file
import phase1_llm_v1 as old
import pooled_runner_v3 as pool
from full_two_wording_prepare_v1 import OUT
from full_development_preflight_20261014 import OUT as PRIOR, PILOT
from full_development_pool_v2 import SyntheticTransport


def load_key():
    if os.environ.get('DEEPSEEK_API_KEY','').strip():return
    # Local ignored .env only. Do not log credentials, shell-source, or interpolate.
    for line in (ROOT/'.env').read_text().splitlines():
        name,sep,value=line.strip().removeprefix('export ').partition('=')
        if sep and name.strip()=='DEEPSEEK_API_KEY':
            value=value.strip().strip('\"').strip("'")
            if value:os.environ['DEEPSEEK_API_KEY']=value
    if not os.environ.get('DEEPSEEK_API_KEY'):raise ValueError('Provider credential unavailable')


def validate_settings(s):
    old.validate_settings(s)
    pool.runner.DeepSeekTransport(s)
    expected=dict(provider='deepseek',base_url='https://api.deepseek.com',model='deepseek-flash',
                  thinking_mode='enabled',reasoning_effort='high',max_output_tokens=16384,
                  max_calls=20850,max_cost_usd=100,temperature=None,response_format='json_object',
                  usd_per_million_input_tokens=.3,usd_per_million_output_tokens=1.2,
                  input_variant='input_summary_compact_json',wordings=['original','paraphrase'])
    if any(s.get(k)!=v for k,v in expected.items()):raise ValueError('Frozen full-development settings changed')
    if s.get('plan_sha256')!=sha_file(OUT/'plan.json'):raise ValueError('Plan changed')
    return s


def execute(live=False,approve=False):
    report=json.loads((OUT/'plan.json').read_text())
    s=validate_settings(json.loads((OUT/'live_settings.json').read_text()))
    preparations={name:OUT/'prepared'/name for name in report['runs']}
    if set(preparations)!={'1a_original','1a_paraphrase','1b_original','1b_paraphrase'} or report['planned_calls']!=4170:
        raise ValueError('Full two-wording scope changed')
    for name,p in preparations.items():
        if sha_file(p/'manifest.json')!=report['runs'][name]['manifest_sha256']:raise ValueError('Prepared manifest changed')
    if live:
        if not approve:raise ValueError('Explicit live transmission flag required')
        # A previous alternative may not silently receive a fresh budget.
        for p in (PRIOR/'executions').glob('live_*'):
            if (p/'.batch.lock').exists() or any(p.glob('runs/*/journal/*.request.json')):
                raise RuntimeError('Prior full-development alternative dispatched; reconcile before launch')
        load_key()
        import openai
        factory=lambda:pool.runner.DeepSeekTransport(s)
        identity=pool.runner.DeepSeekTransport.identity
        dst=OUT/'live_v1'
    else:
        class SyntheticUsageTransport(SyntheticTransport):
            identity='offline_full_two_wording_settlement_test'
            def __call__(self,m):
                r=super().__call__(m);r.update(input_tokens=1000,output_tokens=2000);return r
        factory=SyntheticUsageTransport;identity=factory.identity;dst=OUT/'offline_live_launcher_v1'
    return pool.run_pool(dst,preparations,s,factory,identity)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--live',action='store_true')
    p.add_argument('--approve-transmission',action='store_true')
    a=p.parse_args()
    print(json.dumps(execute(a.live,a.approve_transmission),ensure_ascii=False))
