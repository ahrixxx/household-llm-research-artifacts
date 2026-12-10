"""Prediction-only cash UBI addition to completed income probe; no fit/API/labels."""
from collections import Counter
from copy import deepcopy
import json
import joblib
import numpy as np
from audit_phase2_catboost_income_sensitivity_20261105 import ROOT,SRC,OUT,read,sha,scenario,b
DEST=ROOT/'outputs/phase2_catboost_cash_ubi_20261105'
EV=ROOT/'docs/evidence/phase2_catboost_cash_ubi_20261105.json'

def policy(x):
    members=[m for m in x['household_before_event']['members'] if m['residence']=='동거']
    assert members and all(type(m['age']) in (int,float) and m['age']>=0 for m in members)
    adults=sum(m['age']>=19 for m in members); minors=len(members)-adults
    return adults,minors,adults*1000000+minors*500000

def weighted(rr):
    ec=Counter(r['case_id'] for r in rr)
    fe={f:len({r['case_id'] for r in rr if r['family']==f}) for f in {r['family'] for r in rr}}
    w=np.array([1/fe[r['family']]/ec[r['case_id']] for r in rr]);return w/w.sum()

def summarize(rr):
    w=weighted(rr);avg=lambda a:float(np.dot(w,a))
    p=np.array([r['comparison_predictions'] for r in rr]);t=p.sum(axis=2);delta=t[:,2]-t[:,1]
    return {'events':len({r['case_id'] for r in rr}),'families':len({r['family'] for r in rr}),'year_rows':len(rr),
      'mean_monthly_cash_ubi_real2023':avg([r['monthly_cash_ubi_real2023'] for r in rr]),
      'mean_monthly_personal_labor_loss_real2023':avg([r['annual_loss_real2023']/12 for r in rr]),
      'mean_total_consumption':dict(zip(['income_retained','personal_income_removed','removed_plus_cash_ubi'],[avg(t[:,j]) for j in range(3)])),
      'mean_ubi_consumption_change':avg(delta),'mean_change_percent_vs_removed':(avg(t[:,2])/avg(t[:,1])-1)*100,
      'ubi_total_increase_fraction':avg((delta>1).astype(float)),
      'ubi_total_decrease_fraction':avg((delta < -1).astype(float)),
      'ubi_total_unchanged_within_1krw_fraction':avg((abs(delta)<=1).astype(float)),
      'ubi_total_exceeds_income_retained_fraction':avg((t[:,2]>t[:,0]+1).astype(float)),
      'item_changes':{label:{'income_retained':avg(p[:,0,k]),'income_removed':avg(p[:,1,k]),'income_removed_plus_ubi':avg(p[:,2,k]),'ubi_change':avg(p[:,2,k]-p[:,1,k]),'increase_fraction':avg((p[:,2,k]-p[:,1,k]>1).astype(float))} for k,label in enumerate(b.ITEMS.values())}}

def main():
    if EV.exists() or DEST.exists():raise FileExistsError('Preserve prior output')
    first=json.loads((ROOT/'docs/evidence/phase2_catboost_income_sensitivity_20261105.json').read_text())
    for p,h in first['source_hashes'].items():assert sha(ROOT/p)==h
    previous=OUT/'private_predictions.jsonl'
    assert sha(previous)==first['private_predictions_sha256']
    prior={(r['case_id'],r['year']):r for r in read(previous)}
    xs={r['case_id']:r['model_input'] for r in read(SRC/'inputs_private.jsonl')}
    roles=read(SRC/'folds_private.jsonl');records=[];support=Counter();max_replay=0.
    eligible={c for c,x in xs.items() if any(m['residence']=='동거' for m in x['household_before_event']['members'])}
    excluded={c for c in xs if c not in eligible}
    assert len(excluded)==1
    for f in range(5):
        model=joblib.load(SRC/f'catboost_mae/fold{f}_model_private.joblib')
        def predict(ff):
            matrix=model.named_steps['vectorize'].transform(ff)
            return np.maximum(np.column_stack([m.predict(matrix,thread_count=2) for m in model.named_steps['model'].models_])*10000,0)
        keys=[k for k,r in prior.items() if r['fold']==f and k[0] in eligible]
        scenarios={c:scenario(xs[c],1.) for c,y in keys}
        before=[b.feature_row(scenarios[c],y) for c,y in keys]
        replay=predict(before);expected=np.array([prior[k]['predictions'][-1] for k in keys])
        assert np.allclose(replay,expected,rtol=0,atol=1e-6);max_replay=max(max_replay,float(np.max(abs(replay-expected))))
        for c,z in scenarios.items():
            adults,minors,g=policy(xs[c])
            for inc in z['supplied_realized_household_income']:
                nominal_annual=12*g/b.factor(inc['reference_year'])
                inc['total_krw']+=nominal_annual;inc['components_krw']['transfers']+=nominal_annual
                assert abs(sum(inc['components_krw'].values())-inc['total_krw'])<1e-5
        after=[b.feature_row(scenarios[c],y) for c,y in keys]
        for a,z in zip(before,after):
            changed={k for k in a if a[k]!=z[k]}
            assert changed and all((k.startswith('input/supplied_realized_household_income/') or k.startswith('requested/income/')) and (k.endswith('/total_krw') or k.endswith('/components_krw/transfers')) for k in changed)
        pred=predict(after)
        tr=[inc for r in roles if r['fold']!=f for inc in xs[r['case_id']]['supplied_realized_household_income'] if inc['reference_year'] in xs[r['case_id']]['target_years']]
        max_income=max(i['total_krw']*b.factor(i['reference_year']) for i in tr)
        max_transfer=max(i['components_krw']['transfers']*b.factor(i['reference_year']) for i in tr)
        for j,(c,y) in enumerate(keys):
            adults,minors,g=policy(xs[c]);r=prior[(c,y)]
            inc=next(i for i in scenarios[c]['supplied_realized_household_income'] if i['reference_year']==y)
            support['cash_ubi_total_above_training_max']+=int(inc['total_krw']*b.factor(y)>max_income)
            support['cash_ubi_transfers_above_training_max']+=int(inc['components_krw']['transfers']*b.factor(y)>max_transfer)
            support['cash_ubi_annual_transfers_above_training_p99']+=int(inc['components_krw']['transfers']*b.factor(y)>np.quantile([i['components_krw']['transfers']*b.factor(i['reference_year']) for i in tr],.99))
            records.append({**{k:v for k,v in r.items() if k!='predictions'},'adults':adults,'minors':minors,'monthly_cash_ubi_real2023':g,
                'comparison_predictions':[r['predictions'][0],r['predictions'][-1],pred[j].tolist()]})
        print(f'fold {f}: cash UBI prediction complete',flush=True)
    assert len(records)==1019
    report={'status':'COMPLETED_PREDICTION_ONLY','date':'2026-11-05',
      'design':'Designated worker Y-1 earnings removed, then cash UBI added to annual total and transfer components in all supplied target years. Other observed job, benefit, household context fixed.',
      'excluded_events':{'no_co_resident_in_pre_event_roster':len(excluded),'excluded_year_rows':2,'policy':'omitted from all three paired conditions; no zero-person or imputed grant'},
      'policy_probe_assumptions':{'adult_monthly_real2023_krw':1000000,'minor_monthly_real2023_krw':500000,'adult_age_threshold':19,'population':'co-resident members at pre-event interview; age/group fixed','price_basis':'2023 real KRW, diagnostic convention only; not final phase2 price conversion','annual_ubi':'12 times household monthly amount, converted to target-year nominal KRW for original feature serializer'},
      'checks':{'no_ubi_replay_max_abs_error':max_replay,'source_hashes_unchanged':all(sha(ROOT/p)==h for p,h in first['source_hashes'].items()),'new_fits':0,'paid_calls':0,'target_label_files_read':0},
      'all':summarize(records),'primary_earner_ge50pct':summarize([r for r in records if r['income_share']>=.5]),
      'by_horizon':{str(h):summarize([r for r in records if r['horizon']==h]) for h in sorted({r['horizon'] for r in records})},
      'support_year_row_counts':dict(support),
      'source_hashes':{**first['source_hashes'],str(previous.relative_to(ROOT)):sha(previous)},
      'limitations':first['limitations']+['Cash only, no restricted wallet/expiry mechanism.','UBI amount and duration outside historical transfer support may yield extrapolation; no UBI behavioral validation.','2023 real-price convention and co-resident counts are diagnostic assumptions, not final phase2 execution decisions.','Prior social-insurance income kept as historical component; no new modeled unemployment-benefit entitlement added.']}
    assert report['checks']['source_hashes_unchanged']
    DEST.mkdir();p=DEST/'private_predictions.jsonl';p.write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in records));report['private_predictions_sha256']=sha(p)
    EV.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:report['all'][k] for k in ['mean_monthly_cash_ubi_real2023','mean_monthly_personal_labor_loss_real2023','mean_total_consumption','mean_ubi_consumption_change','ubi_total_increase_fraction','ubi_total_decrease_fraction']},ensure_ascii=False,indent=2))
    print(json.dumps(report['support_year_row_counts']))
if __name__=='__main__':main()
