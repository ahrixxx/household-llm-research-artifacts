"""Read-only retry reconciliation and bounded submission file scan."""
import json,hashlib,collections,re
from pathlib import Path
R=Path(__file__).resolve().parents[1];L=R/'outputs/phase2_main50_v53_live';O=R/'outputs/phase2_main50_submission_audit_20261208';O.mkdir(exist_ok=True)
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
def main():
 counts=collections.Counter();by_stage=collections.Counter();unmatched=[];matched=set();suffixes=collections.Counter()
 journal={p.stem:p for p in (L/'provider_journal').glob('*/request/*.json')};responses={p.stem:p for p in (L/'provider_journal').glob('*/response/*.json')};failures={p.stem:p for p in (L/'provider_journal').glob('*/failure/*.json')}
 for folder in (L/'records_prompt_v53_full_memory').iterdir():
  cfg=folder/'config/run.json'
  if not cfg.exists():continue
  c=json.loads(cfg.read_text());auth=c['data']['model']['execution_authorization_sha256'];ns=c['namespace']
  for p in (folder/'request').glob('*.json'):
   d=json.loads(p.read_text());key=digest(dict(namespace=ns,request=d['data'],authorization=auth));suffix=p.stem.split('_',2)[-1] if len(p.stem.split('_',2))>2 else 'base'
   kind='base' if suffix=='base' else ('standard_schema_retry' if suffix=='schema_retry1' else 'separately_named_retry')
   if key not in journal:unmatched.append(dict(household=ns['household'],condition=ns['condition'],request=p.stem));continue
   matched.add(key);counts[kind]+=1;suffixes[suffix]+=1;by_stage[d['data']['stage']]+=1
 unknown=set(journal)-set(responses);unknown_types=collections.Counter();finished_failure=collections.Counter()
 for key,p in failures.items():
  d=json.loads(p.read_text())['data'];label=str(d.get('http_status') or d.get('exception_type') or d.get('outcome','unspecified'))
  (unknown_types if key in unknown else finished_failure)[label]+=1
 budget=json.loads((L/'budget_cny.json').read_text());budgetstatuses=collections.Counter(budget['requests'][k]['status'] for k in unknown if k in budget['requests'])
 result=dict(provider_requests=len(journal),provider_responses=len(responses),provider_unknown=len(unknown),engine_matched=len(matched),unmatched_engine=len(unmatched),unmatched_provider=len(set(journal)-matched),categories=dict(counts),suffixes=dict(suffixes),stages=dict(by_stage),unknown_failure_types=dict(unknown_types),failure_with_response_types=dict(finished_failure),unknown_budget_statuses=dict(budgetstatuses),paid_calls=0)
 (O/'retry_summary.json').write_text(json.dumps(result,indent=2));(O/'unmatched_private.json').write_text(json.dumps(unmatched,indent=2));print(json.dumps(result,indent=2))
 inventory=json.loads((R/'outputs/phase2_main50_paper_figures_20261208/report_inventory.json').read_text())
 files=[R/p for p in inventory if p.endswith('.md')]; scan=[]
 patterns={'key_like':r'\bsk-[A-Za-z0-9_-]{20,}\b','email':r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}','local_user_path':r'/' + r'Users/[^/\s]+','source_record_id':r'\b[0-9a-f]{20}\b'}
 for p in files:
  text=p.read_text();hits={k:len(re.findall(v,text)) for k,v in patterns.items()};scan.append(dict(file=str(p.relative_to(R)),counts=hits,sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
 (O/'publication_scan.json').write_text(json.dumps(dict(scope='Inventory Markdown reports only; no guarantee of anonymization; PDFs checked separately',files=scan,private_data_not_packaged=True),indent=2))
 print('SCAN',json.dumps({k:sum(r['counts'][k] for r in scan) for k in patterns}))
if __name__=='__main__':main()
