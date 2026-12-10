"""Read-only source trace for the first ID in feasible ETF/nonbuy/deposit subset."""
import json
from pathlib import Path
import phase2_main100_aggregate_20261130 as a
R=Path(__file__).resolve().parents[1];L=R/'outputs/phase2_main50_v53_live';O=R/'outputs/phase2_main50_etf_case01_20261208'
def main():
 opportunities=json.loads((R/'outputs/phase2_main50_etf_opportunity_20261208/rows_private.json').read_text())
 eligible=sorted({x['household'] for x in opportunities if x['condition']=='C' and x['label']=='FEASIBLE_WITH_OTHER_CHOICES_FIXED' and x['positive_deposit_selected']})
 assert eligible[0]=='main001'
 r=a.Reader(L,dict(household='main001',condition='C',repeat=0));rows=[];verified=[]
 def verify(kind,key,fields):
  record=r.get(kind,key);origin=r.get('audit',key+'_response_origin');source=origin['final_response_id'].split('/') if origin else ['response',key];raw=r.get(*source)['raw_text']
  # Strings may be escaped in raw JSON; compare their exact JSON string encoding.
  for f in fields:
   value=record[f]
   assert value in raw or json.dumps(value,ensure_ascii=False) in raw or json.dumps(value,ensure_ascii=True) in raw,(key,f)
  verified.append(dict(record=kind+'/'+key,response='/'.join(source),fields=fields))
  return record
 for m in range(1,25):
  ex=r.get('execution',f'm{m:03d}');pk=ex['plan_id'].split('/')[1];ck=ex['choice_id'].split('/')[1]
  p=verify('plan',pk,['reason']);c=verify('choice',ck,['asset_payment_reason'])
  row=dict(month=m,plan_reason=p['reason'],asset_reason=c['asset_payment_reason'],consumption=ex['calculation']['consumption_total_krw'],deposit_delta=ex['action']['deposit_delta_krw'],cash_end=ex['closing_state']['cash_krw'],deposit_end=ex['closing_state']['deposit_krw'],buy_units=ex['action']['buy_units'])
  if m%3==0:row['reflection']=verify('interpretation',f'm{m:03d}_reflection',['text'])
  rows.append(row)
 assert all(x['buy_units']==0 for x in rows) and r.verify_unchanged()
 O.mkdir(exist_ok=True);(O/'sources_private.json').write_text(json.dumps(dict(selection='Lowest anonymized ID among C ETF-feasible nonbuyers who deposited; not representative',rows=rows,verified_sources=verified,source_hashes=r.hashes,source_unchanged=True,paid_calls=0),ensure_ascii=False,indent=2))
 print('Verified',len(verified),'plan/choice/reflection records; source hashes unchanged; paid calls 0')
if __name__=='__main__':main()
