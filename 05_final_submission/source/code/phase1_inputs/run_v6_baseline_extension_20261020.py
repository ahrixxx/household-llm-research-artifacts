"""Run approved additions and score only after all seven learned models finish."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor,as_completed
import compare_v6_newcohort_baselines_20261020 as b

if __name__=='__main__':
    script=Path(__file__).with_name('extend_v6_baselines_20261020.py')
    status={'status':'RUNNING','pid':os.getpid(),'completed_models':[], 'failed_models':[],
            'api_calls':0,'catboost_version':'1.2.10'}
    def save(): b.save(b.OUT/'extension_status.json',status)
    def fit(name):
        report=b.OUT/name/'fit_report.json'
        if report.exists(): return 0
        with (b.OUT/(name+'_extension.log')).open('w') as log:
            return subprocess.run([sys.executable,str(script),'fit','--model',name],
                stdout=log,stderr=subprocess.STDOUT).returncode
    save()
    with ThreadPoolExecutor(max_workers=2) as ex:
        jobs={ex.submit(fit,n):n for n in ['lasso','catboost_mae']}
        for job in as_completed(jobs):
            name=jobs[job];code=job.result()
            status['failed_models' if code else 'completed_models'].append(name);save()
            print(name,code,flush=True)
    if status['failed_models']:
        status['status']='STOPPED_REVIEW_REQUIRED';save();sys.exit(1)
    required=['ridge','median_l1','rf_mse','rf_mae','gbm_mae']
    status['status']='WAITING_EXISTING_MODELS';save()
    while not all((b.OUT/n/'fit_report.json').exists() for n in required):
        original=json.loads((b.OUT/'status.json').read_text())
        if original['status']=='STOPPED_REVIEW_REQUIRED':
            status['status']='STOPPED_EXISTING_MODEL_FAILURE';save();sys.exit(1)
        time.sleep(15)
    # Preserve first comparison if available; original scorer may still be finishing.
    while json.loads((b.OUT/'status.json').read_text())['status']=='RUNNING': time.sleep(5)
    old=b.OUT/'comparison.json'
    if old.exists(): (b.OUT/'comparison_before_extension.json').write_bytes(old.read_bytes())
    with (b.OUT/'extension_score.log').open('w') as log:
        code=subprocess.run([sys.executable,str(script),'score'],stdout=log,stderr=subprocess.STDOUT).returncode
    status['status']='STOPPED_SCORING_ERROR' if code else 'COMPLETE';save()
    print(status['status'],flush=True)
