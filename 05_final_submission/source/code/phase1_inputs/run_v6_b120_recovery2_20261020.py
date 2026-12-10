"""Authorized120-response development pilot; immutable jobs, no retries, budget reserve."""
import os,sys,json,hashlib,subprocess,time,math
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'code/phase1_rag_llm'))
from household_decision_v2 import messages,synthetic,anchor,score_prediction
from v6_format_recovery2_20261020 import parse
from deepseek_observable_transport_v1 import DeepSeekTransport
SOURCE=ROOT/'outputs/phase1_inputs/household_decision_v6_target_state_20261020'
OUT=ROOT/'outputs/phase1_evaluation_v1/v6_b120_20261020'
def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):
 tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');tmp.replace(p)
def lines(p,rs):p.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rs))
def key():
 if os.environ.get('DEEPSEEK_API_KEY'):return
 for line in (ROOT/'.env').read_text().splitlines():
  n,sep,v=line.strip().removeprefix('export ').partition('=')
  if sep and n.strip()=='DEEPSEEK_API_KEY':os.environ[n.strip()]=v.strip().strip('"').strip("'")
 if not os.environ.get('DEEPSEEK_API_KEY'):raise ValueError('Credential unavailable')
def tags(x):
 out=set();idx=x['supplied_realized_jobloss_path']['person_member_index']
 for b in x['목표연도 가구상태']:
  d=b['기준과의 관측 차이']
  if d['기준명부에만 있는 가구원번호'] or d['목표명부에만 있는 가구원번호']:out.add('composition')
  for q in d['관측값 차이']:
   k=q['항목']
   if 'education/' in k and 'reported_grade' not in k:out.add('education')
   if k in ['housing_tenure','housing_type']:out.add('housing')
   if 'employment_status' in k and not k.startswith(f'가구원{idx}/'):out.add('other_employment')
 return out
def prepare():
 if OUT.exists():raise FileExistsError('Preserve existing run')
 m=json.loads((SOURCE/'manifest.json').read_text())
 for n,h in m['files'].items():assert sha(SOURCE/n)==h
 xs=read(SOURCE/'1b/korean_inputs.jsonl');links={r['case_id']:r for r in read(SOURCE/'1b/private_linkage.jsonl')};req={r['case_id']:r for r in read(SOURCE/'1b/requests.jsonl')}
 ordered=sorted(xs,key=lambda r:hashlib.sha256(('20261020-b120:'+r['case_id']).encode()).hexdigest());selected=[];families=set();counts=Counter()
 for i in range(30):
  wanted=['education','composition','other_employment','housing'][i%4]
  eligible=[r for r in ordered if links[r['case_id']]['family'] not in families and wanted in tags(r['model_input'])]
  assert eligible;r=eligible[0];selected.append(r);families.add(links[r['case_id']]['family']);counts[wanted]+=1
 for r in ordered:
  if len(selected)==40:break
  if links[r['case_id']]['family'] not in families and not tags(r['model_input']):selected.append(r);families.add(links[r['case_id']]['family'])
 assert len(selected)==len(families)==40 and sum(bool(tags(r['model_input'])) for r in selected)==30
 settings=dict(provider='deepseek',base_url='https://api.deepseek.com',model='deepseek-flash',temperature=None,max_output_tokens=32768,timeout_seconds=600,response_format='json_object',thinking_mode='enabled',reasoning_effort='high',max_calls=120,max_cost_usd=10)
 jobs=[]
 for repeat in range(3):
  for r in selected:
   x=r['model_input'];ms=req[r['case_id']]['messages'];assert ms==messages(x)
   z=parse(json.dumps(synthetic(x)),x);assert all(z['facts_match'].values()) and not z['reference_errors']
   reserve=(len(json.dumps(ms,ensure_ascii=False).encode())+2048)*.3/1e6+32768*1.2/1e6
   jobs.append(dict(case_id=r['case_id'],repeat=repeat,messages=ms,reserve=reserve))
 bound=sum(j['reserve'] for j in jobs);assert bound<10
 # Select labels only AFTER membership has been fixed using inputs alone.
 ids={r['case_id'] for r in selected};targets=[r for r in read(SOURCE/'1b/targets.jsonl') if r['case_id'] in ids]
 OUT.mkdir();lines(OUT/'inputs.jsonl',selected);lines(OUT/'targets.jsonl',targets);lines(OUT/'jobs.jsonl',jobs);write(OUT/'settings.json',settings)
 report=dict(status='PREFLIGHT_PASSED',planned=120,cases=40,unique_families=40,changed=30,no_selected_change=10,selection_slots=dict(counts),target_records=sum(len(r['model_input']['target_years']) for r in selected),peak_reservation_usd=bound,max_cost_usd=10,automatic_retries=0,concurrency=4,first_gate=4,source_manifest=sha(SOURCE/'manifest.json'),files={p.name:sha(p) for p in OUT.iterdir()},script_sha256=sha(Path(__file__)),api_calls=0,model_version_documented='DeepSeek-V4.1-Flash-1017; alias deepseek-flash',authorization='User explicitly approves preflight and120-response v6-only run on2026-10-20; previous hold lifted only for this run.')
 write(OUT/'manifest.json',report);write(ROOT/'docs/evidence/v6_b120_preflight_2026_10_20.json',report);print(json.dumps(report,ensure_ascii=False))
def worker():
 key();r=json.load(sys.stdin)
 try:print(json.dumps({'response':DeepSeekTransport(r['settings'])(r['messages'])},ensure_ascii=False))
 except Exception as e:print(json.dumps({'error':type(e).__name__,'details':getattr(e,'safe_details',{})}))
def score(results):
 xs={r['case_id']:r['model_input'] for r in read(OUT/'inputs.jsonl')};ys={r['case_id']:r['observed_output'] for r in read(OUT/'targets.jsonl')}
 c=json.loads((ROOT/'data/reference/cpi_annual_national_2020base_2005_2023.json').read_text())['index_by_year'];factor=lambda _,y:c['2023']/c[str(y)]
 vals=[];pers=[]
 for cid,x in xs.items():
  rr=[r for r in results if r['case_id']==cid and r['status']=='PARSED']
  if not rr:continue
  vals.append(sum(sum(q['item_mae_real2023'] for q in score_prediction(r['parsed'],ys[cid],factor))/len(x['target_years']) for r in rr)/len(rr))
  rev={v:k for k,v in __import__('household_decision_v2').ITEMS.items()};pred={'prediction':{str(y):{rev[k]:v for k,v in anchor(x)['items'].items()} for y in x['target_years']}}
  for y in x['target_years']:
   pred['prediction'][str(y)]={k:v*factor(1,anchor(x)['reference_year'])/factor(1,y) for k,v in pred['prediction'][str(y)].items()}
  pers.append(sum(q['item_mae_real2023'] for q in score_prediction(pred,ys[cid],factor))/len(x['target_years']))
 write(OUT/'initial_scores.json',dict(cases_with_valid_draws=len(vals),item_mae_real2023=sum(vals)/len(vals) if vals else None,persistence_mae_real2023=sum(pers)/len(pers) if pers else None,note='Equal cases, within-case equal years and available draws; initial score only. Full variability/semantic audit pending.'))
def run():
 key();m=json.loads((OUT/'manifest.json').read_text())
 for n,h in m['files'].items():assert sha(OUT/n)==h
 assert sha(Path(__file__).with_name('run_v6_b120_20261020.py'))==m['script_sha256']
 live=OUT/'recovery2';live.mkdir(exist_ok=False);settings=json.loads((OUT/'settings.json').read_text());jobs=read(OUT/'jobs.jsonl');xs={r['case_id']:r['model_input'] for r in read(OUT/'inputs.jsonl')};results=[];reserved=0
 prior=read(OUT/'live/results.jsonl')+read(OUT/'recovery1/results.jsonl');sent=read(OUT/'live/dispatch.jsonl')+read(OUT/'recovery1/dispatch.jsonl')
 assert len(prior)==len(sent)==8
 completed={(r['case_id'],r['repeat']) for r in prior};assert len(completed)==8
 assert completed=={(r['case_id'],r['repeat']) for r in sent}
 for r in prior:
  r['first_status']=r['status'];r['parsed']=parse(r['provider']['response']['text'],xs[r['case_id']]);assert not r['parsed']['judgment_structure_errors'];r['status']='PARSED';results.append(r)
 reserved=sum(r['reserve'] for r in sent)
 jobs=[j for j in jobs if (j['case_id'],j['repeat']) not in completed];assert len(jobs)==112
 lines(live/'reused_results.jsonl',results)
 caf=subprocess.Popen(['caffeinate','-i','-w',str(os.getpid())],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 def call(j):
  try:
   p=subprocess.run([sys.executable,str(Path(__file__).resolve()),'worker'],input=json.dumps({'settings':settings,'messages':j['messages']}),text=True,capture_output=True,timeout=630)
   out=json.loads(p.stdout);r={'case_id':j['case_id'],'repeat':j['repeat'],'provider':out,'status':'TRANSPORT_UNKNOWN'}
   if 'response' in out:
    u=out['response'];r['status']='PROVIDER_CHECK_FAILED'
    if u['model']==settings['model'] and u['finish_reason']=='stop' and all(type(u.get(k)) is int and u[k]>=0 for k in ['input_tokens','output_tokens']):
     r['status']='SCHEMA_FAILED'
     try:r['parsed']=parse(u['text'],xs[j['case_id']]);r['status']='PARSED';r['diagnostic_structure_valid']=not r['parsed']['judgment_structure_errors']
     except Exception as e:r['parse_error']=type(e).__name__
   return r
  except Exception as e:return {'case_id':j['case_id'],'repeat':j['repeat'],'status':'TRANSPORT_UNKNOWN','error':type(e).__name__}
 write(live/'status.json',{'status':'RUNNING','dispatched':8,'completed':8,'pid':os.getpid()})
 for start in range(0,len(jobs),4):
  batch=jobs[start:start+4];cost=sum(j['reserve'] for j in batch)
  if reserved+cost>settings['max_cost_usd']:break
  reserved+=cost
  with (live/'dispatch.jsonl').open('a') as f:
   for j in batch:f.write(json.dumps({'case_id':j['case_id'],'repeat':j['repeat'],'request_sha256':hashlib.sha256(json.dumps(j,sort_keys=True).encode()).hexdigest(),'reserve':j['reserve'],'timestamp':time.time()})+'\n')
  write(live/'status.json',{'status':'RUNNING','dispatched':8+start+len(batch),'completed':len(results),'reserved_usd':reserved,'pid':os.getpid()})
  with ThreadPoolExecutor(max_workers=4) as pool:
   for r in pool.map(call,batch):
    results.append(r)
    with (live/'results.jsonl').open('a') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
  failed=any(r['status']!='PARSED' for r in results)
  state='STOPPED_REVIEW_REQUIRED' if failed else 'COMPLETE' if len(results)==120 else 'RUNNING'
  write(live/'status.json',{'status':state,'dispatched':8+start+len(batch),'completed':len(results),'parsed':sum(r['status']=='PARSED' for r in results),'reserved_usd':reserved,'pid':os.getpid()})
  if failed:break
 score(results)
if __name__=='__main__':{'prepare':prepare,'worker':worker,'run':run}[sys.argv[1]]()
