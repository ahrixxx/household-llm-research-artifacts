"""Offline source-verified text screening. Candidate labels require manual review."""
import json,re,collections
from pathlib import Path
import phase2_main100_aggregate_20261130 as a
R=Path(__file__).resolve().parents[1];L=R/'outputs/phase2_main50_v53_live';O=R/'outputs/phase2_main50_etf_reason_screen_20261208'
PAT={
 'future_funding':r'생활|의무|보험|부채|월세|현금흐름|현금흐름|현금 흐름|소득.*(?:종료|감소|급감)|실업급여.*종료|UI.*종료|유동성|완충|부족',
 'risk':r'손실|위험|변동|불확실',
 'deposit_features':r'(?:예금[^。\n]{0,180}(?:2%|2％|자유인출|자유 인출|이자|확정|안정)|(?:2%|자유인출|자유 인출)[^。\n]{0,100}예금)'}
def segments(text):
 return [s.strip() for s in re.split(r'(?<=[다요])\.\s*|\n|(?=\[(?:단기 대비|그 이후 자금|보유 선택)\])',text) if s.strip()]
def main():
 opp=json.loads((R/'outputs/phase2_main50_etf_opportunity_20261208/rows_private.json').read_text());oi={(x['household'],x['condition'],x['month']):x for x in opp};rows=[];hashes={};failed=[];count=0
 for h in sorted({x['household'] for x in opp}):
  for c in a.CONDITIONS:
   r=a.Reader(L,dict(household=h,condition=c,repeat=0))
   def get_verified(kind,key,fields):
    nonlocal count
    d=r.get(kind,key);origin=r.get('audit',key+'_response_origin');source=origin['final_response_id'].split('/') if origin else ['response',key];response=r.get(*source)
    if response is None or not all(d[f] in response['raw_text'] or json.dumps(d[f],ensure_ascii=False) in response['raw_text'] or json.dumps(d[f],ensure_ascii=True) in response['raw_text'] for f in fields):
     matches=[]
     for rk in r.keys('response'):
      if not rk.startswith(key):continue
      candidate=r.get('response',rk);rt=candidate['raw_text']
      if all(d[f] in rt or json.dumps(d[f],ensure_ascii=False) in rt or json.dumps(d[f],ensure_ascii=True) in rt for f in fields):matches.append((rk,candidate))
     assert len(matches)>=1,(h,c,kind,key,len(matches))
     source=['response','|'.join(k for k,_ in matches)];response=matches[0][1]
    raw=response['raw_text'];count+=1
    for f in fields:
     v=d[f]
     if not(v in raw or json.dumps(v,ensure_ascii=False) in raw or json.dumps(v,ensure_ascii=True) in raw):failed.append([h,c,kind,key,f])
    return d,'/'.join(source)
   for m in range(1,25):
    ex=r.get('execution',f'm{m:03d}');p,ps=get_verified('plan',ex['plan_id'].split('/')[1],['reason']);ch,cs=get_verified('choice',ex['choice_id'].split('/')[1],['asset_payment_reason'])
    op=oi[h,c,m];eligible=op['label']=='FEASIBLE_WITH_OTHER_CHOICES_FIXED' and op['positive_deposit_selected']
    ss=segments(ch['asset_payment_reason']);etfs=[s for s in ss if 'ETF' in s.upper()]
    candidates={k:[s for s in (etfs if k=='risk' else ss) if re.search(pat,s,re.I)] for k,pat in PAT.items()} if eligible else {}
    row=dict(household=h,condition=c,month=m,eligible=eligible,opportunity=op,plan_reason=p['reason'],asset_reason=ch['asset_payment_reason'],choice_explanation=ch['explanation']['text'],sources=[ps,cs],candidates=candidates,alternative_buy_units=p['alternative_action']['buy_units'],requested_deposit=ex['requested_action']['deposit_delta_krw'],cash_end=ex['closing_state']['cash_krw'],deposit_end=ex['closing_state']['deposit_krw'])
    if m%3==0:
     ref,rs=get_verified('interpretation',f'm{m:03d}_reflection',['text']);row['reflection']=ref;row['sources'].append(rs)
    rows.append(row)
   assert r.verify_unchanged();hashes.update(r.hashes)
 O.mkdir(exist_ok=True);(O/'texts_private.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));(O/'source_hashes_private.json').write_text(json.dumps(hashes,indent=2));(O/'validation.json').write_text(json.dumps(dict(rows=len(rows),verified_records=count,failed=failed,source_unchanged=True,paid_calls=0),indent=2));assert not failed,failed[:3]
 witnesses=[]
 for h in sorted({x['household'] for x in rows}):
  hs=[x for x in rows if x['household']==h and x['eligible']];d=dict(household=h,eligible_months=len(hs),conditions=dict(collections.Counter(x['condition'] for x in hs)),witnesses={})
  for k in PAT:
   hits=[(x,s) for x in sorted(hs,key=lambda x:(x['condition']!='C',x['month'],x['condition'])) for s in x['candidates'][k]]
   if hits:
    x,s=hits[0];d['witnesses'][k]=dict(condition=x['condition'],month=x['month'],text=s)
  witnesses.append(d)
 (O/'witnesses_private.json').write_text(json.dumps(witnesses,ensure_ascii=False,indent=2));print(json.dumps(dict(records=count,failures=len(failed),eligible=sum(x['eligible'] for x in rows),households=sum(x['eligible_months']>0 for x in witnesses),candidate_counts={k:sum(k in x['witnesses'] for x in witnesses) for k in PAT}),ensure_ascii=False))
if __name__=='__main__':main()
