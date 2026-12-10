"""Offline reconciliation of provider requests to active and preserved engine requests."""
import json, hashlib, collections, re
from pathlib import Path
R=Path(__file__).resolve().parents[1]
L=R/'outputs/phase2_main50_v53_live'; O=R/'outputs/phase2_main50_retry_reconcile_20261208'
def digest(x): return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
def main():
 O.mkdir(exist_ok=True)
 hashes={}
 def read(p):
  b=p.read_bytes(); hashes[str(p.relative_to(R))]=hashlib.sha256(b).hexdigest(); return json.loads(b)
 journal={}
 for p in (L/'provider_journal').glob('*/request/*.json'):
  d=read(p); journal[p.stem]={k:d[k] for k in ['namespace','month']}
 responses={p.stem for p in (L/'provider_journal').glob('*/response/*.json')}
 configs={}; links=collections.defaultdict(list)
 for p in (L/'records_prompt_v53_full_memory').glob('*/config/run.json'):
  c=read(p);configs[p.parent.parent.name]=c
 def link(p,origin):
  c=configs.get(p.parent.parent.name)
  if not c:return
  d=read(p)
  if 'stage' not in d.get('data',{}):return
  key=digest(dict(namespace=c['namespace'],request=d['data'],authorization=c['data']['model']['execution_authorization_sha256']))
  if key in journal:
   stem=p.stem; base=re.match(r'^m\d+_(?:p\d+|a\d+|reflection)$',stem) is not None
   kind='base' if base else 'standard_schema_retry' if stem.endswith('_schema_retry1') else 'separately_named_retry'
   links[key].append(dict(path=str(p.relative_to(R)),id=stem,origin=origin,kind=kind,stage=d['data']['stage']))
 for i,p in enumerate((L/'records_prompt_v53_full_memory').glob('*/request/*.json')):
  link(p,'active')
  if i%2000==0:print('active',i,flush=True)
 active=set(links)
 for p in L.glob('*/epoch/**/request/*.json'):link(p,'epoch')
 # Preserved requests outside epoch may use other recovery folder names.
 missing=set(journal)-set(links)
 rows=[]
 for k,d in journal.items():
  ls=links.get(k,[]);kinds=sorted(set(x['kind'] for x in ls)); stages=sorted(set(x['stage'] for x in ls))
  rows.append(dict(key=k,household=d['namespace']['household'],condition=d['namespace']['condition'],month=d['month'],has_response=k in responses,kinds=kinds,stages=stages,links=ls))
 by={}
 for cond in ['B','C','D0','D1']:
  rr=[x for x in rows if x['condition']==cond]
  by[cond]=dict(requests=len(rr),responses=sum(x['has_response'] for x in rr),unknown=sum(not x['has_response'] for x in rr),kinds=dict(collections.Counter(x['kinds'][0] if len(x['kinds'])==1 else 'ambiguous_or_unmatched' for x in rr)),stages=dict(collections.Counter(x['stages'][0] if len(x['stages'])==1 else 'ambiguous_or_unmatched' for x in rr)))
 result=dict(provider_requests=len(journal),provider_responses=len(responses),active_unique=len(active),additional_epoch_matches=len(set(links)-active),unmatched=len(missing),ambiguous_kinds=sum(len(x['kinds'])>1 for x in rows),by_condition=by,paid_calls=0)
 (O/'rows_private.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
 assert all(hashlib.sha256((R/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
 result['source_hashes_unchanged']=True
 (O/'source_hashes_private.json').write_text(json.dumps(hashes,indent=2));(O/'summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
 print('AMBIGUOUS',[(x['condition'],x['household'],x['month'],[(l['id'],l['origin']) for l in x['links']]) for x in rows if len(x['kinds'])>1][:20])
 print('MISSING',[(x['condition'],x['household'],x['month']) for x in rows if not x['links']])
if __name__=='__main__':main()
