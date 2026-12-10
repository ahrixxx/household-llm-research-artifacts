"""Read-only audit and descriptive results of the approved C590 calculation."""
import json
import hashlib
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path
from phase2_benchmark590_population_20261119 import OUT as RUN
from phase2_benchmark590_runner_20261119 import ROOT,Worker,Store,locked,atomic,digest
from phase2_benchmark590_pairs_20261119 import verify_records,metric_rows,summarize

OUT=ROOT/'outputs/phase2_benchmark590_population_results_20261119'

def stats(values):
    if not values:return dict(n=0,mean=None,median=None,sample_sd=None,min=None,max=None)
    return dict(n=len(values),mean=statistics.mean(values),median=statistics.median(values),
                sample_sd=statistics.stdev(values) if len(values)>1 else None,min=min(values),max=max(values))

def main():
    if OUT.exists():raise ValueError('Preserve existing analysis; use new version')
    with locked(RUN):
        progress=json.loads((RUN/'progress.json').read_text())
        assert progress['run_state'] in ['COMPLETE','FINISHED_WITH_FAILURES'],'Run still unfinished'
        context=json.loads((RUN/'manifest_private.json').read_text());store=Store(RUN,context)
        assert store.status()['not_started']==store.status()['solver_checkpoint']==0
        for name,sha in context['sources'].items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==sha
        worker=Worker();rows=[];failures=[];monthly=[];checked=0;reused=0
        for rid in context['population']:
            result=store.read(rid,'result');failed=store.read(rid,'failure');solved=store.read(rid,'solver')
            if failed is not None:
                assert result is None
                failures.append(dict(record_id=rid,failure=failed,solver_status=solved['status'] if solved else None,
                    kkt_residual=solved.get('kkt_residual') if solved else None,
                    objective_spread=solved.get('objective_spread') if solved else None,
                    run_diagnostics=solved.get('runs') if solved else None))
                continue
            assert result is not None and solved['status']=='SOLVED' and solved['kkt_residual']<1e-5
            env=worker.environment(rid)
            assert digest(env.contract())==context['environment_contract_sha256'][rid]
            records=result['replay']['records'];assert len(records)==24
            verify_records(env,records)
            values=metric_rows(records);summary=summarize(values);initial=env.initial_state()
            assert summary['deposit_end_krw']==initial['deposit_krw']+summary['deposit_net_transfer_krw']+summary['deposit_interest_krw']
            assert summary['deposit_out_krw']==summary['automatic_withdrawal_krw']+summary['voluntary_withdrawal_krw']
            assert result['metrics']['arrears24_krw']==0
            assert result['metrics']['terminal_status']=='FINITE_STATIONARY_CONTINUATION'
            if rid in context['reuse_registry']:
                ref=context['reuse_registry'][rid]
                assert result['reuse_provenance']==ref
                assert digest(records)==ref['records_sha256'] and digest(result['replay']['actions'])==ref['actions_sha256']
                reused+=1
            init_assets=initial['cash_krw']+initial['deposit_krw']
            rows.append(dict(record_id=rid,**summary,initial_financial_assets_krw=init_assets,
                financial_asset_change_krw=summary['financial_assets_end_krw']-init_assets,
                month1_consumption_krw=values[0]['consumption14_nominal_krw'],
                month24_consumption_krw=values[-1]['consumption14_nominal_krw'],
                last_month_change_percent=result['metrics']['last_change_percent'],
                kkt_residual=solved['kkt_residual'],reused=rid in context['reuse_registry']))
            monthly.append(values);checked+=24
        n=len(rows);assert n+len(failures)==590 and reused==5
        metrics={key:stats([r[key] for r in rows]) for key in rows[0] if key not in ['record_id','reused','months']}
        bymonth=[]
        for i in range(24):
            bymonth.append(dict(month=i+1,n=n,metrics={key:stats([v[i][key] for v in monthly]) for key in monthly[0][i] if key!='month'}))
        failure_counts=Counter((f['solver_status'] or f['failure']['error_type']) for f in failures)
        summary=dict(status='COMPLETED_WITH_REPORTED_FAILURES' if failures else 'ALL_COMPLETE',planned_households=590,
            completed_households=n,failed_households=len(failures),not_started=0,reused_households=reused,
            new_numerical_attempts=585,new_successful_households=n-reused,completion_percent=n/590*100,
            audited_months=checked,failure_reasons=dict(failure_counts),metrics_completed_only=metrics,
            deposit_net_inflow_households=sum(r['deposit_net_transfer_krw']>0 for r in rows),
            deposit_net_outflow_households=sum(r['deposit_net_transfer_krw']<0 for r in rows),
            financial_assets_increased_households=sum(r['financial_asset_change_krw']>0 for r in rows),
            financial_assets_decreased_households=sum(r['financial_asset_change_krw']<0 for r in rows),
            completed_with_ending_arrears=0,source_plan_sha256=digest(context),
            source_progress=progress,paid_calls=0,llm_comparison_available=False,zero_imputation=False,
            interpretation='C-only reduced rational benchmark, not human data or a causal UBI effect',
            failures_not_automatically_retried=True)
        OUT.mkdir();atomic(OUT/'households_private.json',rows);atomic(OUT/'failures_private.json',failures)
        atomic(OUT/'monthly_summary.json',bymonth);atomic(OUT/'summary.json',summary)
        atomic(OUT/'validation.json',dict(status='PASS_COMPLETED_LEDGER_AUDIT_WITH_FAILURES_RETAINED',
            completed=n,failed=len(failures),months_replayed=checked,reused_actions_records_hash_unchanged=reused,
            every_completed_kkt_pass=True,deposit_stock_flow_identities=True,ending_arrears_zero=True,
            new_solves_during_analysis=0,paid_calls=0))
        print(json.dumps({k:v for k,v in summary.items() if k not in ['metrics_completed_only','source_progress']},ensure_ascii=False))
        print(json.dumps({k:metrics[k] for k in ['consumption14_nominal_krw','consumption14_real2023_krw','deposit_net_transfer_krw','financial_assets_end_krw','initial_financial_assets_krw','financial_asset_change_krw','month1_consumption_krw','month24_consumption_krw','last_month_change_percent']},ensure_ascii=False))

if __name__=='__main__':main()
