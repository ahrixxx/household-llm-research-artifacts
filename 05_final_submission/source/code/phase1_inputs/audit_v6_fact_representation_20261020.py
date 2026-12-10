"""Posthoc representation audit; do not replace original exact-match scores."""
import json
from pathlib import Path
from collections import Counter
from household_decision_v2 import facts
ROOT=Path(__file__).resolve().parents[2];P=ROOT/'outputs/phase1_evaluation_v1/v6_b120_20261020'
def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def main():
 xs={r['case_id']:r['model_input'] for r in read(P/'inputs.jsonl')};rows=sum((read(P/d/'results.jsonl') for d in ['live','recovery1','recovery2']),[]);c=Counter();detail=[]
 for r in rows:
  x=xs[r['case_id']];e=facts(x);o=json.loads(r['provider']['response']['text'])['사실확인'];v=o['목표소득총액'];years=e['목표소득연도'];got=None
  if type(v) in [int,float] and len(years)==1:got=[v]
  elif isinstance(v,dict) and set(v)=={str(y) for y in years}:got=[v[str(y)] for y in years]
  elif isinstance(v,list) and all(type(z) in [int,float] for z in v):got=v
  elif isinstance(v,list) and all(isinstance(z,dict) for z in v):
   vals={z.get('reference_year',z.get('연도',z.get('평가연도'))):z.get('total_krw',z.get('총액')) for z in v}
   if set(vals)==set(years):got=[vals[y] for y in years]
  verdict='unresolved' if got is None else 'match' if got==e['목표소득총액'] else 'mismatch';c['income_'+verdict]+=1
  v=o['목표연도 가구상태 확인'];blocks=None
  if isinstance(v,list):blocks=v
  elif isinstance(v,dict):
   if '관측연도' in v:blocks=[v]
   elif set(v)=={str(y) for y in years}:blocks=[v[str(y)] for y in years]
   elif isinstance(v.get('연도별'),list):blocks=v['연도별']
  matched=False;resolved=False
  if blocks and all(isinstance(z,dict) for z in blocks):
   by={z.get('관측연도',z.get('평가연도')):z for z in blocks if type(z.get('관측연도',z.get('평가연도'))) is int}
   if set(by)==set(years):
    matched=True;resolved=True
    for exp in e['목표연도 가구상태 확인']:
     b=by[exp['관측연도']];core={k:b.get(k) for k in ['관측연도','가구원수','입주형태','주택종류','변화시점']};core['가구원번호']=b.get('가구원번호',b.get('가구원번호목록',b.get('가구원번호 목록')))
     if core!=exp:matched=False
  sv='unresolved' if not resolved else 'match' if matched else 'mismatch';c['state_core_'+sv]+=1
  detail.append({'case_id':r['case_id'],'repeat':r['repeat'],'income':verdict,'state_core':sv})
 report={'posthoc':True,'counts':dict(c),'scope':'Limited content comparison of target income totals and6target-state summary fields only; exact-match original retained. Unrecognized shape unresolved, not wrong or correct. No full factual accuracy claim.'}
 (P/'analysis/fact_representation_private.json').write_text(json.dumps(detail,ensure_ascii=False,indent=2)+'\n');(ROOT/'docs/evidence/v6_fact_representation_2026_10_20.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
