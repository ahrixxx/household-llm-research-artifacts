"""Budget-guarded sequential batches; no generation retries or target access."""
import json,os,time,hashlib,fcntl,sys
from pathlib import Path
from openai import OpenAI
from v6_format_recovery2_20261020 import parse as basic_parse
from b839_hybrid_format_recovery_20261028 import parse as hybrid_parse
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/'outputs/phase1_evaluation_v1/b839_nested_20261027';OUT=BASE/'terra_batch_20261030';PILOT=BASE/'terra_basic_pilot10_20261030'
def read(p):return [json.loads(s) for s in p.read_text().splitlines() if s.strip()] if p.exists() else []
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,o):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(o,ensure_ascii=False,indent=2));t.replace(p)
def append(p,o):
 with p.open('a') as f:f.write(json.dumps(o,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
def prepare():
 OUT.mkdir(exist_ok=True)
 if (OUT/'manifest.json').exists():return
 pa=json.loads((PILOT/'completion_audit.json').read_text());assert sha(PILOT/'results_private.jsonl')==pa['results_sha256']
 pilot=read(PILOT/'results_private.jsonl');done={r['case_id'] for r in pilot};assert len(done)==10
 jobs=[];sources={}
 for folder in ['basic_requests','hybrid_requests']:
  path=BASE/folder/'jobs_private.jsonl';sources[str(path.relative_to(BASE))]=sha(path)
  for j in read(path):
   if folder=='basic_requests' and j['case_id'] in done:continue
   body={'model':'gpt-6.1-terra','input':j['messages'],'reasoning':{'effort':'high'},'max_output_tokens':32768,'text':{'format':{'type':'json_object'}},'store':False}
   h=hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest()
   # UTF8 byte upper proxy + generous framing; 30-minute cache-write rate reserved too.
   reserve=((len(json.dumps(j['messages'],ensure_ascii=False).encode())+4096)*.625+32768*2.5)/1e6
   jobs.append(dict(case_id=j['case_id'],arm=j['arm'],repeat=1,body=body,request_sha256=h,reserve_usd=reserve,custom_id='r'+hashlib.sha256((j['arm']+str(j['case_id'])).encode()).hexdigest()[:32]))
 jobs.sort(key=lambda j:hashlib.sha256(('terra-batch-order-20261030'+j['custom_id']).encode()).hexdigest())
 assert len(jobs)==1668 and len({j['custom_id'] for j in jobs})==1668
 with (OUT/'jobs_private.jsonl').open('x') as f:
  for j in jobs:f.write(json.dumps(j,ensure_ascii=False)+'\n')
 save(OUT/'manifest.json',{'planned_new':1668,'basic_new':829,'hybrid_new':839,'pilot_reused':10,'pilot_cost_usd':pa['usage_cost_usd'],'budget_usd':60,'jobs_sha256':sha(OUT/'jobs_private.jsonl'),'source_hashes':sources,'model':'gpt-6.1-terra','max_output_tokens':32768,'reasoning':'high','batch_size':100,'retries':0,'authorization':'User requested remaining basic and CatBoost hybrid using Batch; existing total USD60 ceiling.','pilot_results_sha256':pa['results_sha256']})
 print(json.dumps({'prepared':1668,'basic':829,'hybrid':839,'worst_reserve_all':sum(j['reserve_usd'] for j in jobs)}))
def run():
 lock=(OUT/'runner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 m=json.loads((OUT/'manifest.json').read_text());assert sha(OUT/'jobs_private.jsonl')==m['jobs_sha256']
 for p,h in m['source_hashes'].items():assert sha(BASE/p)==h
 assert sha(PILOT/'results_private.jsonl')==m['pilot_results_sha256']
 jobs=read(OUT/'jobs_private.jsonl');index={j['custom_id']:j for j in jobs}
 key=next(line.split('=',1)[1].strip().strip('"').strip("'") for line in (ROOT/'.env').read_text().splitlines() if line.startswith('OPENAI_API_KEY='))
 client=OpenAI(api_key=key,base_url='https://api.openai.com/v1',max_retries=0,timeout=120)
 inputs={}
 for folder in ['basic_requests','hybrid_requests']:
  for r in read(BASE/folder/'inputs_private.jsonl'):inputs[(r['case_id'],r['arm'])]=r['model_input']
 def status(s,**extra):
  rr=read(OUT/'results_private.jsonl');dd=read(OUT/'dispatch_private.jsonl');resolved={r['custom_id'] for r in rr}
  charge=m['pilot_cost_usd']+sum(r['accounted_usd'] for r in rr)
  reserve=sum(d['reserve_usd'] for d in dd if d['custom_id'] not in resolved)
  save(OUT/'status.json',dict(status=s,pid=os.getpid(),updated_at=time.time(),planned=1668,submitted=len(dd),recorded=len(rr),parsed=sum(r['status']=='PARSED' for r in rr),failed=sum(r['status']!='PARSED' for r in rr),unsubmitted=1668-len(dd),pilot_reused=10,accounted_including_pilot_usd=charge,inflight_reserved_usd=reserve,budget_usd=60,**extra))
  return charge+reserve
 while True:
  if (OUT/'STOP_AFTER_BATCH').exists():status('STOPPED');return
  active_path=OUT/'active.json';active=json.loads(active_path.read_text()) if active_path.exists() else None
  if active is not None:
   if not active.get('batch_id'):status('BLOCKED_UNKNOWN_SUBMISSION');return
   batch=client.batches.retrieve(active['batch_id']);raw=batch.model_dump(mode='json');save(OUT/f"batch_{active['ordinal']:03d}_status.json",raw)
   if batch.status not in ['completed','failed','expired','cancelled']:
    status('WAITING_BATCH',batch_status=batch.status,batch_id=batch.id);time.sleep(60);continue
   output=[]
   for kind,fid in [('output',batch.output_file_id),('error',batch.error_file_id)]:
    if fid:
     path=OUT/f"batch_{active['ordinal']:03d}_{kind}_private.jsonl"
     if not path.exists():client.files.content(fid).write_to_file(path)
     output+=read(path)
   assert len({r['custom_id'] for r in output})==len(output)
   expected=set(active['ids']);assert {r['custom_id'] for r in output}<=expected
   received={r['custom_id']:r for r in output};existing={r['custom_id'] for r in read(OUT/'results_private.jsonl')}
   for cid in active['ids']:
    if cid in existing:continue
    j=index[cid];r={k:j[k] for k in ['custom_id','case_id','arm','repeat','request_sha256']};r.update(status='BATCH_RESULT_UNKNOWN',accounted_usd=j['reserve_usd'],finished_at=time.time())
    resp=(received.get(cid) or {}).get('response') or {};body=resp.get('body') or {};usage=body.get('usage')
    if usage:
     # Conservative no-cache accounting; never release unknown usage reservations.
     r['usage']=usage;r['accounted_usd']=(usage['input_tokens']*.625+usage['output_tokens']*2.5)/1e6
    if resp.get('status_code')==200 and body.get('status')=='completed':
     text=''.join(c.get('text','') for o in body.get('output',[]) if o.get('type')=='message' for c in o.get('content',[]) if c.get('type')=='output_text')
     try:r['parsed']=(basic_parse if j['arm']=='llm' else hybrid_parse)(text,inputs[(j['case_id'],j['arm'])]);r['status']='PARSED'
     except Exception as e:r['status']='SCHEMA_FAILED';r['error_type']=type(e).__name__
    elif received.get(cid):r['status']='PROVIDER_FAILED';r['http_status']=resp.get('status_code')
    append(OUT/'results_private.jsonl',r)
   save(OUT/f"batch_{active['ordinal']:03d}_completed.json",active);active_path.unlink();status('BATCH_RECORDED')
   if batch.status=='failed':status('BLOCKED_BATCH_FAILED');return
   continue
  sent=read(OUT/'dispatch_private.jsonl');seen={r['custom_id'] for r in sent};assert len(seen)==len(sent)
  remaining=[j for j in jobs if j['custom_id'] not in seen]
  if not remaining:status('COMPLETE');return
  accounted=status('PREPARING_BATCH');selected=[];reserve=0
  for j in remaining[:100]:
   if accounted+reserve+j['reserve_usd']>60:break
   selected.append(j);reserve+=j['reserve_usd']
  if not selected:status('BLOCKED_BUDGET');return
  ordinal=len(list(OUT.glob('batch_*_completed.json')));path=OUT/f'batch_{ordinal:03d}_input_private.jsonl'
  with path.open('w') as f:
   for j in selected:f.write(json.dumps({'custom_id':j['custom_id'],'method':'POST','url':'/v1/responses','body':j['body']},ensure_ascii=False)+'\n')
  # Intent saved before upload/create; ambiguity always blocks rather than resubmits.
  active={'ordinal':ordinal,'ids':[j['custom_id'] for j in selected],'batch_id':None,'input_sha256':sha(path),'reserve_usd':reserve}
  save(active_path,active)
  for j in selected:append(OUT/'dispatch_private.jsonl',{k:j[k] for k in ['custom_id','case_id','arm','repeat','request_sha256','reserve_usd']})
  with path.open('rb') as f:uploaded=client.files.create(file=f,purpose='batch')
  active['input_file_id']=uploaded.id;save(active_path,active)
  batch=client.batches.create(input_file_id=uploaded.id,endpoint='/v1/responses',completion_window='24h',metadata={'study':'b839_terra_20261030','chunk':str(ordinal)})
  active['batch_id']=batch.id;save(active_path,active);status('BATCH_SUBMITTED',batch_id=batch.id)
  print(json.dumps({'batch':ordinal,'requests':len(selected),'status':batch.status}),flush=True)
if __name__=='__main__':
 prepare()
 if '--run' in sys.argv:
  try:run()
  except Exception as e:
   save(OUT/'runner_error.json',{'error_type':type(e).__name__,'http_status':getattr(e,'status_code',None),'time':time.time()});print(type(e).__name__,flush=True);sys.exit(1)
