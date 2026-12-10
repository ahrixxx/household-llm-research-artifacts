"""Training-family-only Ridge/RF and real persistence. Local development defaults are DRAFT."""
from datetime import date
import json
from pathlib import Path
import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction import DictVectorizer
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupKFold
from core import *

DRAFT = dict(status='DRAFT_DEVELOPMENT_ONLY', seed=20261009, folds=3,
             ridge_alpha=[1.,100.,10000.], rf_min_samples_leaf=[2,5,10], rf_n_estimators=200,
             rf_max_features=1.0, target='real2023_level_10000KRW', negative_prediction='clip_zero_and_report')


def features(task, x, d):
    """All structured input fields; no IDs/targets. Amounts real2023, dates relative to anchor."""
    years, anchor = years_anchor(task,x)
    base_date = date(anchor['reference_year'],1,1)
    out = {}
    skip = {'task','output_unit','unit','label','interpretation','classification','source','source_variable'}
    def visit(value, path, year):
        if isinstance(value,dict):
            year=value.get('reference_year',value.get('interview_year',value.get('event_year',year)))
            for k,v in value.items():
                if k not in skip:
                    if k=='code' and path.endswith('.occupation') and v is not None:
                        # An old KSCO code must not share the same category with a newer revision.
                        out[f'{path}.{k}']=f"KSCO{value.get('revision','unknown')}:{v}"
                    else:
                        visit(v,f'{path}.{k}',year)
        elif isinstance(value,list):
            out[path+'.length']=float(len(value))
            for i,v in enumerate(value): visit(v,f'{path}[{i}]',year)
        elif value is None:
            out[path]=None
        elif isinstance(value,bool):
            out[path]=str(value)
        elif isinstance(value,(int,float)):
            if path.endswith('.code') or path.endswith('.revision') or path.endswith('member_index'):
                out[path]=str(value)
            elif '_krw' in path or '.items.' in path:
                out[path]=d(value,year)/10000
            else:
                out[path]=float(value)
        elif isinstance(value,str):
            try:
                parsed=date.fromisoformat(value)
            except ValueError:
                out[path]=value
            else:
                out[path+'.days_from_anchor']=(parsed-base_date).days
    visit(x,'input',anchor['reference_year'])
    return out


class Fill(BaseEstimator,TransformerMixin):
    """Fit medians/schema on training fold only; missingness flag is always present."""
    def fit(self,X,y=None):
        self.keys_=sorted({k for r in X for k in r})
        self.numeric_={k for k in self.keys_ if any(isinstance(r.get(k),(int,float)) for r in X)}
        self.medians_={k:float(np.median([r[k] for r in X if isinstance(r.get(k),(int,float))])) for k in self.numeric_}
        return self
    def transform(self,X):
        rows=[]
        for r in X:
            v={}
            for k in self.keys_:
                value=r.get(k)
                if k in self.numeric_:
                    missing=not isinstance(value,(int,float))
                    v[k]=self.medians_[k] if missing else value
                    v[k+'.missing']=float(missing)
                else:
                    v[k]=str(value) if value is not None else '__MISSING__'
            rows.append(v)
        return rows


def model(name,param,config):
    reg=Ridge(alpha=param,solver='lsqr') if name=='ridge' else RandomForestRegressor(
        n_estimators=config['rf_n_estimators'], min_samples_leaf=param, max_features=config['rf_max_features'],
        random_state=config['seed'], n_jobs=2)
    steps=[('fill',Fill()),('vectorize',DictVectorizer(sparse=True))]
    if name=='ridge': steps.append(('scale',StandardScaler(with_mean=False)))
    return Pipeline(steps+[('model',reg)])


def fit_predict(task,train_inputs,train_targets,query_inputs,families,d,config=None):
    config=config or DRAFT
    tr,ty,q=unique(train_inputs),unique(train_targets),unique(query_inputs)
    if set(tr)!=set(ty): raise ValueError('Training input/target mismatch')
    if set(tr)&set(q): raise ValueError('Training/query case overlap')
    tf={families[i] for i in tr}; qf={families[i] for i in q}
    if tf&qf: raise ValueError('Training/query FAMILY leakage')
    if len(qf)!=len(q): raise ValueError('Query must have one case per independent family')
    ids=sorted(tr); qids=sorted(q)
    X=[features(task,tr[i]['model_input'],d) for i in ids]
    Q=[features(task,q[i]['model_input'],d) for i in qids]
    Y=np.array([observed(task,ty[i],years_anchor(task,tr[i]['model_input'])[0],d).ravel()/10000 for i in ids])
    groups=[families[i] for i in ids]
    cv=list(GroupKFold(n_splits=config['folds']).split(X,Y,groups))
    predictions={'persistence':[dict(case_id=i,prediction=persistence(task,q[i]['model_input'],d)) for i in qids]}
    fitted={}; report=dict(config=config,train_cases=len(ids),train_families=len(tf),query_cases=len(qids),models={})
    for name,params in [('ridge',config['ridge_alpha']),('rf',config['rf_min_samples_leaf'])]:
        candidates=[]
        for param in params:
            losses=[]
            for train,test in cv:
                m=model(name,param,config)
                m.fit([X[i] for i in train],Y[train])
                pred=np.maximum(m.predict([X[i] for i in test]),0)
                losses.extend(np.abs(pred-Y[test]).mean(axis=1).tolist())
            candidates.append(dict(parameter=param,training_group_cv_mae=float(np.mean(losses)*10000)))
        best=min(candidates,key=lambda v:v['training_group_cv_mae'])['parameter']
        m=model(name,best,config); m.fit(X,Y); raw=m.predict(Q)*10000
        report['models'][name]=dict(selected_parameter=best,candidates=candidates,
                                   negative_cells_clipped=int((raw<0).sum()),total_cells=int(raw.size))
        output=np.maximum(raw,0)
        predictions[name]=[dict(case_id=i,prediction=nominal_prediction(task,output[a].reshape(-1,12),
                                    years_anchor(task,q[i]['model_input'])[0],d)) for a,i in enumerate(qids)]
        fitted[name]=m
    return predictions,report,fitted
