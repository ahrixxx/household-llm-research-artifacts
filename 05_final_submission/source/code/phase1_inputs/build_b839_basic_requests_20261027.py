"""Offline basic-only request bundle; no API access. Separate explicit launch manifest required."""
import json,copy,math
from pathlib import Path
from collections import Counter
import numpy as np
from prepare_b839_nested_20261027 import OUT,ROOT,SOURCE,read,save,lines,sha,b
from household_decision_v2 import ITEMS,messages,synthetic,parse,anchor,sign

def main():
 dest=OUT/'basic_requests';assert not dest.exists()
 prep=json.loads((OUT/'preparation.json').read_text())
 for n,h in prep['files'].items():assert sha(OUT/n)==h
 xs={r['case_id']:r['model_input'] for r in read(OUT/'inputs_private.jsonl')};roles={r['case_id']:r for r in read(OUT/'folds_private.jsonl')}
 prompt=(OUT/'prompt_basic.txt').read_text();add=(OUT/'prompt_hybrid_addendum.txt').read_text();jobs=[];inputs=[];checks=0
 for c,x0 in xs.items():
  for arm in ['llm']:
   x=copy.deepcopy(x0)
   ms=messages(x);ms[0]['content']=prompt+('\n'+add if arm=='catboost_llm' else '')
   obj=synthetic(x)
   parsed=parse(json.dumps(obj,ensure_ascii=False),x)
   assert all(parsed['facts_match'].values()) and not parsed['reference_errors'] and not parsed['judgment_structure_errors']
   assert all(all(v for k,v in z.items() if k not in ['year','item']) for z in parsed['direction_amount_checks']);checks+=1
   size=len(json.dumps(ms,ensure_ascii=False).encode());reserve=((size+2048)*.15+32768*.6)/1e6
   jobs.append({'case_id':c,'arm':arm,'repeat':0,'messages':ms,'reserve_usd':reserve,'input_bytes':size})
   inputs.append({'case_id':c,'arm':arm,'model_input':x})
 assert len(jobs)==839 and len({(j['case_id'],j['arm'],j['repeat']) for j in jobs})==839
 # Preserve paired order but interleave across cases. No outcomes determine ordering.
 import hashlib
 jobs.sort(key=lambda j:(hashlib.sha256(('B839-run:'+j['case_id']).encode()).hexdigest(),j['arm']))
 dest.mkdir();lines(dest/'jobs_private.jsonl',jobs);lines(dest/'inputs_private.jsonl',inputs)
 settings={'provider':'deepseek','base_url':'https://api.deepseek.com','model':'deepseek-flash','documented_version':'DeepSeek-V4.1-Flash-1017','temperature':None,'max_output_tokens':32768,'timeout_seconds':600,'response_format':'json_object','thinking_mode':'enabled','reasoning_effort':'high','concurrency':8,'offpeak_only':True,'offpeak_guard_seconds':660,'automatic_retries':0,'max_calls':839,'max_cost_usd':None,'launch_authorized':False}
 save(dest/'settings.json',settings)
 costs={a:sum(j['reserve_usd'] for j in jobs if j['arm']==a) for a in ['llm']}
 report={'status':'OFFLINE_REQUEST_CHECKS_PASSED_LAUNCH_LOCKED','events':839,'families':745,'target_year_rows':1021,'requests':839,'repeats':1,'additional_repeats_scheduled':0,'synthetic_checks':checks,'basic_inputs_unchanged':839,'offpeak_no_cache_conservative_reservation_usd':costs,'total_reservation_usd':sum(costs.values()),'suggested_cap_usd':math.ceil(sum(costs.values())),'reservation_method':'UTF8 serialized message bytes+2048 used as conservative input token proxy;32768 output tokens each; no cache savings; planning reservation, not actual bill or tokenizer-proven bound','pricing_source':'https://api-docs.deepseek.com/quick_start/pricing/','pricing_checked':'2026-10-27','offpeak_input_cache_miss_per_million':.15,'offpeak_output_per_million':.6,'files':{p.name:sha(p) for p in dest.iterdir()},'new_api_calls':0,'remaining':['Basic LLM scope approved; exact 1-B budget cap still pending','Review final audit report','Additional repetition subset size pending; no extra requests scheduled']}
 save(dest/'manifest.json',report);save(ROOT/'docs/evidence/b839_basic_request_preflight_20261027.json',report)
 print(json.dumps({k:v for k,v in report.items() if k!='files'},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
