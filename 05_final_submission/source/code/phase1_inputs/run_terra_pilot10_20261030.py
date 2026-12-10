"""Approved ten-event pilot; durable no-retry journal; no outcome access."""
import os,json,time,hashlib,fcntl
from pathlib import Path
from openai import OpenAI
from v6_format_recovery2_20261020 import parse
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'outputs/phase1_evaluation_v1/b839_nested_20261027'
OUT=BASE/'terra_basic_pilot10_20261030'
def read(p):return [json.loads(s) for s in p.read_text().splitlines() if s.strip()] if p.exists() else []
def save(p,o):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(o,ensure_ascii=False,indent=2));t.replace(p)
def append(p,o):
 with p.open('a') as f:f.write(json.dumps(o,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 lock=(OUT/'runner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 jobs=read(OUT/'jobs_private.jsonl');auth=json.loads((OUT/'preflight.json').read_text())
 source=BASE/'basic_requests/jobs_private.jsonl';assert digest(source)==auth['source_sha256']
 original=sorted(read(source),key=lambda j:hashlib.sha256(('terra-basic-pilot-20261030:'+str(j['case_id'])).encode()).hexdigest())[:10]
 assert len(jobs)==10 and sum(j['reserve_usd'] for j in jobs)<3
 for j,o in zip(jobs,original):
  assert j['case_id']==o['case_id'] and j['payload']['input']==o['messages']
  assert hashlib.sha256(json.dumps(j['payload'],sort_keys=True).encode()).hexdigest()==j['request_sha256']
 inputs={(r['case_id'],r['arm']):r['model_input'] for r in read(BASE/'basic_requests/inputs_private.jsonl')}
 sent=read(OUT/'dispatch.jsonl');results=read(OUT/'results_private.jsonl')
 assert not sent and not results,'Existing dispatch: do not resend'
 key=next((line.split('=',1)[1].strip().strip(chr(34)).strip(chr(39)) for line in (ROOT/'.env').read_text().splitlines() if line.startswith('OPENAI_API_KEY=')),None);assert key
 client=OpenAI(api_key=key,base_url='https://api.openai.com/v1',max_retries=0,timeout=600)
 def state(s):
  save(OUT/'status.json',dict(status=s,pid=os.getpid(),updated_at=time.time(),planned=10,dispatched=len(sent),completed=len(results),parsed=sum(r['status']=='PARSED' for r in results),failed=sum(r['status']!='PARSED' for r in results),unrequested=10-len(sent),usage_cost_usd=sum(r.get('cost_usd',0) for r in results),unknown_reserved_usd=sum(r.get('unknown_reserve_usd',0) for r in results),last_received_at=results[-1]['finished_at'] if results else None))
 save(OUT/'launch_audit.json',dict(messages_unchanged=True,request_hashes_verified=True,selected_without_targets=True,jobs_sha256=digest(OUT/'jobs_private.jsonl'),runner_sha256=digest(Path(__file__)),max_cost_usd=3,retries=0))
 state('RUNNING')
 for idx,j in enumerate(jobs):
  d={k:j[k] for k in ('case_id','arm','repeat','request_sha256','reserve_usd')};d['timestamp']=time.time();append(OUT/'dispatch.jsonl',d);sent.append(d);state('RUNNING')
  r=dict(d);fatal=False
  try:
   response=client.responses.create(**j['payload']);raw=response.model_dump(mode='json');save(OUT/f'response_{idx:02d}_private.json',raw)
   u=raw.get('usage') or {};r['usage']=u
   cached=(u.get('input_tokens_details') or {}).get('cached_tokens',0)
   r['cost_usd']=((u.get('input_tokens',0)-cached)+cached*.05+u.get('output_tokens',0)*5)/1e6
   r['provider_status']=response.status
   if response.status!='completed':r['status']='PROVIDER_INCOMPLETE'
   else:
    try:r['parsed']=parse(response.output_text,inputs[(j['case_id'],'llm')]);r['status']='PARSED'
    except Exception as e:r['status']='SCHEMA_FAILED';r['error_type']=type(e).__name__
  except Exception as e:
   r['status']='TRANSPORT_UNKNOWN';r['error_type']=type(e).__name__;r['http_status']=getattr(e,'status_code',None);r['unknown_reserve_usd']=j['reserve_usd'];fatal=True
  r['finished_at']=time.time();append(OUT/'results_private.jsonl',r);results.append(r);state('BLOCKED' if fatal else 'RUNNING')
  print(json.dumps({'completed':len(results),'status':r['status'],'cost_usd':r.get('cost_usd'),'error_type':r.get('error_type'),'http_status':r.get('http_status')}),flush=True)
  if fatal:return
 assert len({r['case_id'] for r in results})==10
 state('COMPLETE' if all(r['status']=='PARSED' for r in results) else 'COMPLETE_WITH_FAILURES')
if __name__=='__main__':main()
