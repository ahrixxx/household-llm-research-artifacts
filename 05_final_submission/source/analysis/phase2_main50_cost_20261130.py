"""No API calls. Historical-token calibration plus actual50 full-input dimensions."""
from pathlib import Path
from collections import defaultdict
import json,hashlib,statistics
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/phase2_main50_launch_preparation_20261130'
RECORDS=ROOT/'outputs/phase2_main50_ready_20261130/offline_full24_v2/records_prompt_v53_full_memory'

def narrative_bytes(x):
 if isinstance(x,list):return sum(narrative_bytes(v)for v in x)
 if not isinstance(x,dict):return 0
 total=0
 for k,v in x.items():
  if k in ('reason','text','lessons','next_plan_considerations','asset_payment_reason','deviation_reason'):
   total+=len(json.dumps(v,ensure_ascii=False).encode())
  else:total+=narrative_bytes(v)
 return total

def key(c,m,s):return c,m,('plan' if s=='revise_plan' else s)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 budget=ROOT/'outputs/phase2_pilot16_live_20261108/budget.json';bh=sha(budget)
 prior=ROOT/'outputs/phase2_sample_budget_20261124/rows.json';rows=json.loads(prior.read_text());groups=defaultdict(list)
 files=sorted((ROOT/'outputs/phase2_mini8_v43_full_live_20261120/provider_journal').glob('*/response/*.json'))
 assert len(rows)==len(files)==1818
 for x,f in zip(rows,files):
  messages=json.loads((f.parent.parent/'request'/f.name).read_text())['data']['messages'];q=json.loads(messages[1]['content'])
  assert (q['month'],q['stage'])==(x['month'],x['stage'])
  x=dict(x,narrative_bytes=narrative_bytes(q['context']))
  groups[key(x['condition'],x['month'],x['stage'])].append(x)
 result=[]
 for i,f in enumerate(sorted(RECORDS.glob('*/request/*.json')),1):
  r=json.loads(f.read_text());q=r['data'];ns=r['namespace'];g=groups[key(ns['condition'],q['month'],q['stage'])]
  ratio=statistics.mean(x['input_tokens_per_byte'] for x in g)
  encoded=len(q['system'].encode())+len(json.dumps({k:v for k,v in q.items()if k!='system'},ensure_ascii=False,sort_keys=True).encode())+256
  # Keep the complete real historical input as a floor; substitute historical
  # prose density into the actual50 synthetic input instead of accepting short mocks.
  prose=statistics.mean(x['narrative_bytes']for x in g)
  adjusted_bytes=encoded+max(0,prose-narrative_bytes(q['context']))
  inp=max(adjusted_bytes*ratio,statistics.mean(x['input_tokens_proxy']for x in g))
  out=statistics.mean(x['output_tokens_proxy']for x in g)
  factor=max(1,len(g)/8)
  hit=statistics.mean(max(0,(x['no_cache_cny']-x['cny'])*1e6/.98)for x in g)
  result.append(dict(household=ns['household'],condition=ns['condition'],month=q['month'],stage=q['stage'],input_tokens_proxy=inp,output_tokens_proxy=out,historical_call_factor=factor,base_cny=(inp-.98*min(hit,inp)+4*out)/1e6*factor,no_cache_cny=(inp+4*out)/1e6*factor))
  if i%2000==0:print('cost inputs',i,flush=True)
 assert len(result)==11200
 base=sum(r['base_cny']for r in result);no=sum(r['no_cache_cny']for r in result)
 summary=dict(status='ESTIMATE_NOT_BILL',households=50,conditions=4,months=24,repeats=1,requests_without_retries=11200,base_cny=base,no_cache_cny=no,no_cache_plus50percent_cny=no*1.5,
  extra_validation_reserve_cny=600,planned_total_with_reserve_cny=no*1.5+600,
  by_period={label:dict(base_cny=sum(r['base_cny']for r in result if lo<=r['month']<=hi),no_cache_cny=sum(r['no_cache_cny']for r in result if lo<=r['month']<=hi))for label,lo,hi in [('m01',1,1),('m02_04',2,4),('m05_12',5,12),('m13_24',13,24)]},
  tariff=dict(currency='CNY',per_million=dict(offpeak_hit=.02,offpeak_miss=1,offpeak_output=4,peak_hit=.04,peak_miss=2,peak_output=8),source='https://api-docs.deepseek.com/zh-cn/quick_start/pricing/',checked='2026-11-30'),
  paid_calls=0,past_spending_included=False,
  assumptions=['Input token/byte ratios from 1818 real responses; not an official tokenizer.','Actual50 full input sizes plus historical prose-density adjustment; historical full input proxy is a floor.','Historical reasoning/output length and retry frequency retained; future behavior and reasoning are unknown.','Cache credit capped at past hit tokens; no-cache plus50% is a planning allowance, not a confidence interval or guaranteed ceiling.','No budget creation or authorization by this script.'])
 OUT.mkdir(exist_ok=True)
 for name,data in [('cost_rows',result),('cost_preflight',summary)]:
  (OUT/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
 assert sha(budget)==bh
 print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()
