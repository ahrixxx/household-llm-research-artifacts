"""Approval-gated C590 runner. Default: verify inputs and adopt five existing results.
No numerical solve occurs without --execute and a separately supplied approval file.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from phase2_benchmark590_runner_20261119 import (
    ROOT,Worker,Store,IntegrityError,scope,digest,atomic,locked,run_selected)
from phase2_benchmark590_pairs_20261119 import benchmark

OUT=ROOT/'outputs/phase2_benchmark590_population_prepared_v2_20261119'
SPEC=ROOT/'outputs/phase2_benchmark590_final_preflight_20261119/execution_spec_private.json'
SOURCES=[ROOT/'outputs/phase2_benchmark590_runner_validation_20261119',
         ROOT/'outputs/phase2_benchmark590_new4_20261119/run']


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def checked_source(source,rid,stage):
    manifest=json.loads((source/'manifest_private.json').read_text())
    path=source/'households'/hashlib.sha256(str(rid).encode()).hexdigest()/(stage+'.json')
    x=json.loads(path.read_text());body=x['body']
    if (x['sha256']!=digest(body) or body['context_sha256']!=digest(manifest)
            or body['record_id']!=rid or body['stage']!=stage):
        raise IntegrityError('Reuse checksum/identity mismatch')
    return body['data'],path


def make_plan(worker):
    spec=json.loads(SPEC.read_text())
    expected=json.loads((SPEC.parent/'audit_summary.json').read_text())['execution_spec_sha256']
    if digest(spec)!=expected:raise IntegrityError('Final audit specification changed')
    population=scope()['included_record_ids']
    if spec['population']!=population:raise IntegrityError('Population differs')
    for path,h in spec['source_sha256'].items():
        if sha(ROOT/path)!=h:raise IntegrityError('Code/JSON setting changed: '+path)
    current=worker.context(population)
    for key in ['resolved_inputs_sha256','market_sha256']:
        if current[key]!=spec[key]:raise IntegrityError('Resolved inputs changed')
    contracts={rid:digest(worker.environment(rid).contract()) for rid in population}
    if contracts!=spec['environment_contract_sha256']:raise IntegrityError('Full environment contract changed')
    old=json.loads((ROOT/'outputs/phase2_benchmark590_runner_prepared_20261119/manifest_private.json').read_text())
    for key in ['python','numpy','scipy']:
        if current[key]!=old[key]:raise IntegrityError('Numerical runtime changed')
    reused={}
    for source in SOURCES:
        for p in sorted((source/'households').glob('*/result.json')):
            rid=json.loads(p.read_text())['body']['record_id']
            if rid not in population or rid in reused:raise IntegrityError('Duplicate/outside reuse source')
            result,rp=checked_source(source,rid,'result');solved,sp=checked_source(source,rid,'solver')
            if solved['status']!='SOLVED' or solved['kkt_residual']>=1e-5:
                raise IntegrityError('Unverified reuse numerical solution')
            reused[rid]=dict(source_run=str(source),result_sha256=sha(rp),solver_sha256=sha(sp),
                source_manifest_sha256=sha(source/'manifest_private.json'),
                records_sha256=digest(result['replay']['records']),actions_sha256=digest(result['replay']['actions']))
    if len(reused)!=5:raise IntegrityError('Expected exactly five preserved validation households')
    sources=dict(spec['source_sha256']);sources[str(Path(__file__).relative_to(ROOT))]=sha(__file__)
    return dict(version='C590_population_v2',population=population,condition='C',months=24,
        planned_denominator=590,scope_sha256=current['scope_sha256'],sources=sources,
        resolved_inputs_sha256=current['resolved_inputs_sha256'],market_sha256=current['market_sha256'],
        environment_contract_sha256=contracts,python=current['python'],numpy=current['numpy'],scipy=current['scipy'],
        audit_spec_sha256=digest(spec),reuse_registry=reused,global_optimum_claimed=False,
        execution_requires_separate_approval=True,coefficient_spec=spec['coefficients'],terminal_spec=spec['terminal'],
        numerical_criteria=spec['optimization'])


def adopt(store,worker):
    """Validate all sources before writing; preserve old bodies under new provenance envelopes."""
    pending=[]
    for rid,ref in store.context['reuse_registry'].items():
        source=Path(ref['source_run']);solved,sp=checked_source(source,rid,'solver');result,rp=checked_source(source,rid,'result')
        if sha(sp)!=ref['solver_sha256'] or sha(rp)!=ref['result_sha256'] or sha(source/'manifest_private.json')!=ref['source_manifest_sha256']:
            raise IntegrityError('Reuse source changed after plan freeze')
        status,_,_=benchmark(source,rid,worker) # Replays original choices, never solves again.
        if status!='COMPLETE':raise IntegrityError('Source not fully verified')
        rechecked=worker.finish(rid,solved)
        if (rechecked['replay']!=result['replay'] or rechecked['metrics']!=result['metrics']):
            raise IntegrityError('Saved solution no longer reproduces original result')
        result=deepcopy(result);result['reuse_provenance']=ref
        for stage,data in [('solver',solved),('result',result)]:
            existing=store.read(rid,stage)
            if existing is not None and existing!=data:raise IntegrityError('Adopted result differs')
            if existing is None:pending.append((rid,stage,data))
        if store.read(rid,'failure') is not None:raise IntegrityError('Reuse collides with failure')
    for rid,stage,data in pending:store.save(rid,stage,data)


class PopulationStore(Store):
    def __init__(self,out,context):
        super().__init__(out,context)
        p=self.out/'progress.json'
        self.started=json.loads(p.read_text()).get('population_execution_started',False) if p.exists() else False
        # Verify every artifact once on open/resume; do not reread all large
        # household ledgers on every progress update while holding the run lock.
        self._status_cache=super().status()
    def _label(self,rid):
        solution,result,failure=(self.read(rid,k) for k in ('solver','result','failure'))
        if result is not None and (solution is None or failure is not None):
            raise IntegrityError('Inconsistent completed artifacts')
        return 'completed' if result is not None else 'failed' if failure is not None else 'solver_checkpoint' if solution is not None else 'not_started'
    def save(self,rid,stage,data):
        before=self._label(rid)
        super().save(rid,stage,data)
        after=self._label(rid)
        self._status_cache[before]-=1
        self._status_cache[after]+=1
    def status(self):
        return dict(self._status_cache)
    def progress(self,state,**extra):
        return super().progress(state,population_execution_started=self.started,**extra)


def check_approval(approval,context,out):
    if not isinstance(approval,dict) or approval.get('authorized') is not True:
        raise PermissionError('Separate explicit population execution approval required')
    expected=dict(plan_sha256=digest(context),run_directory=str(Path(out).resolve()),
                  condition='C',months=24,households=590,scope='offline_rational_population_only')
    if any(approval.get(k)!=v for k,v in expected.items()):
        raise PermissionError('Approval does not match frozen run specification')
    if not isinstance(approval.get('user_instruction_reference'),str) or not approval['user_instruction_reference'].strip():
        raise PermissionError('User instruction reference required; preparation is not approval')


def execute_population(store,worker,approval):
    check_approval(approval,store.context,store.out)
    if len(store.ids)!=590 or len(set(store.ids))!=590 or store.context['condition']!='C' or store.context['months']!=24:
        raise IntegrityError('Unexpected full-run scope')
    store.status()
    approval_path=store.out/'execution_approval.json'
    if approval_path.exists():
        if json.loads(approval_path.read_text())!=approval:raise IntegrityError('Execution approval changed')
    else:atomic(approval_path,approval)
    store.started=True
    # Bounded runner keeps per-household safeguards; complete/failure artifacts skipped.
    for start in range(0,590,8):run_selected(store,worker,store.ids[start:start+8])
    status=store.status()
    state='FINISHED_WITH_FAILURES' if status['failed'] else 'COMPLETE'
    return store.progress(state)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--approval-file',type=Path)
    parser.add_argument('--out',type=Path,default=OUT)
    args=parser.parse_args()
    # Reject absent approval before opening/creating a run, let alone numerical work.
    if args.execute and args.approval_file is None:raise PermissionError('No execution approval file supplied')
    worker=Worker();plan=make_plan(worker)
    approval=json.loads(args.approval_file.read_text()) if args.approval_file else None
    if args.execute:check_approval(approval,plan,args.out)
    with locked(args.out):
        store=PopulationStore(args.out,plan);adopt(store,worker)
        if args.execute:status=execute_population(store,worker,approval)
        else:status=store.progress('PREPARED_REUSED_FIVE_NO_NEW_SOLVES')
        atomic(args.out/'readiness.json',dict(plan_sha256=digest(plan),reused_households=5,
              new_population_execution_authorized=approval is not None and args.execute,
              remaining_households=status['not_started'],paid_calls=0))
    print(json.dumps(status,ensure_ascii=False))

if __name__=='__main__':main()
