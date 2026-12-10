"""Offline audit of all first four months; never edits live records or calls models."""
import json,re,collections
from pathlib import Path
import phase2_main100_aggregate_20261130 as a
LIVE=a.ROOT/'outputs/phase2_main50_v53_live';OUT=LIVE/'semantic_audit_20261202'
def main():
 OUT.mkdir(exist_ok=False);checks=[];claims=[];candidates=[];focus=[];readers=[];counts=collections.Counter();seen=set()
 for row,c,env in a.environments([r for r in a.roster() if r['batch']==1]):
  h=row['sample_id'];r=a.Reader(LIVE,dict(household=h,condition=c,repeat=0));readers.append(r)
  p=a.read_path(r,row,c,env);assert p['technical_error'] is None and p['completed_cycles']==4
  for m in range(1,5):
   ex=r.get('execution',f'm{m:03d}');k=ex['choice_id'].split('/')[1];choice=r.get('choice',k);audit=r.get('audit',k);pk=ex['plan_id'].split('/')[1];plan=r.get('plan',pk);opened=r.get('state',f'm{m:03d}_open')
   assert choice['action']==ex['requested_action'];counts['executions']+=1
   for stage,key in [('plan',pk),('choice',k),*([('reflection','m003_reflection')]if m==4 else [])]:
    if (h,c,stage,key)in seen:continue
    seen.add((h,c,stage,key));counts[stage]+=1
    au=r.get('audit',key);origin=r.get('audit',key+'_response_origin');rk=origin['final_response_id'].split('/')[1]if origin else key
    r.get('response',rk)
    ca=r.get('audit',rk+'_citation_v42');rows=ca['rows']if ca else ((au.get('factual_memory',au)if stage!='choice' else au['consistency']['factual_memory']).get('details',[]))
    for z in rows:
     counts[stage+':'+z['status']]+=1
     if z['status']!='MATCH':claims.append(dict(household=h,condition=c,month=m,stage=stage,key=key,detail=z))
   chk=dict(household=h,condition=c,month=m,ledger=True,choice_request=True,environment=audit['environment_understanding'],cashflow=audit['cashflow_arithmetic'],consistency=audit['consistency'],open_cash=opened['cash_krw'],open_deposit=opened['deposit_krw'],open_etf=opened['etf_units'],rent_arrears=opened['rent_arrears_krw'],other_arrears=opened['arrears_krw'],requested_rent=ex['requested_action']['housing_payment_krw'],settled_rent=ex['action']['housing_payment_krw'])
   checks.append(chk)
   for stage,txt in [('plan',plan['reason']),('choice',choice['explanation']['text']),('asset',choice['asset_payment_reason'])]:
    for sentence in re.split(r'(?<=[.!?])\s*|\n',txt):
     if 'CBDC' in sentence and any(w in sentence for w in ['미납','현금청구','현금 청구','현금성 의무'] ) and any(w in sentence for w in ['대비','보존','남기','여유']):candidates.append(dict(household=h,condition=c,month=m,stage=stage,text=sentence))
   if h in ['main020','main027','main041']:
    focus.append(dict(household=h,condition=c,month=m,plan=plan,choice=choice,calculation=ex['calculation'],requested=ex['requested_action'],executed=ex['action'],close=ex['closing_state'],reflection=r.get('interpretation','m003_reflection')if m==4 else None))
 assert all(r.verify_unchanged()for r in readers)
 summary=dict(counts=counts,source_unchanged=True,paid_calls=0,free_prose_exhaustively_certified=False,continuation_approval_written=False)
 for n,d in [('summary',summary),('all800_private',checks),('citation_diagnostics_private',claims),('prose_candidates_private',candidates),('focus48_private',focus),('hashes_private',{k:v for r in readers for k,v in r.hashes.items()})]:(OUT/(n+'.json')).write_text(json.dumps(d,ensure_ascii=False,indent=2))
 print(json.dumps(summary,ensure_ascii=False));print('candidates',len(candidates),'claims',len(claims))
if __name__=='__main__':main()
