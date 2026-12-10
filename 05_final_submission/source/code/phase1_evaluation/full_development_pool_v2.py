"""CLI for the full development pool. Default is offline; live is explicit."""
import argparse
import json
import os
from pathlib import Path

from core import ITEMS  # initializes the local RAG import path
from phase1_rag_v1 import ROOT, sha_file
import phase1_llm_v1 as old
import pooled_runner_v2 as pool
import spending_median_v5 as median
from full_development_preflight_20261014 import OUT, PILOT


class SyntheticTransport:
    identity='offline_full_development_synthetic_not_llm'

    def __call__(self,messages):
        # Validate pipeline shape only, never use actual consumption targets.
        x=json.loads(messages[1]['content'])['target_household']
        task='1a' if 'past_2022' in x else '1b'
        normalized=[dict(role='system',content=median.system_prompt(task)),messages[1]]
        return median.OfflineTransport()(normalized)


def execute(variant, settings=None, live=False, approve=False):
    report=json.loads((OUT/'preflight.json').read_text())
    preparations={f'{t}_{variant}':OUT/'prepared'/f'{t}_{variant}' for t in ('1a','1b')}
    for t in ('1a','1b'):
        if sha_file(preparations[f'{t}_{variant}']/'manifest.json') != report['tasks'][t]['variants'][variant]['manifest_sha256']:
            raise ValueError('Preflight preparation changed')
    if live:
        if not approve or settings is None:
            raise ValueError('Full-development live run requires reviewed settings and explicit transmission flag')
        if settings.get('preflight_sha256') != sha_file(OUT/'preflight.json') or settings.get('input_variant')!=variant:
            raise ValueError('Settings must identify the reviewed full-development preflight and variant')
        if settings.get('base_url')!='https://api.deepseek.com' or settings.get('model')!='deepseek-flash':
            raise ValueError('Preserve provider/model; version a separate comparison for changes')
        if settings.get('max_output_tokens')!=16384:
            raise ValueError('Preserve the 16384 output limit')
        if settings['max_calls']>10425:
            raise ValueError('Five attempts maximum for 2085 draws')
        other='original' if variant=='input_summary' else 'input_summary'
        candidates=[OUT/'executions'/f'live_{v}{suffix}'
                    for v in ('original','input_summary') for suffix in ('','_v2')
                    if not (v==variant and suffix=='_v2')]
        for sibling in candidates:
            if (sibling/'.batch.lock').exists() or any(sibling.glob('runs/*/journal/*.request.json')):
                raise RuntimeError('Another version/alternative dispatched; reconcile scope and budget first')
        # Check local prerequisites before creating any dispatch reservation.
        if not os.environ.get('DEEPSEEK_API_KEY', '').strip():
            raise ValueError('Load DEEPSEEK_API_KEY from the local ignored environment before launch')
        import openai  # fail before journaling if the SDK is unavailable
        transport_factory=lambda:pool.runner.DeepSeekTransport(settings)
        identity=pool.runner.DeepSeekTransport.identity
    else:
        settings=json.loads((PILOT/'epochs/output16384_v2/1a_pilot_original_settings.json').read_text())
        settings.update(max_calls=10425,max_cost_usd=100000,
                        _note='SYNTHETIC ONLY: large test ceiling is not an authorized live budget')
        transport_factory=SyntheticTransport
        identity=SyntheticTransport.identity
    return pool.run_pool(OUT/'executions'/f'{"live" if live else "offline"}_{variant}_v2',
                         preparations,settings,transport_factory,identity)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--variant',choices=['original','input_summary'],required=True)
    p.add_argument('--live',action='store_true')
    p.add_argument('--approve-transmission',action='store_true')
    p.add_argument('--settings',type=Path)
    args=p.parse_args()
    settings=json.loads(args.settings.read_text()) if args.settings else None
    print(json.dumps(execute(args.variant,settings,args.live,args.approve_transmission),ensure_ascii=False))
