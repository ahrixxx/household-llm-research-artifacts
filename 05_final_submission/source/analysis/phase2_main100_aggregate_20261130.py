"""Read-only batch1/batch2/pooled v53 aggregation. Never invokes a model/optimizer."""
import argparse,hashlib,json,statistics
from pathlib import Path
from collections import Counter
from itertools import combinations
from phase2_main50_inputs_20261130 import HousingInputs,BaseEnvironment,Environment,Information,ROOT
from phase2_integrated_v53.store import digest
ROSTER=ROOT/'outputs/phase2_main100_batches_20261130/combined_roster_private.json'
CONDITIONS=['B','C','D0','D1']
RECORDS='records_prompt_v53_full_memory'


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def roster():
    rows=json.loads(ROSTER.read_text())
    original=json.loads((ROOT/'outputs/phase2_main50_frozen_20261130/roster_private.json').read_text())
    summary=json.loads((ROSTER.parent/'summary.json').read_text())
    second=ROSTER.parent/'batch2_roster_private.json'
    if sha(second)!=summary['batch2_roster_sha256']:raise ValueError('SECOND_ROSTER_CHANGED')
    for p,h in summary['first_batch_files_sha256'].items():
        if sha(ROOT/p)!=h:raise ValueError('FIRST_ROSTER_CHANGED')
    expected=[dict(r,batch=1)for r in original]+[dict(r,batch=2)for r in json.loads(second.read_text())]
    if rows!=expected or len({r['family']for r in rows})!=100:raise ValueError('ROSTER_MEMBERSHIP_CHANGED')
    return rows

def environments(rows):
    inputs=HousingInputs();info=Information()
    hs={r['record_id']:r for r in map(json.loads,(ROOT/'outputs/phase2_main700_frozen_20261112/roster_private.jsonl').read_text().splitlines())}
    for r in rows:
        h=hs[r['record_id']];p=inputs.policies[r['record_id']]
        for c in CONDITIONS:
            e=BaseEnvironment(h,inputs.market,c,p['ui_schedule'],p['payment_schedules_by_condition'][c],p['expiry_D1']if c=='D1'else[None]*24,p['priority_caps'],inputs)
            yield r,c,Environment.wrap(e,info)

class Reader:
    def __init__(self,root,ns):self.root=Path(root)/RECORDS/digest(ns);self.ns=ns;self.hashes={}
    def keys(self,kind):return sorted(p.stem for p in (self.root/kind).glob('*.json'))
    def get(self,kind,key):
        p=self.root/kind/(key+'.json')
        if not p.exists():return None
        data=p.read_bytes();self.hashes[str(p)]=hashlib.sha256(data).hexdigest();r=json.loads(data)
        if r['namespace']!=self.ns or r['id']!=kind+'/'+key or r['data_hash']!=digest(r['data']):raise ValueError('RECORD_HASH_OR_IDENTITY_MISMATCH')
        return r['data']
    def verify_unchanged(self):return all(sha(p)==h for p,h in self.hashes.items())


def month_metrics(ex,obs):
    c=ex['calculation'];a=ex['action'];s=ex['closing_state'];m=s['month_completed'];f=1 if m<=12 else 111.59/114.18
    grant=obs['cash_transfer_krw']+sum(x['amount_krw']for x in obs['cbdc_grants']);mp=c['mandatory_payment']
    assert sum(a['consumption_krw'].values())==c['consumption_total_krw']
    assert c['consumption_cash_krw']+c['cbdc_used_krw']==c['consumption_total_krw']
    return dict(month=m,consumption=c['consumption_total_krw'],real_consumption=c['consumption_total_krw']*f,
        cash_consumption=c['consumption_cash_krw'],cbdc_consumption=c['cbdc_used_krw'],payment=grant,real_payment=grant*f,
        cbdc_grant=sum(x['amount_krw']for x in obs['cbdc_grants']),cbdc_expired=sum(x['expired_krw']for x in ex['cbdc_expired']),
        deposit_in=max(a['deposit_delta_krw'],0),deposit_out=max(-a['deposit_delta_krw'],0),automatic_withdrawal=mp['automatic_deposit_withdrawal_krw'],voluntary_withdrawal=mp['voluntary_withdrawal_krw'],
        buy=c['buy_gross_krw'],sell=c['sale_gross_krw'],buy_units=a['buy_units'],sell_units=a['sell_units'],
        interest=c['deposit_interest_krw'],dividend=c['dividend_cash_krw'],etf_price_gain=c['etf_price_gain_krw'],
        other_cash_spending=c['other_cash_spending_total_krw'],rent_current=c['current_rent_paid_krw'],rent_old_arrears=c['old_rent_arrears_paid_krw'],
        cash_end=s['cash_krw'],deposit_end=s['deposit_krw'],etf_end=ex['etf_value_krw'],financial_assets_end=s['cash_krw']+s['deposit_krw']+ex['etf_value_krw'],
        cbdc_end=sum(x['amount_krw']for x in s['cbdc_lots']),arrears_end=sum(s['arrears_krw'].values())+s['rent_arrears_krw'],late_cost_end=sum(c['late_cost_remaining_krw'].values()) if isinstance(c['late_cost_remaining_krw'],dict) else c['late_cost_remaining_krw'],
        consumption_items=dict(a['consumption_krw']))


def read_path(reader,r,c,env,allow_synthetic=False):
    out=dict(household=r['sample_id'],batch=r['batch'],condition=c,status='NOT_STARTED',months=[],completed_cycles=0,diagnostic_failure_records=0,technical_error=None)
    try:
        cfg=reader.get('config','run')
        if cfg is None:
            if reader.keys('execution'):raise ValueError('EXECUTION_WITHOUT_CONFIG')
            return out
        if cfg['engine']!='phase2_integrated_v53_full_memory' or digest(cfg['environment'])!=digest(env.contract()):raise ValueError('INCOMPATIBLE_ENGINE_OR_ENVIRONMENT')
        synthetic=cfg['model'].get('network')is False or cfg['model'].get('not_real_behavior')is True or 'SYNTHETIC'in str(cfg['model'])
        if synthetic and not allow_synthetic:raise ValueError('SYNTHETIC_NOT_RESEARCH_OUTCOME')
        state=reader.get('state','initial')
        if state!=env.initial_state():raise ValueError('INITIAL_STATE_MISMATCH')
        keys=reader.keys('execution')
        if keys!=[f'm{m:03d}'for m in range(1,len(keys)+1)] or len(keys)>24:raise ValueError('GAP_OR_OUTSIDE_HORIZON')
        complete_gap=False
        for m,key in enumerate(keys,1):
            ex=reader.get('execution',key);obs=env.observe(state,m);opened=env.open_month(state,m,obs)
            recorded=reader.get('event',key+'_ledger_environment')
            if recorded is None:recorded=reader.get('event',key+'_environment')
            if recorded is None or recorded['observed']!=obs or reader.get('state',key+'_open')!=opened:raise ValueError('MONTH_CONTEXT_MISMATCH')
            preview=env.preview(opened,obs,ex['requested_action'])
            if not preview['valid'] or any(ex.get(k)!=v for k,v in preview.items()):raise ValueError('LEDGER_REPLAY_MISMATCH')
            if ex['calculation']['liquid_asset_identity_residual_krw']!=0 or reader.get('state',key+'_close')!=ex['closing_state']:raise ValueError('CLOSING_STATE_MISMATCH')
            marker=reader.get('event',key+'_complete')
            if marker is None:complete_gap=True
            else:
                if complete_gap:raise ValueError('CYCLE_GAP')
                out['completed_cycles']+=1
            out['months'].append(month_metrics(ex,obs));state=ex['closing_state']
        for key in reader.keys('failure'):reader.get('failure',key);out['diagnostic_failure_records']+=1
        out['status']='COMPLETE'if out['completed_cycles']==24 else 'EXECUTED_AWAITING_CYCLE'if len(keys)>out['completed_cycles'] else 'PARTIAL_WITH_FAILURE'if out['diagnostic_failure_records']and keys else 'FAILED_NO_EXECUTION'if out['diagnostic_failure_records']else 'PARTIAL'if keys else 'INITIALIZED'
        if sum(x['cbdc_grant']for x in out['months'])!=sum(x['cbdc_consumption']+x['cbdc_expired']for x in out['months'])+(out['months'][-1]['cbdc_end']if keys else 0):raise ValueError('CBDC_IDENTITY')
    except (ValueError,KeyError,TypeError,AssertionError)as exc:
        out['status']='INVALID';out['technical_error']=str(exc)or type(exc).__name__;out['months']=[];out['completed_cycles']=0
    return out


def dist(values):
    v=list(values);q=statistics.quantiles(v,n=4,method='inclusive')if len(v)>1 else ([v[0]]*3 if v else [None]*3)
    return dict(n=len(v),mean=statistics.mean(v)if v else None,median=statistics.median(v)if v else None,household_sd=statistics.stdev(v)if len(v)>1 else None,q25=q[0],q75=q[2],positive=sum(x>0 for x in v),zero=sum(x==0 for x in v),negative=sum(x<0 for x in v))

def totals(rows):
    if not rows:return None
    return {k:(rows[-1][k]if k.endswith('_end')else sum(r[k]for r in rows))for k in rows[0]if k not in ['month','consumption_items']}

def compare(paths,horizon):
    index={(p['household'],p['condition']):p for p in paths};ids=sorted({p['household']for p in paths});pairs=[]
    for left,right in combinations(CONDITIONS,2):
        full=[];common=[]
        for h in ids:
            a,b=index[h,left],index[h,right];n=min(len(a['months']),len(b['months']),horizon)
            if n:
                ta,tb=totals(a['months'][:n]),totals(b['months'][:n]);row=dict(household=h,months=n,differences={k:tb[k]-ta[k]for k in ta},payment=tb['payment'],real_payment=tb['real_payment'])
                common.append(row)
                if n==horizon and min(a['completed_cycles'],b['completed_cycles'])>=horizon:full.append(row)
        keys=full[0]['differences']if full else []
        mpc=None
        if left=='B':
            eligible=[r for r in full if r['payment']>0];real=[r for r in full if r['real_payment']>0]
            mpc=dict(household_ratios=dist(r['differences']['consumption']/r['payment']for r in eligible),aggregate_ratio=sum(r['differences']['consumption']for r in eligible)/sum(r['payment']for r in eligible)if eligible else None,
                real_household_ratios=dist(r['differences']['real_consumption']/r['real_payment']for r in real),real_aggregate_ratio=sum(r['differences']['real_consumption']for r in real)/sum(r['real_payment']for r in real)if real else None,undefined_zero_payment=len(full)-len(eligible))
        pairs.append(dict(comparison=right+'-'+left,planned_pairs=len(ids),complete_pairs=len(full),difference_statistics={k:dist(r['differences'][k]for r in full)for k in keys},mpc=mpc,complete_households=full,common_observed_period=common))
    return pairs

def aggregate(paths):
    reports={}
    for label,batch in [('batch1',1),('batch2',2),('combined',None)]:
        group=[p for p in paths if batch is None or p['batch']==batch]
        reports[label]=dict(planned_paths=len(group),statuses=dict(Counter(p['status']for p in group)),executed_months=sum(len(p['months'])for p in group),completed_cycles=sum(p['completed_cycles']for p in group),
            pairs_by_horizon={str(h):compare(group,h)for h in [1,3,4,6,12,24]},
            monthly_by_condition={c:[dict(month=m,metrics={k:dist(p['months'][m-1][k]for p in group if p['condition']==c and len(p['months'])>=m)for k in ['consumption','real_consumption','cash_consumption','cbdc_consumption','deposit_in','deposit_out','buy','sell','cash_end','deposit_end','etf_end','financial_assets_end']})for m in range(1,25)]for c in CONDITIONS})
    return reports


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--batch1-root',type=Path,default=ROOT/'outputs/phase2_main50_v53_live');ap.add_argument('--batch2-root',type=Path,default=ROOT/'outputs/phase2_main50_batch2_v53_live');ap.add_argument('--out',type=Path,required=True);ap.add_argument('--synthetic-validation',action='store_true');args=ap.parse_args()
    if args.out.exists():raise ValueError('Preserve previous aggregate; choose a new output')
    roots={1:args.batch1_root,2:args.batch2_root}
    if roots[1].resolve()==roots[2].resolve():raise ValueError('BATCH_ROOTS_MUST_DIFFER')
    readers=[];paths=[]
    for r,c,e in environments(roster()):
        reader=Reader(roots[r['batch']],dict(household=r['sample_id'],condition=c,repeat=0));readers.append(reader);paths.append(read_path(reader,r,c,e,args.synthetic_validation))
    report=aggregate(paths)
    if not all(s.verify_unchanged()for s in readers):raise ValueError('SOURCE_CHANGED_DURING_READ_RETRY_AFTER_SNAPSHOT')
    args.out.mkdir(parents=True)
    (args.out/'paths_private.json').write_text(json.dumps(paths,ensure_ascii=False))
    (args.out/'aggregate_private.json').write_text(json.dumps(report,ensure_ascii=False))
    (args.out/'source_hashes_private.json').write_text(json.dumps({p:h for s in readers for p,h in s.hashes.items()}))
    summary=dict(role='SYNTHETIC_VALIDATION_ONLY'if args.synthetic_validation else'RESEARCH_RECORD_AGGREGATION',households=100,paths=400,expected_path_months=9600,zero_imputation=False,paid_calls=0,source_unchanged=True,groups={k:{f:v[f]for f in ['planned_paths','statuses','executed_months','completed_cycles']}for k,v in report.items()})
    (args.out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()
