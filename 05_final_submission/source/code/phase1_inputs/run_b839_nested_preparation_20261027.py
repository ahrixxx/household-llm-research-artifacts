"""Local-only preparation supervisor; never starts the paid runner."""
import sys,json,subprocess,time,fcntl
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from prepare_b839_nested_20261027 import OUT,ROOT,GRIDS,read,save,sha,splits
CODE=Path(__file__).resolve().parent

def run_group(names):
 for name in names:
  with (OUT/(name+'.log')).open('a') as log:
   subprocess.run([sys.executable,str(CODE/'prepare_b839_nested_20261027.py'),name],stdout=log,stderr=subprocess.STDOUT,check=True,cwd=ROOT)

def main():
 with (OUT/'supervisor.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  save(OUT/'status.json',{'status':'NESTED_LOCAL_FITTING','new_api_calls':0,'started_at':time.time()})
  try:
   with ThreadPoolExecutor(2) as pool:
    fs=[pool.submit(run_group,['catboost_mae']),pool.submit(run_group,[n for n in GRIDS if n!='catboost_mae'])]
    for f in fs:f.result()
   subprocess.run([sys.executable,str(CODE/'build_b839_nested_requests_20261027.py')],check=True,cwd=ROOT)
   subprocess.run([sys.executable,str(CODE/'test_b839_nested_preflight_20261027.py')],check=True,cwd=ROOT)
   for n in GRIDS:
    d=OUT/n;a=json.loads((d/'complete.json').read_text());assert a['nested'] and sha(d/'predictions_private.jsonl')==a['prediction_sha256']
    for f in range(5):
     a=json.loads((d/f'fold{f}_audit.json').read_text());assert a['family_overlap']==0 and a['parameter_selection'].startswith('nested')
     assert sha(d/f'fold{f}_model_private.joblib')==a['model_sha256']
   save(OUT/'status.json',{'status':'NESTED_FITS_AND_BUNDLE_READY_FINAL_REVIEW_REQUIRED','new_api_calls':0,'finished_at':time.time(),'paid_launch_authorized':False})
  except BaseException as e:
   save(OUT/'status.json',{'status':'LOCAL_PREPARATION_FAILED','error_type':type(e).__name__,'new_api_calls':0});raise
if __name__=='__main__':main()
