"""Canonical read-only aggregate: immutable original588 + explicitly recovered2."""
import argparse
import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path
from phase2_benchmark590_runner_20261119 import ROOT,Worker,scope,digest,atomic,IntegrityError
from phase2_benchmark590_population_20261119 import OUT as RUN
from phase2_benchmark590_pairs_20261119 import metric_rows,summarize,verify_records,llm,paired_row,aggregate

RECOVERY=ROOT/'outputs/phase2_benchmark590_recovery2_20261119'
INDEX=RECOVERY/'combined_index_private.json'
OUT=ROOT/'outputs/phase2_benchmark590_final_aggregate_20261119'


def validate_index(index,population,recovered_ids):
    ids=[r['record_id'] for r in index]
    if len(ids)!=len(set(ids)) or ids!=population:raise IntegrityError('Index order/membership/duplicate mismatch')
    if {r['record_id'] for r in index if r['origin']=='RECOVERY_TWO'}!=set(recovered_ids):
        raise IntegrityError('Recovery membership differs from original failures')
    for entry in index:
        expected='result' if entry['record_id'] in recovered_ids else 'body.data'
        if entry['result_selector']!=expected or entry['origin']!=('RECOVERY_TWO' if expected=='result' else 'ORIGINAL_588'):
            raise IntegrityError('Invalid source type')


def load_result(entry,manifest):
    p=Path(entry['path']);rid=entry['record_id']
    if hashlib.sha256(p.read_bytes()).hexdigest()!=entry['sha256']:raise IntegrityError('Indexed file changed')
    data=json.loads(p.read_text())
    if entry['origin']=='RECOVERY_TWO':
        if data['record_id']!=rid or data['source_plan_sha256']!=digest(manifest):raise IntegrityError('Recovery provenance mismatch')
        solver=data['recovered_solver'];result=data['result']
        if solver.get('acceptance_threshold_unchanged')!=1e-5:raise IntegrityError('Recovery threshold differs')
    else:
        b=data['body']
        if b['record_id']!=rid or b['stage']!='result' or b['context_sha256']!=digest(manifest) or data['sha256']!=digest(b):
            raise IntegrityError('Original result envelope mismatch')
        sx=json.loads((p.parent/'solver.json').read_text());sb=sx['body']
        if sx['sha256']!=digest(sb) or sb['context_sha256']!=digest(manifest) or sb['record_id']!=rid or sb['stage']!='solver':
            raise IntegrityError('Original solver envelope mismatch')
        solver=sb['data'];result=b['data']
    if solver['status']!='SOLVED' or solver['kkt_residual']>=1e-5:raise IntegrityError('Unverified solution')
    if len(result['replay']['records'])!=24 or result['metrics']['arrears24_krw']!=0:
        raise IntegrityError('Incomplete/unsupported result')
    return result


def describe(values):
    return dict(n=len(values),mean=statistics.mean(values),median=statistics.median(values),
                sample_sd=statistics.stdev(values) if len(values)>1 else None,min=min(values),max=max(values))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--llm-registry',type=Path)
    parser.add_argument('--out',type=Path,default=OUT);args=parser.parse_args()
    if args.out.exists():raise ValueError('Preserve previous aggregate; select new version')
    index=json.loads(INDEX.read_text());population=scope()['included_record_ids']
    failures=json.loads((ROOT/'outputs/phase2_benchmark590_population_results_20261119/failures_private.json').read_text())
    recovered={r['record_id'] for r in failures};validate_index(index,population,recovered)
    assert len(recovered)==2
    manifest=json.loads((RUN/'manifest_private.json').read_text())
    before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for folder in [RUN,RECOVERY] for p in folder.rglob('*') if p.is_file()}
    for name,sha in manifest['sources'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=sha:raise IntegrityError('Frozen source changed')
    worker=Worker();current=worker.context(population)
    if current['resolved_inputs_sha256']!=manifest['resolved_inputs_sha256'] or current['market_sha256']!=manifest['market_sha256']:
        raise IntegrityError('Current inputs differ')
    registry={}
    if args.llm_registry:
        for entry in json.loads(args.llm_registry.read_text()):
            rid=entry['record_id']
            if rid in registry or rid not in population:raise IntegrityError('Duplicate/outside LLM match')
            registry[rid]=entry
    old_rows={r['record_id']:r for r in json.loads((ROOT/'outputs/phase2_benchmark590_population_results_20261119/households_private.json').read_text())}
    households=[];monthly=[];pairs=[];pair_months=[];origins=Counter()
    for entry in index:
        rid=entry['record_id'];env=worker.environment(rid);result=load_result(entry,manifest)
        if digest(env.contract())!=manifest['environment_contract_sha256'][rid]:raise IntegrityError('Environment differs')
        verify_records(env,result['replay']['records'])
        values=metric_rows(result['replay']['records']);summary=summarize(values)
        if rid in old_rows:
            assert all(old_rows[rid][k]==v for k,v in summary.items()),'Original588 statistics changed'
        initial=env.initial_state();a0=initial['cash_krw']+initial['deposit_krw']
        assert summary['deposit_end_krw']==initial['deposit_krw']+summary['deposit_net_transfer_krw']+summary['deposit_interest_krw']
        households.append(dict(record_id=rid,origin=entry['origin'],**summary,
            initial_financial_assets_krw=a0,financial_asset_change_krw=summary['financial_assets_end_krw']-a0,
            month1_consumption_krw=values[0]['consumption14_nominal_krw'],month24_consumption_krw=values[-1]['consumption14_nominal_krw']))
        monthly.append(dict(record_id=rid,origin=entry['origin'],months=values));origins[entry['origin']]+=1
        try:ls,lr,note=llm(registry.get(rid),rid,worker)
        except (IntegrityError,ValueError,KeyError,OSError) as exc:ls,lr,note='INVALID',[],str(exc)
        pair,paired_months=paired_row(rid,'COMPLETE',values,ls,lr,lnote=note)
        pair['benchmark_origin']=entry['origin'];pairs.append(pair);pair_months.extend(paired_months)
    assert origins=={'ORIGINAL_588':588,'RECOVERY_TWO':2}
    metrics={k:describe([r[k] for r in households]) for k in households[0] if k not in ['record_id','origin','months']}
    months=[dict(month=m+1,metrics={k:describe([r['months'][m][k] for r in monthly]) for k in monthly[0]['months'][m] if k!='month'}) for m in range(24)]
    counts=dict(deposit_net_inflow=sum(r['deposit_net_transfer_krw']>0 for r in households),
        deposit_net_outflow=sum(r['deposit_net_transfer_krw']<0 for r in households),
        asset_increase=sum(r['financial_asset_change_krw']>0 for r in households),
        asset_decrease=sum(r['financial_asset_change_krw']<0 for r in households),
        asset_unchanged=sum(r['financial_asset_change_krw']==0 for r in households))
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in before.items())
    args.out.mkdir();atomic(args.out/'household_metrics_private.json',households)
    atomic(args.out/'monthly_paths_private.json',monthly);atomic(args.out/'monthly_summary.json',months)
    atomic(args.out/'household_pairs_private.json',pairs);atomic(args.out/'monthly_pairs_private.json',pair_months)
    paired_summary=aggregate(pairs);atomic(args.out/'pair_summary.json',paired_summary)
    report=dict(planned=590,completed=590,unresolved=0,source_counts=dict(origins),metrics=metrics,counts=counts,
        llm_complete_pairs=paired_summary['complete_pairs'],read_only=True,paid_calls=0,new_optimization_calls=0)
    atomic(args.out/'summary.json',report)
    atomic(args.out/'validation.json',dict(status='PASS_FINAL590',unique_households=590,months_audited=14160,
        original588_metrics_unchanged=True,source_files_unchanged=True,no_duplicate_recovery=True,
        ledger_replay_pass=True,deposit_stock_flow_pass=True,zero_imputation=False,
        index_sha256=hashlib.sha256(INDEX.read_bytes()).hexdigest(),code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    atomic(args.out/'source_hashes.json',before)
    print(json.dumps({k:v for k,v in report.items() if k!='metrics'},ensure_ascii=False))
    print(json.dumps({k:metrics[k] for k in ['consumption14_nominal_krw','initial_financial_assets_krw','deposit_net_transfer_krw','deposit_interest_krw','financial_assets_end_krw','month1_consumption_krw','month24_consumption_krw']},ensure_ascii=False))

if __name__=='__main__':main()
