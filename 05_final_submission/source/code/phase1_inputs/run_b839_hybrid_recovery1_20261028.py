"""Gated B839 runner: durable dispatch, no retries, off-peak guard, batch stop."""
import json,sys,os,time,hashlib,fcntl,signal,subprocess
from pathlib import Path
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
from prepare_b839_nested_20261027 import OUT,ROOT,read,save,sha
from b839_hybrid_format_recovery_20261028 import parse
BUNDLE=OUT/'hybrid_requests';LIVE=OUT/'hybrid_recovery1'
STOP=False
def key(r):return r['case_id'],r['arm'],r['repeat']
def digest(r):return hashlib.sha256(json.dumps(r,sort_keys=True).encode()).hexdigest()
def append(p,row):
 with p.open('a') as f:f.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n');f.flush();os.fsync(f.fileno())
def offpeak_ready(dt,guard=660):
 # Conservative weekday windows. Treat holidays as ordinary weekdays.
 for delta in range(guard+1):
  t=dt+timedelta(seconds=delta)
  if t.weekday()<5 and (1<=t.hour<4 or 6<=t.hour<10):return False
 return True
def credential():
 if os.environ.get('DEEPSEEK_API_KEY'):return
 for line in (ROOT/'.env').read_text().splitlines():
  n,sep,v=line.strip().removeprefix('export ').partition('=')
  if sep and n.strip()=='DEEPSEEK_API_KEY':os.environ[n.strip()]=v.strip().strip('"').strip("'")
 if not os.environ.get('DEEPSEEK_API_KEY'):raise RuntimeError('Credential unavailable')
def worker():
 # Worker is not a standalone bypass of the launch gate.
 auth,jobs,_=verify();r=json.load(sys.stdin)
 candidates=[j for j in jobs if key(j)==tuple(r['key'])]
 assert len(candidates)==1 and candidates[0]['messages']==r['messages']
 _,_,expected_settings=verify();assert r['settings']==expected_settings
 credential()
 sys.path.insert(0,str(ROOT/'code/phase1_rag_llm'))
 from deepseek_observable_transport_v1 import DeepSeekTransport
 try:print(json.dumps({'response':DeepSeekTransport(r['settings'])(r['messages'])},ensure_ascii=False))
 except Exception as e:
  details=getattr(e,'safe_details',{})
  print(json.dumps({'error':type(e).__name__,'safe_details':{k:v for k,v in details.items() if k in ['exception_type','http_status','cause_types','provider_completion_and_billing']}}))
def verify():
 approval=OUT/'hybrid_recovery1_launch_approval.json'
 if not approval.exists():raise RuntimeError('Launch locked: final approval and budget not recorded')
 auth=json.loads(approval.read_text());assert auth['launch_authorized'] is True and auth['max_cost_usd']>0
 m=json.loads((BUNDLE/'manifest.json').read_text())
 assert sha(BUNDLE/'manifest.json')==auth['bundle_manifest_sha256']
 for n,h in m['files'].items():assert sha(BUNDLE/n)==h
 for n,h in auth['dependencies'].items():assert sha(ROOT/n)==h
 assert auth['arms'] and auth['arms']==['catboost_llm']
 jobs=[j for j in read(BUNDLE/'jobs_private.jsonl') if j['arm'] in auth['arms']]
 assert len(jobs)==839*len(auth['arms'])==auth['max_calls'] and len({key(j) for j in jobs})==len(jobs)
 assert sum(j['reserve_usd'] for j in jobs)<=auth['max_cost_usd']
 settings=json.loads((BUNDLE/'settings.json').read_text());assert settings['concurrency']==8 and settings['automatic_retries']==0
 return auth,jobs,settings

def accounted(sent,results):
 rr={key(r):r for r in results};assert len(rr)==len(results)
 total=0
 for s in sent:
  u=rr.get(key(s),{}).get('provider',{}).get('response',{})
  if all(type(u.get(k)) is int and u[k]>=0 for k in ['input_tokens','output_tokens']):total+=(u['input_tokens']*.15+u['output_tokens']*.6)/1e6
  else:total+=s['reserve_usd']
 return total

def call(job,settings,x):
 r={k:job[k] for k in ['case_id','arm','repeat']};r['status']='TRANSPORT_UNKNOWN'
 proc=None
 try:
  proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'worker'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
  meta=LIVE/'workers'/f'{digest({k:job[k] for k in ["case_id","arm","repeat"]})}.json'
  save(meta,{'pid':proc.pid,'started_at':time.time(),'request_sha256':digest(job),'finished':False})
  try:stdout,_=proc.communicate(json.dumps({'settings':settings,'messages':job['messages'],'key':key(job)}),timeout=630)
  except subprocess.TimeoutExpired:
   proc.terminate()
   try:proc.communicate(timeout=10)
   except subprocess.TimeoutExpired:proc.kill();proc.communicate()
   raise RuntimeError('Worker timeout; provider completion unknown')
  r['provider']=json.loads(stdout)
  if 'response' in r['provider']:
   u=r['provider']['response'];r['status']='PROVIDER_CHECK_FAILED'
   if u['model']==settings['model'] and u['finish_reason']=='stop' and all(type(u.get(k)) is int and u[k]>=0 for k in ['input_tokens','output_tokens']):
    r['status']='SCHEMA_FAILED'
    try:r['parsed']=parse(u['text'],x);r['status']='PARSED'
    except Exception as e:r['parse_error']=type(e).__name__
 except Exception as e:r['error']=type(e).__name__
 finally:
  r['finished_at']=time.time()
  if proc is not None:save(meta,{'pid':proc.pid,'request_sha256':digest(job),'finished':True,'finished_at':r['finished_at']})
 return r

def run():
 global STOP
 auth,jobs,settings=verify()
 def stop(*_):
  global STOP
  STOP=True
 signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
 LIVE.mkdir(exist_ok=True);(LIVE/'workers').mkdir(exist_ok=True)
 with (LIVE/'run.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  sent=read(LIVE/'dispatch.jsonl') if (LIVE/'dispatch.jsonl').exists() else []
  results=read(LIVE/'results.jsonl') if (LIVE/'results.jsonl').exists() else []
  jm={key(j):j for j in jobs}
  assert len({key(s) for s in sent})==len(sent)
  for s in sent:assert key(s) in jm and s['request_sha256']==digest(jm[key(s)]) and s['reserve_usd']==jm[key(s)]['reserve_usd']
  assert {key(s) for s in sent}=={key(r) for r in results},'Unresolved dispatch must be preserved, never resent'
  n=len(auth['preserved_result_digests'])
  assert len(results)>=n and all(digest(r)==h for r,h in zip(results[:n],auth['preserved_result_digests']))
  inputs={(r['case_id'],r['arm']):r['model_input'] for r in read(BUNDLE/'inputs_private.jsonl')}
  pending=[j for j in jobs if key(j) not in {key(s) for s in sent}]
  def status(state):
   save(LIVE/'status.json',{'status':state,'pid':os.getpid(),'updated_at':time.time(),'planned':len(jobs),'dispatched':len(sent),'completed':len(results),'parsed':sum(r['status']=='PARSED' for r in results),'failed':sum(r['status']!='PARSED' for r in results),'inflight':len(sent)-len(results),'unrequested':len(jobs)-len(sent),'accounted_no_cache_plus_unknown_reserve_usd':accounted(sent,results),'last_sent_at':max([s['timestamp'] for s in sent],default=None),'last_received_at':max([r['finished_at'] for r in results],default=None),'max_cost_usd':auth['max_cost_usd']})
  credential()
  with ThreadPoolExecutor(max_workers=8) as pool:
   from concurrent.futures import wait,FIRST_COMPLETED
   active={}
   while pending or active:
    stopping=STOP or (LIVE/'STOP_AFTER_BATCH').exists()
    allowed=time.time()>=auth['not_before_epoch'] and offpeak_ready(datetime.now(timezone.utc),660)
    budget_blocked=False
    while pending and len(active)<8 and not stopping and allowed:
     j=pending[0]
     # Account for all already dispatched requests, including in-flight reservations.
     if accounted(sent,results)+j['reserve_usd']>auth['max_cost_usd']:
      budget_blocked=True;break
     pending.pop(0)
     s={k:j[k] for k in ['case_id','arm','repeat','reserve_usd']}
     s.update(request_sha256=digest(j),timestamp=time.time())
     append(LIVE/'dispatch.jsonl',s);sent.append(s)
     active[pool.submit(call,j,settings,inputs[j['case_id'],j['arm']])]=j
     status('RUNNING')
     stopping=STOP or (LIVE/'STOP_AFTER_BATCH').exists()
     allowed=time.time()>=auth['not_before_epoch'] and offpeak_ready(datetime.now(timezone.utc),660)
    if active:
     done,_=wait(active,timeout=1,return_when=FIRST_COMPLETED)
     for future in done:
      j=active.pop(future)
      try:r=future.result()
      except Exception as e:
       r={k:j[k] for k in ['case_id','arm','repeat']}
       r.update(status='TRANSPORT_UNKNOWN',error=type(e).__name__,finished_at=time.time())
      append(LIVE/'results.jsonl',r);results.append(r);status('RUNNING')
     continue
    if stopping:status('STOPPED_AFTER_DRAIN');return
    if budget_blocked:status('STOPPED_BUDGET');return
    if pending:status('WAITING_OFFPEAK');time.sleep(30)
  status('COMPLETE_WITH_FAILURES' if any(r['status']!='PARSED' for r in results) else 'COMPLETE')

if __name__=='__main__':
 if len(sys.argv)==2 and sys.argv[1]=='worker':worker()
 elif len(sys.argv)==2 and sys.argv[1]=='run':run()
 else:raise SystemExit('Use run only after explicit final approval; no default launch')
