"""Descriptive paired policy outcomes by existing KDI and resource strata; no calls."""
from pathlib import Path
import json, hashlib, statistics as st
from itertools import combinations
from phase2_main50_sensitivity46_20261208 import values
R=Path(__file__).resolve().parents[1]
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def stats(v):
 return dict(n=len(v),mean=st.mean(v),median=st.median(v),sd=st.stdev(v) if len(v)>1 else None,positive=sum(x>1e-7 for x in v),negative=sum(x< -1e-7 for x in v),zero=sum(abs(x)<=1e-7 for x in v))
def main():
 sources={k:R/p for k,p in dict(strata='outputs/phase2_kdi590_vulnerability_20261210/rows_private.json',roster='outputs/phase2_main50_frozen_20261130/roster_private.json',paths='outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json',reference='outputs/phase2_main50_sensitivity46_20261208/results.json').items()}
 hashes={k:digest(p) for k,p in sources.items()}
 load=lambda k:json.loads(sources[k].read_text())
 meta={r['record_id']:r for r in load('strata') if r['selected']}
 roster=load('roster'); rows={r['sample_id']:meta[r['record_id']] for r in roster}
 ps=load('paths');assert len(ps)==200 and len(rows)==50
 assert all(p['completed_cycles']==24 and [m['month'] for m in p['months']]==list(range(1,25)) for p in ps)
 ix={(p['household'],p['condition']):values(p) for p in ps}
 assert len(ix)==200 and {h for h,c in ix}==set(rows)
 scales={'real_consumption':240000,'financial_assets_end':10000,'net_deposit_transfer':10000,'net_etf_purchase':10000}
 groups={'all':list(rows)}
 for band in ['high','below_cutoff','missing_score']:
  groups['representative_'+band]=[h for h,r in rows.items() if r['representative_band']==band]
 for band in ['high','lower','crossing','missing']:
  groups['robust_'+band]=[h for h,r in rows.items() if r['robust_band']==band]
 for band in ['high','below_cutoff']:
  for field in ['no_income','deposit_under3','no_income_and_under3']:
   for flag in [True,False]: groups[f'{band}_{field}_{flag}']=[h for h,r in rows.items() if r['representative_band']==band and r[field]==flag]
 result={}
 for name,ids in groups.items():
  if not ids: continue
  pairs={}
  for a,b in combinations(['B','C','D0','D1'],2):
   pairs[b+'-'+a]={k:stats([(ix[h,b][k]-ix[h,a][k])/s for h in ids]) for k,s in scales.items()}
  result[name]=dict(n=len(ids),conditions={c:{k:stats([ix[h,c][k]/s for h in ids]) for k,s in scales.items()} for c in ['B','C','D0','D1']},pairs=pairs)
 ref=load('reference')['results']['full50']['pairs']
 for pair in result['all']['pairs']:
  for k,s in scales.items(): assert abs(result['all']['pairs'][pair][k]['mean']-ref[pair][k]['mean']/s)<1e-7
 assert all(digest(p)==hashes[k] for k,p in sources.items())
 out=R/'outputs/phase2_main50_kdi_outcomes_20261210';out.mkdir(exist_ok=True)
 report=dict(paid_calls=0,source_unchanged=True,source_paths={k:str(p) for k,p in sources.items()},source_sha256=hashes,units={'real_consumption':'2023 price, 24 month sum / 24 / 10000 KRW','financial_assets_end':'month24 nominal 10000 KRW; cash+deposit+ETF; excludes CBDC, debts, arrears','net_deposit_transfer':'24 month nominal deposit in minus out /10000 KRW; includes automatic withdrawals','net_etf_purchase':'24 month nominal buys minus sells /10000 KRW'},limitations=['Posthoc descriptive groups, one LLM run, no exposure causal effect or national generalization','Exposure representative mapping uncertain; robust groups separately reported','Resource thresholds fixed before outcomes; under3 based on historical12-item consumption, not survival time','Groups overlap; small groups case descriptions only'],groups=result)
 (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
 for name,r in result.items():
  print(name,r['n'],' | '.join(f"{pair} consumption {r['pairs'][pair]['real_consumption']['mean']:.2f} median {r['pairs'][pair]['real_consumption']['median']:.2f} positive {r['pairs'][pair]['real_consumption']['positive']} assets {r['pairs'][pair]['financial_assets_end']['mean']:.2f}" for pair in ['C-B','D1-C','D1-D0']))
if __name__=='__main__': main()
