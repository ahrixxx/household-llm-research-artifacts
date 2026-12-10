"""Read-only verification of top-five D1-C trajectories and plan quotations."""
import json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];LIVE=ROOT/'outputs/phase2_main50_v53_live';OUT=LIVE/'top5_d1_audit_20261206'
def strings(x):
 if isinstance(x,str):yield x
 elif isinstance(x,dict):
  for v in x.values():yield from strings(v)
 elif isinstance(x,list):
  for v in x:yield from strings(v)
def main():
 ps=json.loads((LIVE/'completion_analysis_20261205/paths_private.json').read_text());top=json.loads((ROOT/'outputs/phase2_main50_d1_distribution_20261206/results_private.json').read_text())['D1-C']['rows'][-5:][::-1];result=[];sources={}
 for row in top:
  h=row['household'];rec=dict(household=h,cumulative_difference=row['difference'],monthly_equivalent=row['monthly_equivalent'],conditions={})
  for c in ['C','D1']:
   p=next(p for p in ps if p['household']==h and p['condition']==c)
   folder=next(f.parent.parent for f in (LIVE/'records_prompt_v53_full_memory').glob('*/config/run.json') if (lambda j:j['namespace']['household']==h and j['namespace']['condition']==c)(json.loads(f.read_text())))
   raw=[]
   for f in (folder/'response').glob('*.json'):
    j=json.loads(f.read_text());t=j['data']['raw_text']
    try:v=json.loads(t.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip());ss=set(strings(v))
    except ValueError:ss=set()
    raw.append((f,t,ss))
   plans=[]
   for f in sorted((folder/'plan').glob('*.json')):
    j=json.loads(f.read_text());reason=j['data']['reason'];matches=[q for q,t,ss in raw if reason in ss or json.dumps(reason,ensure_ascii=False)[1:-1] in t]
    assert matches,(h,c,f.name,'reason not found in saved raw response')
    for q in [f,*matches]:sources[str(q.relative_to(ROOT))]=hashlib.sha256(q.read_bytes()).hexdigest()
    plans.append(dict(month=j['month'],reason=reason,plan_file=str(f.relative_to(ROOT)),raw_files=[str(q.relative_to(ROOT)) for q in matches]))
   vals=[m['consumption'] for m in p['months']];rec['conditions'][c]=dict(monthly_consumption=vals,change_months=[i+1 for i in range(24) if not i or vals[i]!=vals[i-1]],cbdc_expired=sum(m['cbdc_expired'] for m in p['months']),arrears_end=p['months'][-1]['arrears_end'],plans=plans)
  result.append(rec)
 OUT.mkdir(exist_ok=True);(OUT/'verified_plan_sources_private.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));(OUT/'source_hashes_private.json').write_text(json.dumps(sources,indent=2));print('PASS',len(result),'households;',sum(len(z['plans']) for r in result for z in r['conditions'].values()),'plans matched saved raw responses; paid_calls=0')
if __name__=='__main__':main()
