"""Reuse completed CV, refit selected model, recover prediction-only schema failure."""
import os,json
import extend_v6_baselines_20261020 as e
b=e.base
if __name__=='__main__':
 prior=b.OUT/'extension_status.json'
 backup=b.OUT/'extension_failed_prediction_status.json'
 if not backup.exists():backup.write_bytes(prior.read_bytes())
 status={'status':'RUNNING_RECOVERY','pid':os.getpid(),'completed_models':['lasso'],'failed_models':[],'reused_cv_folds':9,'phase':'selected_model_refit','api_calls':0}
 b.save(prior,status)
 try:
  b.fit('catboost_mae',resume=True)
  status.update(phase='scoring',completed_models=['lasso','catboost_mae']);b.save(prior,status)
  b.score(names=['ridge','lasso','median_l1','rf_mse','rf_mae','gbm_mae','catboost_mae'])
  status.update(status='COMPLETE',phase='complete');b.save(prior,status)
 except BaseException as exc:
  status.update(status='STOPPED_REVIEW_REQUIRED',error=type(exc).__name__);b.save(prior,status);raise
