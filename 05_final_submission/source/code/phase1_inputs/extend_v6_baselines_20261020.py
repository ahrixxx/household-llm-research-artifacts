"""Authorized local Lasso/CatBoost additions; original split and input contract."""
import argparse
import json
from pathlib import Path
import time
import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.linear_model import Lasso
from sklearn.multioutput import MultiOutputRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.feature_extraction import DictVectorizer
import compare_v6_newcohort_baselines_20261020 as base

class NativeFrame(TransformerMixin, BaseEstimator):
    """Learn column/type schema on training fold only; native categorical features."""
    def fit(self, X, y=None):
        self.columns_ = sorted(set().union(*(r.keys() for r in X)))
        self.cat_ = [k for k in self.columns_ if any(isinstance(r.get(k),str) for r in X)]
        self.unobserved_ = {k for k in self.columns_ if all(r.get(k) is None for r in X)}
        self.cat_indices_ = [self.columns_.index(k) for k in self.cat_]
        self.feature_names_ = self.columns_
        return self
    def transform(self,X):
        cats=set(self.cat_)
        return [
            [(str(r[k]) if r.get(k) is not None else '__MISSING__') if k in cats
             else (float(r[k]) if k not in self.unobserved_ and r.get(k) is not None else np.nan)
             for k in self.columns_] for r in X]

class NativeCatBoost(BaseEstimator):
    def __init__(self,depth=6): self.depth=depth
    def fit(self,X,y,sample_weight=None):
        from catboost import CatBoostRegressor
        # Native categorical column indices are inferred from transformed training rows.
        cats=[j for j in range(len(X[0])) if isinstance(X[0][j],str)]
        self.models_=[]
        for k in range(y.shape[1]):
            m=CatBoostRegressor(loss_function='MAE',iterations=300,depth=self.depth,
                learning_rate=.05,l2_leaf_reg=3,random_seed=base.SEED,thread_count=2,
                verbose=False,allow_writing_files=False)
            m.fit(X,y[:,k],cat_features=cats,sample_weight=sample_weight)
            self.models_.append(m)
        return self
    def predict(self,X): return np.column_stack([m.predict(X) for m in self.models_])

old_pipeline=base.pipeline
base.CONFIG.update(lasso=[.01,.1,1.],catboost_mae=[4,6,8],catboost_iterations=300,
                   catboost_learning_rate=.05,catboost_encoding='native training-fold schema',
                   lasso_max_iter=100000,lasso_tol=1e-4)
def pipeline(name,param):
    if name=='lasso':
        return Pipeline([('fill',base.Fill()),('vectorize',DictVectorizer(sparse=True)),
            ('scale',StandardScaler(with_mean=False)),
            ('model',MultiOutputRegressor(Lasso(alpha=param,max_iter=100000,tol=1e-4),n_jobs=1))])
    if name=='catboost_mae':
        return Pipeline([('vectorize',NativeFrame()),('model',NativeCatBoost(depth=param))])
    return old_pipeline(name,param)
base.pipeline=pipeline

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['fit','score']);p.add_argument('--model')
    a=p.parse_args()
    if a.action=='fit':
        base.save(base.OUT/(a.model+'_extension_config.json'),base.CONFIG)
        base.fit(a.model)
    else:
        base.score(names=['ridge','lasso','median_l1','rf_mse','rf_mae','gbm_mae','catboost_mae'])
