"""C590 operational runner. Default preparation only; CLI execution limited to C8 checks.

Population execution is deliberately unavailable until separately authorized.
Results certify a reduced full-payment subproblem, not global v24 optimality.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SCOPE = ROOT / 'outputs/phase2_benchmark590_scope_20261119/scope_private.json'
SCOPE_SHA = 'd7a1c34e26f5940415357702721ee23a7cfcd108d6cefd2455e46d29106e7bff'
DEFAULT_OUT = ROOT / 'outputs/phase2_benchmark590_runner_prepared_20261119'


class IntegrityError(RuntimeError):
    pass


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def atomic(path, value):
    """Flush file, atomic rename, then flush parent directory; no partial final JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.pending-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(encoded(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def locked(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / 'run.lock').open('a+') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def scope():
    if hashlib.sha256(SCOPE.read_bytes()).hexdigest() != SCOPE_SHA:
        raise IntegrityError('Frozen scope changed')
    data = json.loads(SCOPE.read_text())
    ids = data['included_record_ids']
    if len(ids) != 590 or len(set(ids)) != 590 or data['llm_comparison_record_ids'] != ids:
        raise IntegrityError('C590 matched membership changed')
    if data['benchmark_conditions'] != ['C'] or data['horizon_months'] != 24:
        raise IntegrityError('Only C, 24 months supported')
    for name, expected in data['source_sha256'].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise IntegrityError('Frozen scope input changed: ' + name)
    return data


class Worker:
    """No provider, old B/480 runner or zero-action fallback is reachable here."""
    def __init__(self):
        from phase2_housing_adapter_20261117 import HousingInputs
        from phase2_integrated_v24.environment import Environment
        from phase2_terminal8_20261119 import solve24, replay, metrics
        self.inputs = HousingInputs()
        self.Environment = Environment
        self.solve24, self.replay, self.metrics = solve24, replay, metrics
        self.roster = {r['record_id']: r for r in map(json.loads, (ROOT / 'outputs/phase2_main700_frozen_20261112/roster_private.jsonl').read_text().splitlines())}

    def environment(self, rid):
        h, p = self.roster[rid], self.inputs.policies[rid]
        if h['assets']['investment_krw'] != 0:
            raise IntegrityError('Initial ETF outside scope')
        return self.Environment(h, self.inputs.market, 'C', p['ui_schedule'],
                                p['payment_schedules_by_condition']['C'], [None] * 24,
                                p['priority_caps'], self.inputs)

    def context(self, population):
        # Capture all actually imported repository modules, including transitive adapters.
        sources = {}
        for module in list(sys.modules.values()):
            filename = getattr(module, '__file__', None)
            if filename and Path(filename).suffix == '.py':
                p = Path(filename).resolve()
                if p.is_relative_to(ROOT / 'analysis') or p.is_relative_to(ROOT / 'code'):
                    sources[str(p.relative_to(ROOT))] = hashlib.sha256(p.read_bytes()).hexdigest()
        sources[str(Path(__file__).resolve().relative_to(ROOT))] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        # Hash resolved inputs, not merely source filenames. No path optimization here.
        inputs = {}
        for rid in population:
            e = self.environment(rid)
            inputs[rid] = digest(dict(household=e.h, policy=self.inputs.policies[rid],
                insurance=[self.inputs.get(rid, m, 'C') for m in range(1, 25)],
                debt=[e.debt_for_month(m) for m in range(1, 25)],
                rent=[self.inputs.rent_claim(rid, m) for m in range(1, 25)]))
        import numpy, scipy
        return dict(version='C590_runner_v1', scope_sha256=SCOPE_SHA, condition='C', months=24,
            population=population, planned_denominator=590, sources=sources,
            resolved_inputs_sha256=inputs, market_sha256=digest(self.inputs.market),
            python=sys.version, numpy=numpy.__version__, scipy=scipy.__version__,
            population_execution_authorized=False, global_optimum_claimed=False)

    def solve(self, rid):
        return self.solve24(self.environment(rid), True)

    def finish(self, rid, solved):
        if solved['status'] != 'SOLVED':
            raise ValueError('Numerical solution not verified: ' + solved['status'])
        totals = solved['consumption_krw']
        if len(totals) != 24 or not all(math.isfinite(v) and v > 0 for v in totals):
            raise ValueError('Invalid consumption path')
        result = self.replay(self.environment(rid), totals)
        metrics = self.metrics(result)
        if (metrics['completed_months'] != 24 or metrics['arrears24_krw'] != 0
                or metrics['terminal_status'] != 'FINITE_STATIONARY_CONTINUATION'
                or metrics['diagnostic_only'] or result['scored']['score'] is None):
            raise ValueError('Terminal/common-ledger verification incomplete')
        for m, record in enumerate(result['records'], 1):
            settlement = record['settlement']
            if (not settlement['valid'] or settlement['closing_state']['month_completed'] != m
                    or settlement['calculation']['liquid_asset_identity_residual_krw'] != 0):
                raise ValueError('Monthly ledger verification failed')
        return dict(metrics=metrics, replay=result,
                    validation='VERIFIED_REDUCED_C24_PATH', global_v24_optimum_claimed=False)


class Store:
    """Call only while holding locked(out). Immutable artifacts + derived progress."""
    def __init__(self, out, context):
        self.out, self.context = Path(out), context
        self.key = digest(context)
        self.ids = context['population']
        self.manifest = self.out / 'manifest_private.json'
        if self.manifest.exists():
            if json.loads(self.manifest.read_text()) != context:
                raise IntegrityError('Code/input/runtime/selection mismatch; use a new version')
        else:
            if (self.out / 'households').exists():
                raise IntegrityError('Household data without manifest')
            atomic(self.manifest, context)

    def folder(self, rid):
        if rid not in self.ids:
            raise IntegrityError('ID outside frozen population')
        return self.out / 'households' / hashlib.sha256(str(rid).encode()).hexdigest()

    def read(self, rid, stage):
        path = self.folder(rid) / (stage + '.json')
        if not path.exists():
            return None
        try:
            envelope = json.loads(path.read_text())
            body = envelope['body']
            if (envelope['sha256'] != digest(body) or body['context_sha256'] != self.key
                    or body['record_id'] != rid or body['stage'] != stage):
                raise IntegrityError('Artifact checksum/identity mismatch')
            return body['data']
        except (ValueError, KeyError) as exc:
            raise IntegrityError('Unreadable checkpoint') from exc

    def save(self, rid, stage, data):
        if self.read(rid, stage) is not None:
            raise IntegrityError('Refuse to overwrite preserved artifact')
        body = dict(context_sha256=self.key, record_id=rid, stage=stage, data=data)
        atomic(self.folder(rid) / (stage + '.json'), dict(body=body, sha256=digest(body)))

    def status(self):
        counts = dict(completed=0, failed=0, solver_checkpoint=0, not_started=0)
        for rid in self.ids:
            solution = self.read(rid, 'solver')
            result = self.read(rid, 'result')
            failure = self.read(rid, 'failure')
            if result is not None and (solution is None or failure is not None):
                raise IntegrityError('Inconsistent completed artifacts')
            label = 'completed' if result is not None else 'failed' if failure is not None else 'solver_checkpoint' if solution is not None else 'not_started'
            counts[label] += 1
        return dict(planned_denominator=len(self.ids), **counts, condition='C', months=24,
                    paid_calls=0, population_execution_started=False)

    def progress(self, state, **extra):
        data = dict(self.status(), run_state=state, updated_utc=datetime.now(timezone.utc).isoformat(), **extra)
        atomic(self.out / 'progress.json', data)
        return data


def run_selected(store, worker, selected):
    if not selected or len(selected) > 8 or len(set(selected)) != len(selected) or not set(selected) <= set(store.ids):
        raise ValueError('Bounded explicit selection required; population execution disabled')
    store.status()  # Validate every saved household before dispatching anything.
    current = None
    try:
        for rid in selected:
            current = rid
            if store.read(rid, 'result') is not None or store.read(rid, 'failure') is not None:
                continue  # Failures require reviewed recovery in a new version, never silent retry.
            stage = 'solve'
            store.progress('RUNNING', active_record_id=rid, active_stage=stage)
            started = time.monotonic()
            try:
                solved = store.read(rid, 'solver')
                if solved is None:
                    solved = worker.solve(rid)
                    store.save(rid, 'solver', solved)
                stage = 'replay'
                store.progress('RUNNING', active_record_id=rid, active_stage=stage)
                result = worker.finish(rid, solved)
                store.save(rid, 'result', dict(result, wall_seconds_this_attempt=time.monotonic()-started))
            except IntegrityError:
                raise
            except Exception as exc:
                store.save(rid, 'failure', dict(stage=stage, error_type=type(exc).__name__,
                    message=str(exc), recorded_utc=datetime.now(timezone.utc).isoformat(),
                    zero_imputed=False, retry_authorized=False))
            store.progress('RUNNING')
    except BaseException:
        # A hard kill may leave RUNNING; next launch recovers from atomic artifacts.
        store.progress('INTERRUPTED', interrupted_record_id=current)
        raise
    return store.progress('BOUNDED_CHECK_FINISHED')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--verify-existing', nargs='+', choices=['mini%02d' % i for i in range(1, 9)])
    args = parser.parse_args()
    population = scope()['included_record_ids']
    worker = Worker()
    context = worker.context(population)
    with locked(args.out):
        store = Store(args.out, context)
        if args.verify_existing:
            if args.out.resolve() == DEFAULT_OUT.resolve():
                raise ValueError('Use a separate validation directory, preserve prepared production directory')
            profiles = list(map(json.loads, (ROOT / 'outputs/phase2_mini8_preflight_20261112/profiles_private.jsonl').read_text().splitlines()))
            lookup = {p['pilot_id']: p['record_id'] for p in profiles}
            result = run_selected(store, worker, [lookup[p] for p in args.verify_existing])
        else:
            result = store.progress('PREPARED_NO_EXECUTION')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
