"""Prediction-only income probe. No fitting, providers, credentials or target labels.

Keep observed event/state/benefit context fixed. Replace every supplied target-year
income by CPI-equivalent Y-1 components, subtracting a fraction of the designated
worker's Y-1 earnings from labor and total. This is a partial-input sensitivity,
not a coherent no-jobloss/jobloss counterfactual or a policy rollout.
"""
from copy import deepcopy
from collections import Counter
import hashlib
import json
from pathlib import Path
import joblib
import numpy as np
import extend_v6_baselines_20261020 as ext
b = ext.base
ROOT = b.ROOT
SRC = ROOT/'outputs/phase1_evaluation_v1/b839_nested_20261027'
OUT = ROOT/'outputs/phase2_catboost_income_sensitivity_20261105'
EVIDENCE = ROOT/'docs/evidence/phase2_catboost_income_sensitivity_20261105.json'
LOSSES = [0., .25, .5, .75, 1.]

def read(p):
    return [json.loads(s) for s in p.read_text().splitlines()]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def scenario(x, loss):
    z = deepcopy(x)
    year = x['event_year']-1
    prior = next(r['income'] for r in x['past_observations'] if r['reference_year']==year)
    earnings = x['소득 기여도 요약']['개인 연간 세후 근로소득(원)']
    assert earnings > 0 and earnings <= prior['components_krw']['labor']
    assert abs(sum(prior['components_krw'].values())-prior['total_krw']) < 1
    for inc in z['supplied_realized_household_income']:
        ratio = b.factor(year)/b.factor(inc['reference_year'])
        inc['components_krw'] = {k: v*ratio for k,v in prior['components_krw'].items()}
        inc['components_krw']['labor'] -= loss*earnings*ratio
        inc['total_krw'] = (prior['total_krw']-loss*earnings)*ratio
        assert min(inc['components_krw'].values()) >= -1e-6
        assert abs(sum(inc['components_krw'].values())-inc['total_krw']) < 1e-5
    assert {k:v for k,v in z.items() if k!='supplied_realized_household_income'} == {k:v for k,v in x.items() if k!='supplied_realized_household_income'}
    return z

def main():
    OUT.mkdir(exist_ok=True)
    dest = OUT/'private_predictions.jsonl'
    if dest.exists() or EVIDENCE.exists():
        raise FileExistsError('Preserve completed probe')
    paths = [SRC/'inputs_private.jsonl', SRC/'folds_private.jsonl']
    for f in range(5):
        paths += [SRC/f'catboost_mae/fold{f}_{s}' for s in ['model_private.joblib','audit.json','predictions_private.jsonl']]
    hashes = {str(p.relative_to(ROOT)):sha(p) for p in paths}
    xs = {r['case_id']:r['model_input'] for r in read(paths[0])}
    roles = read(paths[1]); role = {r['case_id']:r for r in roles}
    assert len(xs)==len(roles)==839 and len({r['family'] for r in roles})==745
    records=[]; replay_max=0.; changed_checks=0; support_counts=Counter()
    for f in range(5):
        audit=json.loads((SRC/f'catboost_mae/fold{f}_audit.json').read_text())
        mp=SRC/f'catboost_mae/fold{f}_model_private.joblib'
        pp=SRC/f'catboost_mae/fold{f}_predictions_private.jsonl'
        assert sha(mp)==audit['model_sha256'] and sha(pp)==audit['predictions_sha256']
        train_f={r['family'] for r in roles if r['fold']!=f}
        test_f={r['family'] for r in roles if r['fold']==f}
        assert not train_f & test_f
        model=joblib.load(mp)
        def predict(ff):
            matrix=model.named_steps['vectorize'].transform(ff)
            return np.column_stack([m.predict(matrix,thread_count=2) for m in model.named_steps['model'].models_])
        saved=read(pp)
        keys=[(r['case_id'],r['year']) for r in saved]
        features=[b.feature_row(xs[c],y) for c,y in keys]
        replay=np.maximum(predict(features)*10000,0)
        expected=np.array([r['prediction_real2023'] for r in saved])
        replay_max=max(replay_max,float(np.max(abs(replay-expected))))
        assert np.allclose(replay,expected,rtol=0,atol=1e-6)
        # Marginal support only; this does not certify joint scenario support.
        train_income=[inc['total_krw']*b.factor(inc['reference_year']) for r in roles if r['fold']!=f for inc in xs[r['case_id']]['supplied_realized_household_income'] if inc['reference_year'] in xs[r['case_id']]['target_years']]
        lo,hi=min(train_income),max(train_income)
        predictions=[]; scenario_features=[]
        for loss in LOSSES:
            zz={c:scenario(xs[c],loss) for c,_ in keys}
            ff=[b.feature_row(zz[c],y) for c,y in keys]
            scenario_features.append(ff)
            pred=np.maximum(predict(ff)*10000,0)
            assert pred.shape==(len(keys),12) and np.isfinite(pred).all()
            predictions.append(pred)
            for i,(c,y) in enumerate(keys):
                inc=next(v for v in zz[c]['supplied_realized_household_income'] if v['reference_year']==y)
                value=inc['total_krw']*b.factor(y)
                support_counts[f'{loss}:below_train_min']+=int(value<lo)
                support_counts[f'{loss}:above_train_max']+=int(value>hi)
                assert abs(ff[i]['requested/income/total_krw']*10000-value)<1e-5
        # Both copies must change; all non-income features must remain identical.
        for a,z in zip(scenario_features[0],scenario_features[-1]):
            changed={k for k in a if a[k]!=z[k]}
            assert changed and 'requested/income/total_krw' in changed
            assert all(k.startswith('input/supplied_realized_household_income/') or k.startswith('requested/income/') for k in changed)
            changed_checks+=1
        for i,(c,y) in enumerate(keys):
            x=xs[c]; base=x['event_year']-1
            prior=next(v['income'] for v in x['past_observations'] if v['reference_year']==base)
            earnings=x['소득 기여도 요약']['개인 연간 세후 근로소득(원)']
            records.append(dict(case_id=c,family=role[c]['family'],fold=f,year=y,horizon=y-base,
                income_share=earnings/prior['total_krw'],income_before_real2023=prior['total_krw']*b.factor(base),
                annual_loss_real2023=earnings*b.factor(base),predictions=[p[i].tolist() for p in predictions]))
        print(f'fold {f}: replay and five scenarios complete ({len(keys)} year rows)',flush=True)
    assert len(records)==1021
    def summary(rr):
        families=Counter(r['family'] for r in rr)
        # Equal families, equal events per family, equal years per event.
        event_counts=Counter(r['case_id'] for r in rr)
        family_events={f:len({r['case_id'] for r in rr if r['family']==f}) for f in families}
        w=np.array([1/family_events[r['family']]/event_counts[r['case_id']] for r in rr]);w/=w.sum()
        p=np.array([r['predictions'] for r in rr]);total=p.sum(axis=2)
        avg=lambda v:float(np.dot(w,v))
        d=total[:,-1]-total[:,0]
        out={'events':len(event_counts),'families':len(families),'year_rows':len(rr),
             'mean_income_loss_share':avg(np.array([r['income_share'] for r in rr])),
             'scenarios':[],
             'full_loss_total_change_mean':avg(d),'full_loss_total_change_row_median':float(np.median(d)),
             'full_loss_total_decrease_fraction':avg((d < -1).astype(float)),
             'full_loss_total_increase_fraction':avg((d > 1).astype(float)),
             'full_loss_total_unchanged_within_1krw_fraction':avg((abs(d)<=1).astype(float)),
             'any_adjacent_total_increase_fraction':avg((np.diff(total,axis=1)>1).any(axis=1).astype(float)),
             'item_changes':{label:{'mean_before':avg(p[:,0,k]),'mean_full_loss':avg(p[:,-1,k]),'mean_change':avg(p[:,-1,k]-p[:,0,k]),'increase_fraction':avg((p[:,-1,k]-p[:,0,k]>1).astype(float))} for k,label in enumerate(b.ITEMS.values())}}
        for j,loss in enumerate(LOSSES):
            out['scenarios'].append({'lost_personal_earnings_fraction':loss,'mean_total_consumption':avg(total[:,j]),'mean_change_vs_zero_loss':avg(total[:,j]-total[:,0]),'change_in_mean_percent':(avg(total[:,j])/avg(total[:,0])-1)*100})
        return out
    report={'status':'COMPLETED_PREDICTION_ONLY','date':'2026-11-05','model':'Existing B839 nested CatBoost, held-out-family fold per event',
        'unit':'2023 real KRW per month (annual monthly-average consumption)',
        'design':'Replace all target-year annual income components with CPI-equivalent Y-1 composition; remove 0/25/50/75/100% of designated worker Y-1 labor income. All job, benefit, state and historical context held fixed.',
        'weighting':'equal families, equal events within family, equal years within event; medians explicitly unweighted year rows',
        'checks':{'replay_max_abs_error_krw':replay_max,'feature_change_scope_rows':changed_checks,'source_hashes_unchanged':all(sha(ROOT/p)==h for p,h in hashes.items()),'new_fits':0,'paid_calls':0,'outcome_label_files_read':0},
        'all':summary(records),'primary_earner_ge50pct':summary([r for r in records if r['income_share']>=.5]),
        'by_horizon':{str(h):summary([r for r in records if r['horizon']==h]) for h in sorted({r['horizon'] for r in records})},
        'marginal_income_support_year_row_counts':dict(support_counts),'source_hashes':hashes,
        'limitations':['Income-only partial dependence probe on existing jobloss event inputs; zero-loss income is not a no-jobloss scenario.','Historical target household state and benefit context held fixed; income scenarios may conflict with those observations.','No new benefit eligibility or six-month benefit schedule generated, no policy payment or monthly rollout.','Not the proposed phase2 300-household cohort; no causal income effect or MPC claim.','Training min/max is only marginal support; joint scenario support not certified.','No consumer response accuracy can be measured without scenario outcomes.']}
    assert report['checks']['source_hashes_unchanged']
    dest.write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in records))
    report['private_predictions_sha256']=sha(dest)
    EVIDENCE.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:report['all'][k] for k in ['scenarios','full_loss_total_decrease_fraction','full_loss_total_increase_fraction','any_adjacent_total_increase_fraction']},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
