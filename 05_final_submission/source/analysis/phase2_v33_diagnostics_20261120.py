"""Current mandatory-payment/ETF diagnostics. Read only; no model or paid calls."""
from copy import deepcopy
from collections import Counter
from itertools import combinations
from pathlib import Path
import json,hashlib
from phase2_v33_net_income_20261120 import OUTFLOW_FIELDS

def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
def lots(s):return sum(z['amount_krw']for z in s['cbdc_lots'])
def wealth(s,p):return s['cash_krw']+s['deposit_krw']+s['etf_units']*p

def financial(env,opened,obs,ex):
    requested=ex['requested_action'];rows={}
    for instrument,field in [('deposit','deposit_delta_krw'),('etf','buy_units')]:
        alt=deepcopy(requested);alt[field]=1
        probe=env.preview(deepcopy(opened),deepcopy(obs),alt);codes=[x['code']for x in probe['violations']]
        if requested[field]>0:status='SELECTED'
        elif probe['valid']:status='FEASIBLE_NOT_SELECTED'
        elif 'NEW_FINANCIAL_PURCHASE_WHILE_ARREARS' in codes:status='BLOCKED_BY_ARREARS_RULE'
        elif instrument=='deposit' and requested[field]<0:status='REPLACING_VOLUNTARY_WITHDRAWAL_INFEASIBLE'
        else:status='INFEASIBLE_WITH_OTHER_REQUESTED_CHOICES_FIXED'
        rows[instrument]=dict(classification=status,requested=requested[field],executed=ex['action'][field],probe_feasible=probe['valid'],violations=codes)
    return dict(instruments=rows,automatic_deposit_withdrawal_krw=ex['mandatory_payment']['automatic_deposit_withdrawal_krw'],requested_deposit_delta_krw=requested['deposit_delta_krw'],executed_deposit_delta_krw=ex['action']['deposit_delta_krw'],scope='Separate minimum positive deposit / one ETF unit probes. Other requested choices fixed; common mandatory payments recomputed. No global portfolio optimum or inferred motives.')

def mechanism(env,previous,opened,obs,ex,previous_price):
    a=ex['action'];c=ex['calculation'];end=ex['closing_state'];m=obs['month'];closeprice=env.market['monthly'][m-1]['close_price_krw']
    cons=c['consumption_total_krw'];use=c['cbdc_used_krw'];other=sum(c[k]for k in OUTFLOW_FIELDS if k!='consumption_cash_krw')
    inflow=opened['cash_krw']-previous['cash_krw']
    returns=previous['etf_units']*(obs['etf_price_krw']-previous_price)+end['etf_units']*(closeprice-obs['etf_price_krw'])+c['deposit_interest_krw']+c['dividend_cash_krw']-c['buy_fee_krw']-c['sell_fee_krw']
    delta=wealth(end,closeprice)-wealth(previous,previous_price)
    assert delta==inflow-cons+use-other+returns
    grant=sum(x['amount_krw']for x in obs['cbdc_grants']);expired=sum(x['expired_krw']for x in ex['cbdc_expired'])
    assert lots(previous)+grant==use+expired+lots(end)
    assert c['consumption_cash_krw']+use==cons
    room={k:a['consumption_krw'][k]-a['cbdc_use_krw'][k]for k in env.rules.cbdc_eligible_items}
    upper=min(sum(room.values()),lots(opened)-use);probes=[]
    for protected_first in [True,False]:
        alt=deepcopy(ex['requested_action']);left=upper
        order=sorted(room,key=lambda k:((k not in {'food','healthcare','communication','public_transport'})if protected_first else (k in {'food','healthcare','communication','public_transport'}),k))
        for k in order:
            n=min(left,room[k]);alt['cbdc_use_krw'][k]+=n;left-=n
        p=env.preview(deepcopy(opened),deepcopy(obs),alt)
        same=p['valid'] and p['action']['consumption_krw']==a['consumption_krw']
        probe=dict(valid=p['valid'],same_executed_consumption=same,violations=p['violations'])
        if same:
            pc=p['calculation'];pe=p['closing_state'];extra=pc['cbdc_used_krw']-use
            other_delta=sum(pc[k]-c[k]for k in OUTFLOW_FIELDS if k!='consumption_cash_krw')
            cash=pe['cash_krw']-end['cash_krw'];deposit_principal=pe['deposit_krw']-end['deposit_krw']-(pc['deposit_interest_krw']-c['deposit_interest_krw'])
            assert extra==cash+deposit_principal+other_delta
            probe.update(additional_cbdc_use_krw=extra,cash_retained_delta_krw=cash,deposit_principal_preserved_krw=deposit_principal,other_payments_delta_krw=other_delta,automatic_withdrawal_reduction_krw=ex['mandatory_payment']['automatic_deposit_withdrawal_krw']-p['mandatory_payment']['automatic_deposit_withdrawal_krw'],expiry_avoided_now_krw=expired-sum(x['expired_krw']for x in p['cbdc_expired']),allocation_residual_krw=0)
        probes.append(probe)
    return dict(month=m,consumption_krw=cons,cash_consumption_krw=c['consumption_cash_krw'],cbdc_consumption_krw=use,cbdc_grant_krw=grant,cbdc_expired_krw=expired,cbdc_remaining_krw=lots(end),net_external_cash_inflow_krw=inflow,other_cash_paid_krw=other,net_financial_return_krw=returns,financial_assets_change_krw=delta,cash_close_krw=end['cash_krw'],deposit_close_krw=end['deposit_krw'],etf_value_close_krw=end['etf_units']*closeprice,financial_assets_close_krw=wealth(end,closeprice),additional_redemption_upper_bound_krw=upper,upper_bound_reached=any(p.get('additional_cbdc_use_krw')==upper for p in probes),payment_probes=probes,accounting_residual_krw=0)

def audit_execution(env,previous,opened,obs,ex,previous_price):
    before=digest([previous,opened,obs,ex]);replay=env.preview(deepcopy(opened),deepcopy(obs),deepcopy(ex['requested_action']))
    assert replay['valid'] and all(replay[k]==ex[k]for k in replay),'Wrong ledger/environment or corrupted execution'
    row=dict(financial=financial(env,opened,obs,ex),mechanism=mechanism(env,previous,opened,obs,ex,previous_price))
    assert digest([previous,opened,obs,ex])==before
    return row

def condition_pairs(paths):
    out=[]
    for household in sorted({p['household']for p in paths}):
        ps={p['condition']:p for p in paths if p['household']==household}
        for left,right in combinations(['B','C','D0','D1'],2):
            x=ps.get(left,{}).get('months',[]);y=ps.get(right,{}).get('months',[]);n=min(len(x),len(y));rows=[]
            for i in range(n):
                a=x[i]['mechanism'];b=y[i]['mechanism']
                fields=['net_external_cash_inflow_krw','consumption_krw','cbdc_consumption_krw','other_cash_paid_krw','net_financial_return_krw','financial_assets_change_krw']
                d={k:b[k]-a[k]for k in fields}
                assert d['financial_assets_change_krw']==d['net_external_cash_inflow_krw']-d['consumption_krw']+d['cbdc_consumption_krw']-d['other_cash_paid_krw']+d['net_financial_return_krw']
                rows.append(dict(month=i+1,**d,residual_krw=0))
            out.append(dict(household=household,comparison=right+'-'+left,common_observed_months=n,complete24=len(x)==len(y)==24,months=rows,causal_mediation_claimed=False))
    return out

def review(root,records_name):
    from phase2_v24_mandatory_payment_20261119 import environments
    from phase2_etf_bridge_20261119 import ETFEnvironment
    root=Path(root);base=root/records_name
    if not base.is_dir():raise ValueError('Explicit existing records path required')
    # Actual settlement is unchanged for v32/v33. Never substitute old v22 rules.
    envs={(p,c):ETFEnvironment.wrap(e)for p,c,pf,e in environments()};paths=[]
    for folder in sorted(base.iterdir()):
        config=folder/'config/run.json'
        if not config.exists():continue
        ns=json.loads(config.read_text())['namespace'];env=envs[ns['household'],ns['condition']]
        previous=json.loads((folder/'state/initial.json').read_text())['data'];previous_price=env.market['monthly'][0]['trade_price_krw'];rows=[]
        files=sorted((folder/'execution').glob('m*.json'))
        for i,f in enumerate(files,1):
            r=json.loads(f.read_text());assert r['month']==i,'Nonconsecutive history';ex=r['data'];key=f'm{i:03d}'
            opened=json.loads((folder/'state'/f'{key}_open.json').read_text())['data']
            raw=folder/'event'/f'{key}_ledger_environment.json'
            if not raw.exists():raw=folder/'event'/f'{key}_environment.json'
            obs=json.loads(raw.read_text())['data']['observed']
            assert obs==env.observe(previous,i) and opened==env.open_month(previous,i,obs)
            rows.append(dict(month=i,**audit_execution(env,previous,opened,obs,ex,previous_price)))
            previous=ex['closing_state'];previous_price=env.market['monthly'][i-1]['close_price_krw']
        paths.append(dict(household=ns['household'],condition=ns['condition'],observed_months=len(rows),months=rows))
    return dict(paths=paths,pairs=condition_pairs(paths),financial_counts={k:dict(Counter(m['financial']['instruments'][k]['classification']for p in paths for m in p['months']))for k in ['deposit','etf']},observed_months=sum(p['observed_months']for p in paths),missing_filled_as_zero=False,paid_calls=0)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('--records',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    r=review(a.root,a.records);out=Path(a.output)
    if out.exists():raise ValueError('Refuse overwrite')
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in r.items()if k not in ['paths','pairs']},ensure_ascii=False))
