"""Read-only triage of stored diagnostics; not full semantic certification."""
import json,collections,hashlib
from pathlib import Path
R=Path(__file__).resolve().parents[1];L=R/'outputs/phase2_main50_v53_live';A=L/'completion_analysis_20261205';O=R/'outputs/phase2_main50_diagnostic_triage_20261208';O.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_text())
D=read(A/'diagnostics_private.json');roots={};hashes={};C=collections.Counter();rows=[];ref=[]
for f in (L/'records_prompt_v53_full_memory').glob('*/config/run.json'):
 j=read(f);roots[j['namespace']['household'],j['namespace']['condition']]=f.parent.parent
for x in D:
 tags=[];root=roots[x['household'],x['condition']];m=x['month'];ex=read(root/f'execution/m{m:03}.json')['data'];key=ex['choice_id'].split('/')[1];au=read(root/f'audit/{key}.json')['data'];state=read(root/f'state/m{m:03}_open.json')['data'];rent=state.get('rent_arrears_krw',0)
 for k,v in x['environment'].items():
  tag='environment_'+k
  if k=='arrears_open_krw' and v['expected']-v['answer']==rent:tag='arrears_rent_omitted_exact'
  tags.append(tag)
 for k,v in x['contract'].items():tags.append('beyond_horizon_null' if v['expected'] is None else 'contract_'+k)
 if x['cashflow']:tags.append('cashflow')
 if x['action_claim_errors']:tags.append('action_claim')
 if not x['choice_execution_match']:tags.append('execution_mismatch')
 for t in set(tags):C[t]+=1
 rows.append(dict(**x,tags=tags,opening_cash=state.get('cash_krw'),opening_deposit=state.get('deposit_krw'),opening_etf_units=state.get('etf_units'),rent_arrears=rent,consistency=au['consistency'] if x['action_claim_errors'] else None))
 for f in [root/f'execution/m{m:03}.json',root/f'audit/{key}.json',root/f'state/m{m:03}_open.json']:hashes[str(f.relative_to(R))]=hashlib.sha256(f.read_bytes()).hexdigest()
counts=collections.Counter();paths=set();recset=set()
for (h,c),root in roots.items():
 for f in (root/'audit').glob('*_reflection.json'):
  j=read(f);a=j['data']
  if 'claim_count' not in a:continue
  counts['records']+=1;counts['claims']+=a['claim_count'];counts['mismatches']+=a['mismatch_count']
  for row in a['details']:
   if row['status']=='MATCH':continue
   counts[row['status']]+=1;paths.add((h,c));recset.add((h,c,j['month']))
   ref.append(dict(household=h,condition=c,month=j['month'],**row))
  hashes[str(f.relative_to(R))]=hashlib.sha256(f.read_bytes()).hexdigest()
counts['affected_paths']=len(paths);counts['affected_reflections']=len(recset);counts['month24_mismatches']=sum(x['month']==24 for x in ref)
assert counts['mismatches']==154;assert all(hashlib.sha256((R/p).read_bytes()).hexdigest()==v for p,v in hashes.items())
summary=dict(diagnostic_rows=len(D),rows_month5to24=sum(x['month']>=5 for x in D),tags=dict(C),reflection=dict(counts),reflection_by_month=dict(collections.Counter(x['month'] for x in ref)),reflection_bad_paths=dict(collections.Counter(x['claim']['path'] for x in ref)),paid_calls=0,source_unchanged=True,full_semantic_approval=False)
for name,v in [('summary',summary),('diagnostics_private',rows),('reflection_mismatches_private',ref),('source_hashes_private',hashes)]: (O/(name+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
print('ACTION CLAIM DETAILS')
for x in rows:
 if x['action_claim_errors']:print(x['household'],x['condition'],x['month'],str(x['consistency']['explanation_action'])[:1800])
# Track exact erroneous claims in next planning input; transmission is not causal use.
trace=[]
def contains(node,target):
 if node==target:return True
 if isinstance(node,dict):return any(contains(v,target) for v in node.values())
 if isinstance(node,list):return any(contains(v,target) for v in node)
 return False
for x in ref:
 if x['status']!='FACT_MISMATCH':continue
 root=roots[x['household'],x['condition']];m=x['month'];f=root/f'request/m{m+1:03}_p000.json';req=read(f)['data']
 trace.append(dict(**x,next_plan_request=str(f.relative_to(R)),exact_bad_claim_in_next_input=contains(req,x['claim']),reflection_reference_present=f'm{m:03}_reflection' in json.dumps(req)))
(O/'fact_mismatch_transmission_private.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2));print('TRANSMISSION',[(x['household'],x['condition'],x['month'],x['exact_bad_claim_in_next_input']) for x in trace])
