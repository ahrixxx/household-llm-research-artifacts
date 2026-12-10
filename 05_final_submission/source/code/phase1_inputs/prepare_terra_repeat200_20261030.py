"""Input-only stratified family sampling; no targets or prediction values used."""
import json,hashlib,collections,math
from pathlib import Path
from run_terra_b839_batch_20261030 import BASE,read,sha
OUT=BASE/'terra_repeat200_20261030';SEED='terra-repeat200-20261030-v1'
def h(x):return hashlib.sha256((SEED+str(x)).encode()).hexdigest()
def write(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2))
def main():
 assert not OUT.exists();OUT.mkdir()
 prior=BASE/'terra_flex_recovery4_20261030';pilot=BASE/'terra_basic_pilot10_20261030'
 # Only success status/identifiers are used, never parsed predictions, truth, or errors.
 rs=read(prior/'results_private.jsonl')+read(pilot/'results_private.jsonl')
 good={a:{r['case_id'] for r in rs if r['arm']==a and r['status']=='PARSED'} for a in ['llm','catboost_llm']}
 eligible=good['llm']&good['catboost_llm'];roles={r['case_id']:r for r in read(BASE/'folds_private.jsonl')};xs={r['case_id']:r['model_input'] for r in read(BASE/'inputs_private.jsonl')}
 families=collections.defaultdict(list)
 for c in eligible:families[roles[c]['family']].append(c)
 reps=[min(v,key=h) for v in families.values()];strata=collections.defaultdict(list)
 def group(c):
  x=xs[c];size=int(x['household_before_event']['reported_household_size']);return (int(x['event_year']),min(size,4))
 for c in reps:strata[group(c)].append(c)
 raw={s:200*len(v)/len(reps) for s,v in strata.items()};quota={s:math.floor(q) for s,q in raw.items()}
 for s in sorted(raw,key=lambda s:(-(raw[s]-quota[s]),h(s)))[:200-sum(quota.values())]:quota[s]+=1
 selected=[c for s in sorted(strata) for c in sorted(strata[s],key=h)[:quota[s]]];selected.sort(key=h)
 assert len(selected)==len({roles[c]['family'] for c in selected})==200
 roster=[dict(case_id=c,family=roles[c]['family'],fold=roles[c]['fold'],event_year=group(c)[0],size_group=group(c)[1]) for c in selected]
 with (OUT/'roster_private.jsonl').open('x') as f:
  for r in roster:f.write(json.dumps(r,ensure_ascii=False)+'\n')
 originals={};sources={}
 for folder in ['basic_requests','hybrid_requests']:
  p=BASE/folder/'jobs_private.jsonl';sources[str(p.relative_to(BASE))]=sha(p)
  for j in read(p):originals[(j['case_id'],j['arm'])]=j
 jobs=[]
 for c in selected:
  block=[]
  for a in ['llm','catboost_llm']:
   j=originals[c,a];body=dict(model='gpt-6.1-terra',input=j['messages'],reasoning={'effort':'high'},max_output_tokens=32768,text={'format':{'type':'json_object'}},store=False,service_tier='flex')
   for rep in [2,3]:
    block.append(dict(case_id=c,arm=a,repeat=rep,body=body,request_sha256=hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest(),reserve_usd=((len(json.dumps(j['messages'],ensure_ascii=False).encode())+4096)*1.25+32768*5)/1e6,custom_id='t'+h((c,a,rep))[:32]))
  jobs.extend(sorted(block,key=lambda j:h(j['custom_id'])))
 assert len(jobs)==len({j['custom_id'] for j in jobs})==800
 for j in jobs:assert j['body']['input']==originals[j['case_id'],j['arm']]['messages']
 with (OUT/'jobs_private.jsonl').open('x') as f:
  for j in jobs:f.write(json.dumps(j,ensure_ascii=False)+'\n')
 sources.update({str(p.relative_to(BASE)):sha(p) for p in [BASE/'folds_private.jsonl',BASE/'inputs_private.jsonl',prior/'results_private.jsonl',pilot/'results_private.jsonl']})
 audit=dict(eligible_events=len(eligible),eligible_families=len(reps),selected_events=200,selected_unique_families=200,selection='One hash-selected event per eligible family, proportional largest-remainder strata by event year x household size (1/2/3/4+), deterministic hash sampling',seed=SEED,status_eligibility='Both first responses PARSED; no prediction value or target/error used',strata=[dict(year=s[0],size=s[1],pool=len(strata[s]),selected=quota[s]) for s in sorted(strata)],fold_counts=dict(collections.Counter(r['fold'] for r in roster)),planned=800,request_messages_unchanged=True,targets_read=False)
 write(OUT/'selection_audit.json',audit)
 runner=Path(__file__).with_name('run_terra_repeat200_20261030.py')
 write(OUT/'manifest.json',dict(planned_new=800,prior_reused=400,budget_usd=25,pilot_accounted_usd=0,source_hashes=sources,pilot_results_sha256=sha(pilot/'results_private.jsonl'),jobs_sha256=sha(OUT/'jobs_private.jsonl'),roster_sha256=sha(OUT/'roster_private.jsonl'),runner_sha256=sha(runner),deadline_kst='2026-10-31T23:59:00+09:00',last_dispatch_kst='2026-10-31T23:29:00+09:00',authorization='2026-10-30 user approved 200 common events x two arms x two additional repeats; OpenAI household+CatBoost OOF transmission; additional USD25 cap; same Terra Flex high/32768 8 parallel; no standard fallback',selection_audit_sha256=sha(OUT/'selection_audit.json')))
 print(json.dumps({k:v for k,v in audit.items() if k!='strata'},ensure_ascii=False))
if __name__=='__main__':main()
