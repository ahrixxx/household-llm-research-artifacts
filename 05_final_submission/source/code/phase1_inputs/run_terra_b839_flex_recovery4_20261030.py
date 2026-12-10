"""Approved Flex collection, eight in flight, durable no-retry dispatch."""
import asyncio,fcntl,hashlib,json,os,signal,time,sys
from datetime import datetime
from pathlib import Path
from openai import AsyncOpenAI
from run_terra_b839_batch_20261030 import BASE,PILOT,read,sha,basic_parse,hybrid_parse
ROOT=BASE.parents[2];OUT=BASE/'terra_flex_recovery4_20261030';SOURCE=BASE/'terra_batch_20261030'
DEADLINE=datetime.fromisoformat('2026-10-31T23:59:00+09:00').timestamp();CUTOFF=DEADLINE-1800
STOP=False

def save(p,o):
 t=p.with_suffix('.tmp')
 with t.open('w') as f:json.dump(o,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
 t.replace(p)
def append(p,o):
 with p.open('a') as f:f.write(json.dumps(o,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
def prepare():
 OUT.mkdir(exist_ok=True)
 if (OUT/'manifest.json').exists():return
 m=json.loads((SOURCE/'manifest.json').read_text());assert sha(SOURCE/'jobs_private.jsonl')==m['jobs_sha256']
 assert not read(SOURCE/'dispatch_private.jsonl'),'Batch already dispatched'
 jobs=read(SOURCE/'jobs_private.jsonl')
 for j in jobs:
  j['body']['service_tier']='flex';j['request_sha256']=hashlib.sha256(json.dumps(j['body'],sort_keys=True).encode()).hexdigest()
  # Reserve standard rate as an additional safeguard against unexpected tier handling.
  j['reserve_usd']*=2
 with (OUT/'jobs_private.jsonl').open('x') as f:
  for j in jobs:f.write(json.dumps(j,ensure_ascii=False)+'\n')
 m.update(jobs_sha256=sha(OUT/'jobs_private.jsonl'),service_tier='flex',concurrency=8,deadline_kst='2026-10-31T23:59:00+09:00',last_dispatch_kst='2026-10-31T23:29:00+09:00',authorization='2026-10-30 explicit user approval: Flex 8 parallel, USD60 including pilot, deadline priority',runner_sha256=sha(Path(__file__)))
 # Include possible cache-write premium in the pilot accounting ceiling.
 pilot=read(PILOT/'results_private.jsonl');m['pilot_accounted_usd']=sum((r['usage']['input_tokens']*1.25+r['usage']['output_tokens']*5)/1e6 for r in pilot)
 save(OUT/'manifest.json',m)

def stop_handler(*_):
 global STOP
 STOP=True

async def guarded_call(client,j):
 for attempt in range(5):
  if time.time()>=CUTOFF:raise RuntimeError('Deadline before retry')
  append(OUT/'attempts_private.jsonl',{'custom_id':j['custom_id'],'attempt':attempt,'timestamp':time.time(),'request_sha256':j['request_sha256']})
  try:
   async with asyncio.timeout(900):return await client.responses.create(**j['body'])
  except Exception as e:
   code=getattr(e,'code',None);body=getattr(e,'body',None)
   if isinstance(body,dict):
    detail=body.get('error',body)
    if isinstance(detail,dict):code=code or detail.get('code')
   safe={'error_type':type(e).__name__,'http_status':getattr(e,'status_code',None),'code':code,'cause_type':type(e.__cause__).__name__,'attempt':attempt,'custom_id':j['custom_id'],'timestamp':time.time()}
   append(OUT/'errors_private.jsonl',safe)
   # Retry only an explicit pre-generation resource/rate rejection.
   if safe['http_status']==429 and code in ['resource_unavailable','flex_unavailable','rate_limit_exceeded'] and attempt<4 and time.time()+min(60*2**attempt,240)<CUTOFF:
    await asyncio.sleep(min(60*2**attempt,240));continue
   raise

async def run():
 global STOP
 lock=(OUT/'runner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 m=json.loads((OUT/'manifest.json').read_text());assert sha(OUT/'jobs_private.jsonl')==m['jobs_sha256'];assert sha(Path(__file__))==m['runner_sha256']
 for p,h in m['source_hashes'].items():assert sha(BASE/p)==h
 assert sha(PILOT/'results_private.jsonl')==m['pilot_results_sha256']
 assert not read(SOURCE/'dispatch_private.jsonl')
 jobs=read(OUT/'jobs_private.jsonl');sent=read(OUT/'dispatch_private.jsonl');results=read(OUT/'results_private.jsonl')
 assert len(sent)==len(results) and len({r['custom_id'] for r in sent})==len(sent)
 seen={r['custom_id'] for r in sent};jobs=[j for j in jobs if j['custom_id'] not in seen]
 inputs={}
 for folder in ['basic_requests','hybrid_requests']:
  for r in read(BASE/folder/'inputs_private.jsonl'):inputs[(r['case_id'],r['arm'])]=r['model_input']
 key=next(line.split('=',1)[1].strip().strip('"').strip("'") for line in (ROOT/'.env').read_text().splitlines() if line.startswith('OPENAI_API_KEY='))
 client=AsyncOpenAI(api_key=key,base_url='https://api.openai.com/v1',max_retries=0,timeout=900)
 pending={};accounted=m['pilot_accounted_usd']+sum(r['accounted_usd'] for r in results);idx=0;reason=None
 def state(s):
  save(OUT/'status.json',dict(status=s,pid=os.getpid(),updated_at=time.time(),planned=1668,pilot_reused=10,dispatched=len(sent),recorded=len(results),parsed=sum(r['status']=='PARSED' for r in results),failed=sum(r['status']!='PARSED' for r in results),inflight=len(pending),unrequested=1668-len(sent),accounted_including_pilot_usd=accounted,inflight_reserved_usd=sum(j['reserve_usd'] for j in pending.values()),max_cost_usd=60,last_sent_at=sent[-1]['timestamp'] if sent else None,last_received_at=results[-1]['finished_at'] if results else None,deadline_kst=m['deadline_kst']))
 async def worker(j):
  result_path=OUT/(j['custom_id']+'_worker_result_private.json')
  assert not result_path.exists()
  proc=await asyncio.create_subprocess_exec(sys.executable,str(Path(__file__).resolve()),'--worker',j['custom_id'],stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
  started=time.time()
  append(OUT/'workers_private.jsonl',dict(custom_id=j['custom_id'],pid=proc.pid,started_at=started))
  while proc.returncode is None:
   if time.time()-started>=900:
    proc.kill()
    await proc.wait()
    break
   try:await asyncio.wait_for(proc.wait(),timeout=1)
   except asyncio.TimeoutError:pass
  if result_path.exists():
   r=json.loads(result_path.read_text())
   assert r['custom_id']==j['custom_id'] and r['request_sha256']==j['request_sha256']
   return r
  r={k:j[k] for k in ['case_id','arm','repeat','custom_id','request_sha256']}
  r.update(status='TRANSPORT_UNKNOWN',accounted_usd=j['reserve_usd'],fatal=False,error_type='WorkerExitedWithoutResult',finished_at=time.time())
  return r

 try:
  state('RUNNING')
  while idx<len(jobs) or pending:
   if STOP or (OUT/'STOP_AFTER_BATCH').exists():reason=reason or 'STOPPED'
   if time.time()>=CUTOFF:reason=reason or 'DEADLINE_STOP'
   while reason is None and len(pending)<8 and idx<len(jobs):
    j=jobs[idx]
    if time.time()>=CUTOFF:reason='DEADLINE_STOP';break
    if accounted+sum(x['reserve_usd'] for x in pending.values())+j['reserve_usd']>60:
     if not pending:reason='BUDGET_STOP'
     break
    d={k:j[k] for k in ['case_id','arm','repeat','custom_id','request_sha256','reserve_usd']};d['timestamp']=time.time();append(OUT/'dispatch_private.jsonl',d);sent.append(d)
    pending[asyncio.create_task(worker(j))]=j;idx+=1
    await asyncio.sleep(3)
   state('DRAINING_'+reason if reason else 'RUNNING')
   if not pending:break
   done,_=await asyncio.wait(pending,timeout=30,return_when=asyncio.FIRST_COMPLETED)
   for task in done:
    j=pending.pop(task);r=task.result();append(OUT/'results_private.jsonl',r);results.append(r);accounted+=r['accounted_usd']
    if r['fatal']:reason=reason or 'PROVIDER_OR_TRANSPORT_BLOCK'
    if len(results)>=3 and all(x['status']=='TRANSPORT_UNKNOWN' for x in results[-3:]):reason=reason or 'CONSECUTIVE_CONNECTION_FAILURES'
   state('DRAINING_'+reason if reason else 'RUNNING')
  final=reason or ('COMPLETE_WITH_FAILURES' if any(r['status']!='PARSED' for r in results) else 'COMPLETE')
  assert len(sent)==len(results) and len({r['custom_id'] for r in results})==len(results)
  assert [(r['custom_id'],r['request_sha256']) for r in sorted(sent,key=lambda r:r['custom_id'])]==[(r['custom_id'],r['request_sha256']) for r in sorted(results,key=lambda r:r['custom_id'])]
  save(OUT/'collection_audit.json',dict(status=final,dispatched=len(sent),recorded=len(results),unique_keys_hashes_verified=True,accounted_usd=accounted,results_sha256=sha(OUT/'results_private.jsonl') if results else None))
  state(final)
 finally:await client.close()
async def execute_job(j,inputs,client):
 r={k:j[k] for k in ['case_id','arm','repeat','custom_id','request_sha256']};r.update(status='TRANSPORT_UNKNOWN',accounted_usd=j['reserve_usd'],fatal=False)
 try:
  response=await guarded_call(client,j)
  raw=response.model_dump(mode='json');save(OUT/(j['custom_id']+'_response_private.json'),raw)
  u=raw.get('usage');tier=raw.get('service_tier');r['service_tier']=tier;r['provider_status']=raw.get('status')
  if u:
   r['usage']=u;factor=1 if tier=='flex' else 2;r['accounted_usd']=(u['input_tokens']*.625+u['output_tokens']*2.5)*factor/1e6
  if tier!='flex':r['fatal']=True
  if raw.get('status')!='completed':r['status']='PROVIDER_INCOMPLETE'
  else:
   try:r['parsed']=(basic_parse if j['arm']=='llm' else hybrid_parse)(response.output_text,inputs[(j['case_id'],j['arm'])]);r['status']='PARSED'
   except Exception as e:r['status']='SCHEMA_FAILED';r['error_type']=type(e).__name__
 except Exception as e:
  r['error_type']=type(e).__name__;r['http_status']=getattr(e,'status_code',None);r['cause_type']=type(e.__cause__).__name__;r['error_code']=getattr(e,'code',None);r['fatal']=r['http_status'] is not None or type(e).__name__=='RuntimeError'
  if r['http_status']==429 and r['error_code'] in ['resource_unavailable','flex_unavailable','rate_limit_exceeded']:r['status']='REJECTED_BEFORE_GENERATION';r['accounted_usd']=0
 r['finished_at']=time.time();return r

async def child_run(cid):
 j=next(j for j in read(OUT/'jobs_private.jsonl') if j['custom_id']==cid)
 inputs={}
 folder='basic_requests' if j['arm']=='llm' else 'hybrid_requests'
 for r in read(BASE/folder/'inputs_private.jsonl'):
  if r['case_id']==j['case_id'] and r['arm']==j['arm']:inputs[(r['case_id'],r['arm'])]=r['model_input']
 key=next(line.split('=',1)[1].strip().strip('"').strip("'") for line in (ROOT/'.env').read_text().splitlines() if line.startswith('OPENAI_API_KEY='))
 client=AsyncOpenAI(api_key=key,base_url='https://api.openai.com/v1',max_retries=0,timeout=900)
 try:save(OUT/(cid+'_worker_result_private.json'),await execute_job(j,inputs,client))
 finally:await client.close()

if __name__=='__main__':
 if '--worker' in sys.argv:
  asyncio.run(child_run(sys.argv[sys.argv.index('--worker')+1]));sys.exit(0)
 prepare()
 if '--run' in sys.argv:
  signal.signal(signal.SIGTERM,stop_handler);signal.signal(signal.SIGINT,stop_handler)
  try:asyncio.run(run())
  except Exception as e:
   save(OUT/'runner_error.json',{'type':type(e).__name__,'time':time.time()});sys.exit(1)
