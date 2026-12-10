"""Offline nested family CV. No provider access; outer outcomes never used for selection."""
import json,sys,shutil,fcntl,warnings
from pathlib import Path
import numpy as np
import joblib
from sklearn.model_selection import GroupKFold
from sklearn.exceptions import ConvergenceWarning
from threadpoolctl import threadpool_limits
from prepare_b839_oof_20261027 import ROOT,SOURCE,read,save,lines,sha,b,ext,ITEMS,OUT as OLD
OUT=OLD.with_name('b839_nested_20261027')
GRIDS={n:list(b.CONFIG[n]) for n in ['ridge','lasso','median_l1','rf_mse','rf_mae','gbm_mae','catboost_mae']}
PARAMS=GRIDS

def prepare():
 OUT.mkdir(exist_ok=False)
 names=['inputs_private.jsonl','targets_private.jsonl','folds_private.jsonl','prompt_basic.txt','prompt_hybrid_addendum.txt','repeat_candidate_order_private.jsonl','repeat_candidate_order.json']
 for n in names:shutil.copy2(OLD/n,OUT/n)
 p=json.loads((OLD/'preparation.json').read_text());p.pop('fixed_parameters',None)
 p.update(status='NESTED_LOCAL_PREPARATION_NO_API',candidate_grids=GRIDS,inner_folds=3,parameter_policy='For each outer fold, choose parameter by 3-fold family-grouped inner CV on outer training families only. Never reuse old selected values or fitted models.',files={n:sha(OUT/n) for n in names})
 save(OUT/'preparation.json',p)

def splits(rows,f):
 tr=[i for i,r in enumerate(rows) if r['fold']!=f];te=[i for i,r in enumerate(rows) if r['fold']==f]
 tf={rows[i]['family'] for i in tr};ef={rows[i]['family'] for i in te}
 assert not tf&ef
 inner=[]
 for a,v in GroupKFold(3).split(tr,groups=[rows[i]['family'] for i in tr]):
  a=[tr[i] for i in a];v=[tr[i] for i in v]
  af={rows[i]['family'] for i in a};vf={rows[i]['family'] for i in v}
  assert not af&vf and not (af|vf)&ef and af|vf==tf
  inner.append((a,v))
 assert sorted(i for _,v in inner for i in v)==sorted(tr)
 return tr,te,inner

def fit(name):
 p=json.loads((OUT/'preparation.json').read_text());assert p['candidate_grids']==GRIDS
 for n,h in p['files'].items():assert sha(OUT/n)==h
 roles=read(OUT/'folds_private.jsonl');xs={r['case_id']:r['model_input'] for r in read(OUT/'inputs_private.jsonl')};ys={r['case_id']:r['observed_output'] for r in read(OUT/'targets_private.jsonl')}
 rows=[dict(**r,year=y) for r in roles for y in xs[r['case_id']]['target_years']]
 features=[b.feature_row(xs[r['case_id']],r['year']) for r in rows]
 # Targets are materialized only by explicit training index; outer evaluation targets are never indexed.
 def targets(ids):return np.array([[next(v for v in ys[rows[i]['case_id']]['years'] if v['reference_year']==rows[i]['year'])['items'][k]*b.factor(rows[i]['year'])/10000 for k in ITEMS] for i in ids])
 def model_fit(param,ids):
  m=ext.pipeline(name,param);w=b.weights([rows[i] for i in ids]);w*=len(w)/w.sum()
  with warnings.catch_warnings():
   warnings.simplefilter('error',ConvergenceWarning)
   with threadpool_limits(limits=2):m.fit([features[i] for i in ids],targets(ids),model__sample_weight=w)
  return m
 dest=OUT/name;dest.mkdir(exist_ok=True);out=[]
 for f in range(5):
  tr,te,inner=splits(rows,f);rp=dest/f'fold{f}_audit.json';pp=dest/f'fold{f}_predictions_private.jsonl';mp=dest/f'fold{f}_model_private.joblib'
  if rp.exists():
   a=json.loads(rp.read_text());assert sha(pp)==a['predictions_sha256'] and sha(mp)==a['model_sha256'];out+=read(pp);continue
  scores=[]
  for param in GRIDS[name]:
   total=0.;den=0.
   for j,(it,iv) in enumerate(inner):
    cp=dest/f'fold{f}_candidate{param}_inner{j}.json'
    if cp.exists():z=json.loads(cp.read_text());assert z['source_hash']==sha(OUT/'preparation.json')
    else:
     m=model_fit(param,it)
     with threadpool_limits(limits=2):pred=np.maximum(m.predict([features[i] for i in iv]),0)
     y=targets(iv);assert pred.shape==y.shape and np.isfinite(pred).all()
     w=b.weights([rows[i] for i in iv]);z={'source_hash':sha(OUT/'preparation.json'),'weighted_absolute_error':float((abs(pred-y).mean(axis=1)*w).sum()),'weight_sum':float(w.sum()),'outer_evaluation_family_overlap':0,'inner_train_validation_overlap':0}
     save(cp,z);print(name,'outer',f,'candidate',param,'inner',j,'complete',flush=True)
    total+=z['weighted_absolute_error'];den+=z['weight_sum']
   scores.append({'parameter':param,'inner_family_mae_real2023':total/den*10000})
  selected=min(scores,key=lambda x:x['inner_family_mae_real2023'])['parameter'];m=model_fit(selected,tr)
  with threadpool_limits(limits=2):pred=np.maximum(m.predict([features[i] for i in te])*10000,0)
  assert pred.shape==(len(te),12) and np.isfinite(pred).all();joblib.dump(m,mp)
  with threadpool_limits(limits=2):again=np.maximum(joblib.load(mp).predict([features[i] for i in te])*10000,0)
  assert np.allclose(pred,again,rtol=0,atol=1e-6)
  rr=[dict(**rows[i],prediction_real2023=v.tolist()) for i,v in zip(te,pred)];lines(pp,rr);out+=rr
  save(rp,{'fold':f,'training_families':596,'evaluation_families':149,'family_overlap':0,'parameter':selected,'parameter_selection':'nested 3-fold family CV within outer training only','inner_scores':scores,'predictions_sha256':sha(pp),'model_sha256':sha(mp),'reload_prediction_check':'PASS'})
 assert len(out)==1021 and len({(r['case_id'],r['year']) for r in out})==1021
 lines(dest/'predictions_private.jsonl',out);save(dest/'complete.json',{'model':name,'rows':1021,'events':839,'folds':5,'prediction_sha256':sha(dest/'predictions_private.jsonl'),'nested':True})

if __name__=='__main__':
 if sys.argv[1]=='prepare':prepare()
 else:
  with (OUT/(sys.argv[1]+'.fit.lock')).open('a') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fit(sys.argv[1])
