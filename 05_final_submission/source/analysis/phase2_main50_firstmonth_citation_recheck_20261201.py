from pathlib import Path
import json,collections
r=Path('outputs/phase2_main50_v53_live/records_prompt_v53_full_memory');counts=collections.Counter();exact=collections.Counter();evidence=[]
for d in r.iterdir():
 ns=json.loads((d/'config/run.json').read_text())['namespace'];name=ns['household']+'_'+ns['condition'];ex=json.loads((d/'execution/m001.json').read_text())['data'];k=ex['choice_id'].split('/')[1]
 files=list((d/'audit').glob(k+'*_citation_v42.json'));f=max(files,key=lambda p:p.stat().st_mtime)
 audit=json.loads(f.read_text())['data']
 for x in audit['rows']:counts[x['status']]+=1
 for f in (d/'audit').glob('*citation_v42.json'):
  a=json.loads(f.read_text())['data']
  for x in a['rows']:
   exact[x['status']]+=1
   if x['status']=='PATH_NOT_FOUND':
    claim=x['claim'];v=json.loads((d/(claim['source_id']+'.json')).read_text())['data'];path=claim['path'];candidate=None
    if path=='/income_krw':candidate='/observed/income_krw'
    elif path.endswith('/etf_price_krw'):candidate='/observed/etf_price_krw'
    elif path.endswith('/rent_claim_krw'):
     es=v.get('observed',{}).get('events',[]);ids=[i for i,e in enumerate(es)if 'rent_claim_krw'in e.get('facts',{})]
     if len(ids)==1:candidate=f'/observed/events/{ids[0]}/facts/rent_claim_krw'
    actual=v
    try:
     for part in candidate.strip('/').split('/'):actual=actual[int(part)]if isinstance(actual,list)else actual[part]
    except Exception:actual=None
    evidence.append(dict(path=name,audit=f.name,claim=claim,candidate=candidate,actual=actual,value_matches=actual==claim['value']))
print('FINAL_CHOICE',dict(counts));print('ALL_STAGE',dict(exact));print('RECHECK',len(evidence),sum(x['value_matches']for x in evidence));print([x for x in evidence if not x['value_matches']])
o=Path('outputs/phase2_main50_v53_live/first_month_analysis_20261201');(o/'citation_recheck.json').write_text(json.dumps(dict(final_choice_counts=counts,all_stage_counts=exact,path_recheck=evidence),ensure_ascii=False,indent=2))
