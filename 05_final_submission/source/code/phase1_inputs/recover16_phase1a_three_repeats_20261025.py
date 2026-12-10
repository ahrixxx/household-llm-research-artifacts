"""Frozen A1000 x two arms x five draws. Offpeak only; durable zero-resend journal."""
import signal
import argparse, fcntl, hashlib, json, os, subprocess, sys, time
from pathlib import Path
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from recover3_catboost_llm_a98_20261021 import parse, worker, credential
from parse_phase1a_three_recovery16_20261025 import parse
from household_decision_v2 import synthetic
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'outputs/phase1_evaluation_v1/final_a1000_candidate_20261024'
PREP=OUT/'five_repeat_preparation'
LIVE=OUT/'three_repeat_recovery16'
CAP=66.0
CONCURRENCY=8

def read(p):
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(o): return hashlib.sha256(json.dumps(o,sort_keys=True).encode()).hexdigest()
def key(r): return (r['case_id'],r['arm'],r['repeat'])
def save(p,o):
    tmp=p.with_suffix('.tmp')
    with tmp.open('w') as f:
        json.dump(o,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    tmp.replace(p)
def append(p,o):
    with p.open('a') as f:
        f.write(json.dumps(o,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
def offpeak(t):
    # Conservative: no holiday exemptions needed. UTC avoids host timezone ambiguity.
    return t.weekday()>=5 or not (1<=t.hour<4 or 6<=t.hour<10)
def safe_window(t):
    return all(offpeak(t+timedelta(seconds=s)) for s in range(0,661))
def reserve(j): return j['conservative_peak_reservation_usd']/2

def verify():
    for base in [OUT,PREP]:
        m=json.loads((base/'manifest.json').read_text())
        for n,h in m['files'].items(): assert sha(base/n)==h,(base.name,n)
        for n,h in m.get('sources',{}).items(): assert sha(ROOT/n)==h,n
    cm=json.loads((OUT/'approved_cohort_999_20261024/manifest.json').read_text())
    assert sha(OUT/'approved_cohort_999_20261024/cohort_private.json')==cm['cohort_sha256']
    for n,h in cm['source_sha256'].items(): assert sha(ROOT/n)==h,n
    xs={r['case_id']:r['model_input'] for r in read(OUT/'inputs.jsonl')}
    templates={a:{r['case_id']:r['messages'] for r in read(OUT/f'{a}_request_templates_private.jsonl')} for a in ['llm_v61','catboost_llm']}
    jobs=read(PREP/'schedule_private.jsonl')
    assert len(xs)==1000 and len(jobs)==len({key(j) for j in jobs})==10000
    assert {key(j) for j in jobs}=={(c,a,r) for c in xs for a in templates for r in range(5)}
    for j in jobs:
        assert digest(templates[j['arm']][j['case_id']])==j['messages_sha256']
    for c,x in xs.items():
        for a in templates:
            obs=json.loads(templates[a][c][1]['content'])['가구입력']
            if a=='catboost_llm': obs.pop('통계모형예측')
            assert obs==x
        p=parse(json.dumps(synthetic(x),ensure_ascii=False),x)
        assert all(p['facts_match'].values())
    return jobs,xs,templates

def accounted(sent,results):
    by={key(r):r for r in results}
    assert len(by)==len(results) and len({key(r) for r in sent})==len(sent)
    assert set(by)<=set(key(s) for s in sent)
    total=0
    for s in sent:
        r=by.get(key(s),{});u=r.get('provider',{}).get('response',{})
        if all(type(u.get(k)) is int and u[k]>=0 for k in ['input_tokens','output_tokens']):
            # No cache savings credited, conservative metered accounting.
            total+=(u['input_tokens']*.15+u['output_tokens']*.6)/1e6
        else: total+=s['reserve_usd']
    return total

def call(j,s,x,messages):
    r={k:j[k] for k in ['case_id','arm','repeat']};r['status']='TRANSPORT_UNKNOWN'
    try:
        p=subprocess.run([sys.executable,str(Path(__file__).resolve()),'worker'],input=json.dumps({'settings':s,'messages':messages}),text=True,capture_output=True,timeout=630)
        r['provider']=json.loads(p.stdout)
        if 'response' in r['provider']:
            u=r['provider']['response'];r['status']='PROVIDER_CHECK_FAILED'
            if u['model']==s['model'] and u['finish_reason']=='stop' and all(type(u.get(k)) is int and u[k]>=0 for k in ['input_tokens','output_tokens']):
                r['status']='SCHEMA_FAILED'
                try:
                    r['parsed']=parse(u['text'],x);r['status']='PARSED'
                    r['diagnostic_structure_valid']=not r['parsed']['judgment_structure_errors']
                except Exception as e: r['parse_error']=type(e).__name__
    except Exception as e: r['error']=type(e).__name__
    r['finished_at']=time.time()
    return r

def run():
    jobs,xs,templates=verify()
    jobs=[j for j in jobs if j['repeat']<3]
    assert len(jobs)==6000 and read(LIVE/'schedule_private.jsonl')==jobs
    execution=json.loads((OUT/'launch_manifest_20261024.json').read_text())
    assert execution['max_cost_usd']==CAP and execution['launch_authorized'] is True
    for n,h in execution['dependencies'].items(): assert sha(ROOT/n)==h,n
    credential()
    LIVE.mkdir(exist_ok=True)
    with (LIVE/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        sent=read(LIVE/'dispatch.jsonl');results=read(LIVE/'results.jsonl')
        by={key(j):j for j in jobs}
        for s in sent:
            assert s['request_sha256']==digest(by[key(s)])
            assert s['reserve_usd']==reserve(by[key(s)])
        total=accounted(sent,results)
        # A crash after durable dispatch remains uncertain, never automatically resent.
        assert {key(s) for s in sent}=={key(r) for r in results},'Unresolved durable dispatch: review required'
        assert all(r['status']=='PARSED' or r.get('terminal_failure_preserved') is True for r in results),'Prior failure: review required'
        settings=json.loads((PREP/'settings_proposed.json').read_text())
        status=dict(pid=os.getpid(),concurrency=CONCURRENCY,planned=6000,max_cost_usd=CAP,automatic_retries=0,offpeak_only=True,started_at=time.time())
        def persist(state):
            status.update(status=state,dispatched=len(sent),completed=len(results),parsed=sum(r['status']=='PARSED' for r in results),failed=sum(r['status']!='PARSED' for r in results),unrequested=6000-len(sent),accounted_no_cache_plus_unknown_reserve_usd=accounted(sent,results),updated_at=time.time())
            save(LIVE/'status.json',status)
        persist('RUNNING')
        subprocess.Popen(['caffeinate','-i','-w',str(os.getpid())],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        done={key(s) for s in sent};remaining=[j for j in jobs if key(j) not in done]
        stopping=[False]
        def request_stop(signum,frame): stopping[0]=True
        signal.signal(signal.SIGTERM,request_stop)
        signal.signal(signal.SIGINT,request_stop)
        try:
            for start in range(0,len(remaining),CONCURRENCY):
                if stopping[0] or (LIVE/'STOP_AFTER_BATCH').exists():
                    persist('STOPPED_USER_REQUEST');break
                batch=remaining[start:start+CONCURRENCY]
                while not safe_window(datetime.now(timezone.utc)):
                    persist('WAITING_OFFPEAK');time.sleep(30)
                if accounted(sent,results)+sum(reserve(j) for j in batch)>CAP:
                    persist('STOPPED_BUDGET');break
                for j in batch:
                    d={k:j[k] for k in ['case_id','arm','repeat']}
                    d.update(request_sha256=digest(j),reserve_usd=reserve(j),timestamp=time.time())
                    append(LIVE/'dispatch.jsonl',d);sent.append(d)
                persist('RUNNING');batch_results=[]
                with ThreadPoolExecutor(max_workers=CONCURRENCY) as ex:
                    futures=[ex.submit(call,j,settings,xs[j['case_id']],templates[j['arm']][j['case_id']]) for j in batch]
                    for f in as_completed(futures):
                        r=f.result();append(LIVE/'results.jsonl',r);results.append(r);batch_results.append(r);persist('RUNNING')
                if any(r['status']!='PARSED' for r in batch_results):
                    persist('STOPPED_REVIEW_REQUIRED');break
                if any((r['provider']['response']['input_tokens']*.15+r['provider']['response']['output_tokens']*.6)/1e6>reserve(by[key(r)]) for r in batch_results):
                    persist('STOPPED_RESERVATION_UNDERESTIMATE');break
                if len(results)==4: print('INITIAL4_GATE_PASSED',flush=True)
            else: persist('COMPLETE_WITH_FAILURES' if any(r['status']!='PARSED' for r in results) else 'COMPLETE')
        except BaseException as e:
            status['error']=type(e).__name__;persist('STOPPED_EXECUTION_ERROR');raise
        print(json.dumps(status),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['verify','run','worker']);args=ap.parse_args()
    if args.action=='worker': worker()
    elif args.action=='verify': verify();print('PASS: 10000 hashes/keys, 2000 paired inputs, 1000 synthetic contracts; no API/targets')
    else: run()
