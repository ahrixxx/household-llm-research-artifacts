"""Resolve documented authorization-derived retry keys; no calls or live changes."""
import json,hashlib,collections,statistics
from pathlib import Path
from phase2_main50_retry_reconcile_20261208 import digest,R,L,O

def main():
 rows=json.loads((O/'rows_private.json').read_text());index={x['key']:x for x in rows}; evidence=[]; hashes={}
 def read(p):
  b=p.read_bytes();hashes[str(p.relative_to(R))]=hashlib.sha256(b).hexdigest();return json.loads(b)
 for row in rows:
  for link in list(row['links']):
   if not link['id'].endswith('_user_retry1'):continue
   p=R/link['path'];req=read(p)
   cfg=read(L/'records_prompt_v53_full_memory'/p.parent.parent.name/'config/run.json')
   auth=cfg['data']['model']['execution_authorization_sha256']
   changed=digest(dict(original_authorization=auth,original_provider_key=row['key'],user_retry=1))
   key=digest(dict(namespace=cfg['namespace'],request=req['data'],authorization=changed))
   if key not in index:continue
   a=read(next((L/'provider_journal').glob('*/request/'+key+'.json')))
   b=read(next((L/'provider_journal').glob('*/request/'+row['key']+'.json')))
   assert a['data']['messages']==b['data']['messages'] and a['namespace']==b['namespace']
   row['links'].remove(link); new=dict(link,identity='documented_authorization_retry1',kind='separately_named_retry')
   index[key]['links'].append(new);evidence.append(dict(original=row['key'],retry=key,request=link['path'],messages_identical=True))
 collision_validation=read(L/'isolated_retry17_dispatchfix_20261202/validation.json')
 assert collision_validation['collision_before_dispatch'] and collision_validation['distinct_retry_identity']
 excluded_aliases=[]
 for row in rows:
  if (row['household'],row['condition'],row['month'])==('main017','D1',6):
   for link in list(row['links']):
    if link['origin']=='epoch' and link['id']=='m006_p000_user_retry1':
     response=read(next((L/'provider_journal').glob('*/response/'+row['key']+'.json')))['data']
     assert response['finish_reason']=='length' and response['output_tokens']==32768
     row['links'].remove(link);excluded_aliases.append(link)
 assert len(excluded_aliases)==1
 (O/'non_dispatch_alias_private.json').write_text(json.dumps(excluded_aliases,indent=2))
 for row in rows:
  row['kinds']=sorted(set(x['kind'] for x in row['links']));row['stages']=sorted(set(x['stage'] for x in row['links']))
 by={}
 for c in ['B','C','D0','D1']:
  rr=[x for x in rows if x['condition']==c];hh=collections.Counter(x['household'] for x in rr);assert len(hh)==50
  by[c]=dict(requests=len(rr),responses=sum(x['has_response'] for x in rr),unknown=sum(not x['has_response'] for x in rr),scheduled_stages=2800,additional_requests=len(rr)-2800,additional_per_path_range=[min(hh.values())-56,max(hh.values())-56],households_with_extra_requests=sum(n>56 for n in hh.values()),kinds=dict(collections.Counter(x['kinds'][0] if len(x['kinds'])==1 else 'unresolved' for x in rr)),stages=dict(collections.Counter(x['stages'][0] if len(x['stages'])==1 else 'unresolved' for x in rr)))
 result=dict(provider_requests=len(rows),provider_responses=sum(x['has_response'] for x in rows),unmatched=sum(not x['links'] for x in rows),ambiguous_kinds=sum(len(x['kinds'])>1 for x in rows),identity_resolved_unique=len({x['retry'] for x in evidence}),by_condition=by,paid_calls=0)
 assert result['unmatched']==0 and result['ambiguous_kinds']==0
 assert all(v['kinds']['base']==2800 for v in by.values())
 assert all(hashlib.sha256((R/p).read_bytes()).hexdigest()==h for p,h in hashes.items());result['checked_source_hashes_unchanged']=True
 (O/'identity_evidence_private.json').write_text(json.dumps(evidence,indent=2));(O/'reconciled_rows_private.json').write_text(json.dumps(rows,indent=2));(O/'reconciled_summary.json').write_text(json.dumps(result,indent=2));(O/'identity_hashes_private.json').write_text(json.dumps(hashes,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
