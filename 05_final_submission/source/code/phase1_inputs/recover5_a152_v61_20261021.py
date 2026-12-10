"""Explicitly approved A152x3. Immutable jobs, no retries, numerical stop gate."""
import os,sys,json,hashlib,subprocess,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'code/phase1_rag_llm'))
from deepseek_observable_transport_v1 import DeepSeekTransport
from v6_format_recovery2_20261020 import parse as previous_parse

def parse(text,x):
 def unique(ps):
  d={}
  for k,v in ps:
   if k in d:raise ValueError("Duplicate JSON key")
   d[k]=v
  return d
 prefix=False
 try:
  first,end=json.JSONDecoder(object_pairs_hook=unique).raw_decode(text)
  if first=={'type':'json_object'} and text[end:].strip():
   text=text[end:].lstrip();prefix=True
 except json.JSONDecodeError:pass
 extra=False
 try:o=json.loads(text,object_pairs_hook=unique)
 except json.JSONDecodeError as e:
  if e.msg!='Extra data':raise
  o,end=json.JSONDecoder(object_pairs_hook=unique).raw_decode(text)
  if text[end:].strip()!='}' or not isinstance(o,dict):raise
  extra=True
 normalized=isinstance(o,dict) and set(o)=={"fact_check","item_decisions"}
 if normalized:o={"사실확인":o["fact_check"],"항목별판단":o["item_decisions"]}
 employment_alias=False
 if isinstance(o,dict) and isinstance(o.get('사실확인'),dict):
  f=o['사실확인']
  if '가구원취업상태내역' in f and '가구원취업상태' not in f:
   f['가구원취업상태']=f.pop('가구원취업상태내역');employment_alias=True
 result=previous_parse(json.dumps(o,ensure_ascii=False,allow_nan=False),x)
 if employment_alias:
  result["format_normalizations"].append("employment_fact_exact_alias")
  result["first_format_compliant"]=False
 if prefix:
  result["format_normalizations"].append("separate_json_object_metadata_prefix")
  result["first_format_compliant"]=False
 if extra:
  result["format_normalizations"].append("single_surplus_terminal_brace")
  result["first_format_compliant"]=False
 if normalized:
  result["format_normalizations"].append("english_top_level_aliases_only")
  result["first_format_compliant"]=False
 return result
from household_decision_v2 import synthetic,score_prediction
OUT=ROOT/'outputs/phase1_evaluation_v1/v61_a152_20261020'
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,o):
 tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n');tmp.replace(p)
def credential():
 if os.environ.get('DEEPSEEK_API_KEY'):return
 for line in (ROOT/'.env').read_text().splitlines():
  n,sep,v=line.strip().removeprefix('export ').partition('=')
  if sep and n.strip()=='DEEPSEEK_API_KEY':os.environ[n.strip()]=v.strip().strip('"').strip("'")
 if not os.environ.get('DEEPSEEK_API_KEY'):raise RuntimeError('Credential unavailable')
def verify():
 m=json.loads((OUT/'manifest.json').read_text())
 for n,h in m['files'].items():assert sha(OUT/n)==h
 for n,h in m['sources'].items():assert sha(Path(n))==h
 jobs=read(OUT/'jobs.jsonl');xs={r['case_id']:r for r in read(OUT/'inputs.jsonl')}
 assert len(jobs)==456 and len({(j['case_id'],j['repeat']) for j in jobs})==456
 assert len(xs)==152 and sum(j['reserve'] for j in jobs)<=json.loads((OUT/'settings.json').read_text())['max_cost_usd']
 for j in jobs:
  x=xs[j['case_id']]['model_input'];assert json.loads(j['messages'][1]['content'])['가구입력']==x
  p=parse(json.dumps(synthetic(x),ensure_ascii=False),x);assert all(p['facts_match'].values())
 return m,jobs,xs

def worker():
 credential();v=json.load(sys.stdin)
 try:print(json.dumps({'response':DeepSeekTransport(v['settings'])(v['messages'])},ensure_ascii=False))
 except Exception as e:print(json.dumps({'error':type(e).__name__,'details':getattr(e,'safe_details',{})}))
def score(results,xs):
 ys={r['case_id']:r['observed_output'] for r in read(OUT/'targets.jsonl')};loss=defaultdict(list)
 for r in results:
  if r['status']=='PARSED':loss[r['case_id']].append(score_prediction(r['parsed'],ys[r['case_id']],lambda _,y:1)[0])
 report={}
 for cohort in ['original98','education54']:
  ids=[c for c in loss if xs[c]['cohort']==cohort]
  report[cohort]={'cases':len(ids),'responses':sum(len(loss[c]) for c in ids),'item_mae':sum(sum(z['item_mae_real2023'] for z in loss[c])/len(loss[c]) for c in ids)/len(ids) if ids else None,'total_mae':sum(sum(z['total_absolute_error_real2023'] for z in loss[c])/len(loss[c]) for c in ids)/len(ids) if ids else None}
 write(OUT/'initial_scores.json',{'cohorts':report,'note':'Available responses within case, cases equally weighted. Separate diagnostic cohorts. Interim only until456 complete.'})

def run():
 m,jobs,xs=verify();s=json.loads((OUT/'settings.json').read_text());credential()
 execution=json.loads((OUT/'execution_manifest.json').read_text())
 for p,h in execution['dependencies'].items():assert sha(Path(p))==h
 old=OUT/'recovery4';prior=read(old/'results.jsonl');sent=read(old/'dispatch.jsonl')
 keys=lambda rs:{(r['case_id'],r['repeat']) for r in rs}
 assert len(prior)==len(sent)==360 and len(keys(prior))==360 and keys(prior)==keys(sent)
 bykey={(j['case_id'],j['repeat']):j for j in jobs}
 for r in sent:assert r['request_sha256']==hashlib.sha256(json.dumps(bykey[(r['case_id'],r['repeat'])],sort_keys=True).encode()).hexdigest()
 results=[]
 for r in prior:
  raw=r['provider']['response']['text']
  try:parsed=parse(raw,xs[r['case_id']]['model_input'])
  except ValueError:
   assert r['status']=='SCHEMA_FAILED'
   r['terminal_failure_preserved']=True;results.append(r);continue
  if r['status']=='PARSED':assert parsed['prediction']==r['parsed']['prediction']
  r.setdefault('original_status',r['status']);r['parsed']=parsed;r['status']='PARSED';r['diagnostic_structure_valid']=not parsed['judgment_structure_errors'];results.append(r)
 jobs=[j for j in jobs if (j['case_id'],j['repeat']) not in keys(sent)];assert len(jobs)==96
 oldstatus=json.loads((old/'status.json').read_text())
 reserved=sum(r['reserve'] for r in sent);dispatched=360;actual_peak=oldstatus['actual_peak_no_cache_upper_usd']
 assert reserved+sum(j['reserve'] for j in jobs)<=s['max_cost_usd']
 live=OUT/'recovery5';live.mkdir(exist_ok=False)
 write(live/'recovery_manifest.json',{'prior_hashes':{n:sha(old/n) for n in ['results.jsonl','dispatch.jsonl','status.json']},'reused':359,'preserved_terminal_failures':1,'new_calls':96,'max_total_cost_usd':23,'normalization':'Exact English aliases, one surplus terminal brace, or separate type=json_object metadata prefix only; raw/original status preserved','script_sha256':sha(Path(__file__))})
 (live/'results.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in results))
 (live/'dispatch.jsonl').write_bytes((old/'dispatch.jsonl').read_bytes())
 status={'status':'RUNNING','pid':os.getpid(),'planned':456,'dispatched':0,'completed':0,'parsed':0,'failed':0,'unrequested':456,'reserved_usd':0.,'actual_peak_no_cache_upper_usd':0.,'max_cost_usd':s['max_cost_usd'],'automatic_retries':0,'started_at':time.time()}
 def persist(state=None):
  if state:status['status']=state
  status.update(dispatched=dispatched,completed=len(results),parsed=sum(r['status']=='PARSED' for r in results),failed=sum(r['status']!='PARSED' for r in results),unrequested=456-dispatched,reserved_usd=reserved,actual_peak_no_cache_upper_usd=actual_peak,updated_at=time.time())
  write(live/'status.json',status)
 persist();caf=subprocess.Popen(['caffeinate','-i','-w',str(os.getpid())],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 def call(j):
  try:
   p=subprocess.run([sys.executable,str(Path(__file__).resolve()),'worker'],input=json.dumps({'settings':s,'messages':j['messages']}),text=True,capture_output=True,timeout=630)
   out=json.loads(p.stdout);r={'case_id':j['case_id'],'repeat':j['repeat'],'provider':out,'status':'TRANSPORT_UNKNOWN'}
   if 'response' in out:
    u=out['response'];r['status']='PROVIDER_CHECK_FAILED'
    if u['model']==s['model'] and u['finish_reason']=='stop' and all(type(u.get(k)) is int and u[k]>=0 for k in ['input_tokens','output_tokens']):
     r['status']='SCHEMA_FAILED'
     try:
      r['parsed']=parse(u['text'],xs[j['case_id']]['model_input']);r['status']='PARSED';r['diagnostic_structure_valid']=not r['parsed']['judgment_structure_errors']
     except Exception as e:r['parse_error']=type(e).__name__
   return r
  except Exception as e:return {'case_id':j['case_id'],'repeat':j['repeat'],'status':'TRANSPORT_UNKNOWN','error':type(e).__name__}
 try:
  for start in range(0,len(jobs),4):
   batch=jobs[start:start+4];cost=sum(j['reserve'] for j in batch)
   if reserved+cost>s['max_cost_usd']:persist('STOPPED_BUDGET');break
   reserved+=cost;dispatched+=len(batch)
   with (live/'dispatch.jsonl').open('a') as f:
    for j in batch:f.write(json.dumps({'case_id':j['case_id'],'repeat':j['repeat'],'request_sha256':hashlib.sha256(json.dumps(j,sort_keys=True).encode()).hexdigest(),'reserve':j['reserve'],'timestamp':time.time()})+'\n')
   persist()
   batch_results=[]
   with ThreadPoolExecutor(max_workers=4) as ex:
    for future in as_completed([ex.submit(call,j) for j in batch]):
     r=future.result();results.append(r);batch_results.append(r)
     if 'response' in r.get('provider',{}):
      u=r['provider']['response'];actual_peak+=(u.get('input_tokens') or 0)*.3/1e6+(u.get('output_tokens') or 0)*1.2/1e6
     with (live/'results.jsonl').open('a') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
     persist()
   if any(r['status']!='PARSED' for r in batch_results):persist('STOPPED_REVIEW_REQUIRED');break
   if actual_peak>reserved+1e-6:persist('STOPPED_RESERVATION_UNDERESTIMATE');break
   if len(results)==4:print('INITIAL4_GATE_PASSED',flush=True)
  else:persist('COMPLETE_WITH_FAILURES' if any(r['status']!='PARSED' for r in results) else 'COMPLETE')
 except BaseException as e:
  status['execution_error']=type(e).__name__;persist('STOPPED_EXECUTION_ERROR');raise
 finally:
  score(results,xs)
 print(json.dumps(status),flush=True)
if __name__=='__main__':
 if sys.argv[1]=='verify':verify();print('PASS456 synthetic requests')
 elif sys.argv[1]=='worker':worker()
 else:run()
