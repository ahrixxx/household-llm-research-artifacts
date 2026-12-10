"""Read-only C590 paired tables. No optimizer dispatch or provider calls."""
import argparse
import csv
import hashlib
import json
import statistics
from pathlib import Path
from phase2_benchmark590_runner_20261119 import ROOT, Worker, scope, digest, IntegrityError, atomic
from phase2_integrated_v24.store import digest as record_digest

OUT=ROOT/'outputs/phase2_benchmark590_pairs_20261119'
RUN=ROOT/'outputs/phase2_benchmark590_new4_20261119/run'


def metric_rows(records):
    rows=[]
    for month,record in enumerate(records,1):
        ex=record['settlement'];c=ex['calculation'];s=ex['closing_state'];a=ex['action'];mp=c['mandatory_payment']
        if s['month_completed']!=month or not ex['valid']:
            raise ValueError('Nonconsecutive/invalid ledger')
        consumption=sum(a['consumption_krw'].values())
        if consumption!=c['consumption_total_krw']:
            raise ValueError('Consumption total mismatch')
        factor=1.0 if month<=12 else 111.59/114.18
        deposit=c['deposit_delta_krw']
        rows.append(dict(month=month,consumption14_nominal_krw=consumption,
            consumption14_real2023_krw=consumption*factor,
            allowance_nominal_krw=a['other_cash_spending_krw']['allowance'],
            gifts_donations_nominal_krw=a['other_cash_spending_krw']['gifts']+a['other_cash_spending_krw']['donations'],
            deposit_net_transfer_krw=deposit,deposit_in_krw=max(deposit,0),
            deposit_out_krw=max(-deposit,0),automatic_withdrawal_krw=mp['automatic_deposit_withdrawal_krw'],
            voluntary_withdrawal_krw=mp['voluntary_withdrawal_krw'],deposit_interest_krw=c['deposit_interest_krw'],
            etf_net_purchase_krw=c['buy_gross_krw']-c['sale_gross_krw'],
            cash_end_krw=s['cash_krw'],deposit_end_krw=s['deposit_krw'],
            etf_end_krw=ex['etf_value_krw'],safe_assets_end_krw=s['cash_krw']+s['deposit_krw'],
            financial_assets_end_krw=s['cash_krw']+s['deposit_krw']+ex['etf_value_krw']))
    return rows


def summarize(rows):
    if not rows:return None
    out={'months':len(rows)}
    for key in rows[0]:
        if key=='month':continue
        out[key]=rows[-1][key] if '_end_' in key else sum(r[key] for r in rows)
    out['financial_assets_end_real2023_krw']=out['financial_assets_end_krw']*(1 if len(rows)<=12 else 111.59/114.18)
    return out


def benchmark(run,rid,worker):
    manifest=json.loads((run/'manifest_private.json').read_text())
    if manifest['population']!=scope()['included_record_ids'] or manifest['condition']!='C' or manifest['months']!=24:
        raise IntegrityError('Benchmark scope mismatch')
    for name,sha in manifest['sources'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=sha:raise IntegrityError('Benchmark source changed')
    folder=run/'households'/hashlib.sha256(str(rid).encode()).hexdigest()
    def read(stage):
        p=folder/(stage+'.json')
        if not p.exists():return None
        x=json.loads(p.read_text());b=x['body']
        if x['sha256']!=digest(b) or b['context_sha256']!=digest(manifest) or b['record_id']!=rid or b['stage']!=stage:
            raise IntegrityError('Benchmark checksum mismatch')
        return b['data']
    result,failed,solver=read('result'),read('failure'),read('solver')
    if result is not None:
        if failed is not None or solver is None or solver['status']!='SOLVED':raise IntegrityError('Inconsistent result')
        e=worker.environment(rid);p=worker.inputs.policies[rid]
        actual=digest(dict(household=e.h,policy=p,insurance=[worker.inputs.get(rid,m,'C') for m in range(1,25)],debt=[e.debt_for_month(m) for m in range(1,25)],rent=[worker.inputs.rent_claim(rid,m) for m in range(1,25)]))
        if actual!=manifest['resolved_inputs_sha256'][rid] or digest(worker.inputs.market)!=manifest['market_sha256']:
            raise IntegrityError('Benchmark input mismatch')
        if len(result['replay']['records'])!=24:raise IntegrityError('Incomplete benchmark marked complete')
        verify_records(e,result['replay']['records'])
        return 'COMPLETE',metric_rows(result['replay']['records']),None
    if failed is not None:return 'FAILED',[],failed
    return ('SOLVER_CHECKPOINT' if solver is not None else 'NOT_COMPUTED'),[],None


def verify_records(e,records):
    previous=e.initial_state()
    for m,row in enumerate(records,1):
        observed=e.observe(previous,m);opened=e.open_month(previous,m,observed)
        ex=row['settlement'];preview=e.preview(opened,observed,ex['requested_action'])
        if row['observation']!=observed or row['opened']!=opened or any(ex.get(k)!=v for k,v in preview.items()):
            raise IntegrityError('Replay differs from common ledger')
        if not preview['valid']:raise IntegrityError('Invalid executed month')
        previous=preview['closing_state']


def llm(entry,rid,worker):
    if entry is None:return 'MISSING',[],None
    ns=entry['namespace']
    if ns['condition']!='C':return 'INCOMPATIBLE',[],'Condition is not C'
    directory=Path(entry['records_root'])/record_digest(ns)
    def read(kind,key):
        p=directory/kind/(key+'.json')
        if not p.exists():return None
        r=json.loads(p.read_text())
        if r['namespace']!=ns or r['data_hash']!=record_digest(r['data']) or r['id']!=kind+'/'+key:
            raise IntegrityError('LLM record identity/hash mismatch')
        return r['data']
    config=read('config','run')
    if config is None:return 'MISSING',[],'No run manifest'
    e=worker.environment(rid)
    if record_digest(config['environment'])!=record_digest(e.contract()):return 'INCOMPATIBLE',[],'Different household inputs/environment/payment version'
    if read('state','initial')!=e.initial_state():return 'INCOMPATIBLE',[],'Initial state differs'
    records=[];gap=False
    for m in range(1,25):
        key=f'm{m:03d}';ex=read('execution',key)
        if ex is None:gap=True;continue
        if gap:raise IntegrityError('Gap before later execution')
        ob=read('event',key+'_environment');opened=read('state',key+'_open')
        if ob is None or opened is None or read('state',key+'_close')!=ex['closing_state']:
            raise IntegrityError('Missing/mismatched execution context')
        records.append(dict(observation=ob['observed'],opened=opened,settlement=ex))
    verify_records(e,records)
    failures=list((directory/'failure').glob('*.json'))
    for p in failures:read('failure',p.stem)
    status='COMPLETE' if len(records)==24 else 'PARTIAL_WITH_FAILURE' if failures else 'PARTIAL' if records else 'FAILED' if failures else 'NOT_COMPUTED'
    return status,metric_rows(records),None


def paired_row(rid,bstatus,brows,lstatus,lrows,bnote=None,lnote=None):
    n=min(len(brows),len(lrows))
    full=bstatus==lstatus=='COMPLETE' and n==24
    row=dict(record_id=rid,benchmark_status=bstatus,llm_status=lstatus,
        benchmark_note=bnote,llm_note=lnote,common_months=n,complete_pair=full,
        benchmark24=summarize(brows) if bstatus=='COMPLETE' else None,
        llm24=summarize(lrows) if lstatus=='COMPLETE' else None,
        common_benchmark=summarize(brows[:n]),common_llm=summarize(lrows[:n]),
        delta_llm_minus_benchmark24=None)
    if full:row['delta_llm_minus_benchmark24']={k:row['llm24'][k]-v for k,v in row['benchmark24'].items() if k!='months'}
    monthly=[dict(record_id=rid,month=i+1,benchmark=brows[i],llm=lrows[i],delta_llm_minus_benchmark={k:lrows[i][k]-v for k,v in brows[i].items() if k!='month'}) for i in range(n)]
    return row,monthly


def aggregate(rows):
    from collections import Counter
    complete=[r for r in rows if r['complete_pair']]
    stats={}
    if complete:
        for k in complete[0]['delta_llm_minus_benchmark24']:
            values=[r['delta_llm_minus_benchmark24'][k] for r in complete]
            stats[k]=dict(n=len(values),mean=statistics.mean(values),median=statistics.median(values),
                sample_sd=statistics.stdev(values) if len(values)>1 else None,min=min(values),max=max(values))
    return dict(planned_denominator=len(rows),complete_pairs=len(complete),
        common_period_pairs=sum(r['common_months']>0 for r in rows),
        benchmark_status_counts=dict(Counter(r['benchmark_status'] for r in rows)),
        llm_status_counts=dict(Counter(r['llm_status'] for r in rows)),
        complete_pair_differences=stats,zero_imputation=False,
        financial_assets_definition='cash + deposit + ETF market value; not net worth',
        saving_measure='deposit net transfers, not income minus consumption; interest separate',
        effect_interpretation='descriptive paired model differences, not causal policy effects')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--benchmark-run',type=Path,default=RUN)
    p.add_argument('--llm-registry',type=Path);p.add_argument('--out',type=Path,default=OUT);a=p.parse_args()
    if a.out.exists():raise ValueError('Preserve prior report; select a new output directory')
    population=scope()['included_record_ids'];entries={}
    if a.llm_registry:
        for entry in json.loads(a.llm_registry.read_text()):
            rid=entry['record_id']
            if rid in entries or rid not in population:raise ValueError('Duplicate/out-of-scope LLM registry')
            entries[rid]=entry
    worker=Worker();rows=[];months=[]
    for rid in population:
        try:bs,br,bn=benchmark(a.benchmark_run,rid,worker)
        except (IntegrityError,ValueError,KeyError,OSError) as ex:bs,br,bn='INVALID',[],str(ex)
        try:ls,lr,ln=llm(entries.get(rid),rid,worker)
        except (IntegrityError,ValueError,KeyError,OSError) as ex:ls,lr,ln='INVALID',[],str(ex)
        row,monthly=paired_row(rid,bs,br,ls,lr,bn,ln);rows.append(row);months.extend(monthly)
    a.out.mkdir(parents=True)
    atomic(a.out/'household_pairs_private.json',rows);atomic(a.out/'monthly_pairs_private.json',months)
    summary=aggregate(rows);summary.update(population_execution_started=False,paid_calls=0,benchmark_run=str(a.benchmark_run),llm_registry=str(a.llm_registry) if a.llm_registry else None)
    summary['source_sha256']={str(q):hashlib.sha256(q.read_bytes()).hexdigest() for q in [Path(__file__),a.benchmark_run/'manifest_private.json',*(a.benchmark_run/'households').rglob('*.json'),*([a.llm_registry] if a.llm_registry else [])]}
    atomic(a.out/'summary.json',summary)
    flat=[]
    for row in rows:
        v={k:row[k] for k in ['record_id','benchmark_status','llm_status','common_months','complete_pair']}
        for side in ['benchmark24','llm24','delta_llm_minus_benchmark24']:
            for key in ['consumption14_nominal_krw','consumption14_real2023_krw','deposit_net_transfer_krw','safe_assets_end_krw','financial_assets_end_krw']:
                v[side+'_'+key]=row[side][key] if row[side] is not None else None
        flat.append(v)
    with (a.out/'household_pairs_private.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(flat[0]));writer.writeheader();writer.writerows(flat)
    print(json.dumps({k:v for k,v in summary.items() if k!='source_sha256'},ensure_ascii=False))

if __name__=='__main__':main()
