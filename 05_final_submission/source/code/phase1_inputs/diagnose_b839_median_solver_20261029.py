"""Training-only solver diagnostic; never uses outer evaluation outcomes."""
import time,warnings,json
import prepare_b839_nested_20261027 as n
import numpy as np,joblib
from threadpoolctl import threadpool_limits
from sklearn.exceptions import ConvergenceWarning
import sklearn.linear_model._quantile as q
real_lp=q.linprog
certs=[]
def checked_lp(*a,**kw):
 r=real_lp(*a,**kw)
 assert r.success and r.status==0, (r.status,r.message)
 c=np.asarray(kw.get('c',a[0] if a else None));obj=float(c@r.x)
 dual=float(r.eqlin.marginals@kw['b_eq'])
 assert abs(obj-r.fun)<1e-6*max(1,abs(obj))
 assert abs(obj-dual)<1e-6*max(1,abs(obj))
 certs.append({'success':True,'relative_duality_gap':abs(obj-dual)/max(1,abs(obj)),'iterations':int(r.nit)})
 return r
q.linprog=checked_lp
roles=n.read(n.OUT/'folds_private.jsonl');xs={r['case_id']:r['model_input'] for r in n.read(n.OUT/'inputs_private.jsonl')};ys={r['case_id']:r['observed_output'] for r in n.read(n.OUT/'targets_private.jsonl')}
rows=[dict(**r,year=y) for r in roles for y in xs[r['case_id']]['target_years']]
features=[n.b.feature_row(xs[r['case_id']],r['year']) for r in rows]
def data(ids):
 return [features[i] for i in ids],np.array([[next(v for v in ys[rows[i]['case_id']]['years'] if v['reference_year']==rows[i]['year'])['items'][k]*n.b.factor(rows[i]['year'])/10000 for k in n.ITEMS] for i in ids]),n.b.weights([rows[i] for i in ids])
def objective(m,X,y,w,param):
 return np.average(.5*abs(y-m.predict(X)),axis=0,weights=w)+param*np.array([abs(e.coef_).sum() for e in m.named_steps['model'].estimators_])
report=[]
for label,fold,internal in [('previous_completed',0,False),('stalled_first_inner',4,True)]:
 tr,te,inner=n.splits(rows,fold);ids=inner[0][0] if internal else tr
 param=n.GRIDS['median_l1'][0] if internal else json.loads((n.OUT/'median_l1/fold0_audit.json').read_text())['parameter']
 X,y,w=data(ids);w*=len(w)/w.sum();m=n.ext.pipeline('median_l1',param)
 m.set_params(model__estimator__solver='highs-ipm',model__estimator__solver_options={'time_limit':180})
 t=time.time()
 with warnings.catch_warnings(),threadpool_limits(limits=2):
  warnings.simplefilter('error',ConvergenceWarning);m.fit(X,y,model__sample_weight=w)
 z={'test':label,'seconds':time.time()-t,'training_rows':len(ids),'features':len(m.named_steps['vectorize'].feature_names_),'optimal_lp_count':len(certs)}
 if not internal:
  old=joblib.load(n.OUT/'median_l1/fold0_model_private.joblib');a=objective(old,X,y,w,param);b=objective(m,X,y,w,param)
  z['max_objective_difference']=float(max(abs(a-b)));assert np.allclose(a,b,rtol=1e-6,atol=1e-6)
 report.append(z);print(json.dumps(z),flush=True)
n.save(n.OUT/'median_solver_diagnostic_20261029.json',{'tests':report,'certificates':certs,'outer_targets_used':False,'same_objective_verified':True})
