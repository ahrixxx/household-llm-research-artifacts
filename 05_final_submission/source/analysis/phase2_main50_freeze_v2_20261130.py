"""Offline version lock; no provider/budget access, no paid execution entrypoint."""
import ast, hashlib, importlib.util, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/phase2_main50_ready_v2_20261130'
MANIFEST=OUT/'manifest.json'
ROOT_MODULES=['phase2_main50_execution_v2_20261130','phase2_main50_cognition_gate_v2_20261130','phase2_main50_profiles_20261130']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def closure():
    pending=list(ROOT_MODULES); seen=set(); files=set()
    while pending:
        name=pending.pop()
        if name in seen:continue
        seen.add(name); path=None
        for base in [ROOT/'analysis',ROOT/'code']:
            q=base.joinpath(*name.split('.'))
            if q.with_suffix('.py').is_file():path=q.with_suffix('.py');break
            if (q/'__init__.py').is_file():path=q/'__init__.py';break
        if path is None:continue
        files.add(path)
        # Freeze sibling product/policy JSON referenced through filesystem paths.
        if path.parent.name.startswith('phase2_integrated_'):files.update(path.parent.glob('*.json'))
        package=name if path.name=='__init__.py' else name.rpartition('.')[0]
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node,ast.Import):pending.extend(a.name for a in node.names)
            elif isinstance(node,ast.ImportFrom):
                mod=node.module or ''
                if node.level:
                    mod=importlib.util.resolve_name('.'*node.level+mod,package)
                pending.append(mod)
                pending.extend(mod+'.'+a.name for a in node.names)
    return files

def freeze():
    files=closure()
    for folder in ['phase2_main50_frozen_20261130','phase2_main50_inputs_20261130']:
        files.update((ROOT/'outputs'/folder).glob('*.json'))
        files.update((ROOT/'outputs'/folder).glob('*.jsonl'))
    profile=json.loads((ROOT/'outputs/phase2_main50_inputs_20261130/profile_manifest.json').read_text())
    files.update(ROOT/p for p in profile['source_sha256'])
    data=dict(version='v53_full_memory',input_encoding='full_inline_numbers',task_view_reduction=False,
        past_adopted_plan_reason=True,action_format='keep_or_absolute_patch',economic_rules_changed=False,
        cognition=dict(months=24,plan_horizon_months=3,reflection_every_months=3,recall_older_episode_limit=5),
        retry_policy='schema1_economic2_unknown0',first_month_review=True,four_month_semantic_review=True,
        intended_provider=dict(service='DeepSeek official',model='deepseek-flash',documented_version='DeepSeek-V4.1-Flash-1017',reasoning_effort='high',max_tokens=32768,offpeak_only=True),
        paid_execution_enabled=False,new_cny_budget_connected=False,
        scope='frozen50 same households B/C/D0/D1 24months repeat0; injected transport only',
        frozen_sha256={str(p.relative_to(ROOT)):sha(p) for p in sorted(files)})
    OUT.mkdir(exist_ok=True)
    if MANIFEST.exists() and json.loads(MANIFEST.read_text())!=data:raise ValueError('Frozen version changed: create a new version')
    MANIFEST.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    verify();print('Frozen',len(files),'local dependencies; paid calls 0')

def verify():
    m=json.loads(MANIFEST.read_text())
    from phase2_v53_freeze_20261130 import verify as verify_core
    verify_core()
    current={p:sha(ROOT/p) for p in m['frozen_sha256']}
    if not {str(p.relative_to(ROOT)) for p in closure()} <= set(current):raise ValueError('NEW_DEPENDENCY_NOT_FROZEN')
    if current!=m['frozen_sha256']:raise ValueError('V53_FROZEN_SOURCE_MISMATCH')
    return m

if __name__=='__main__':freeze()
