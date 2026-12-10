"""Recheck literal citations against actual sent payload; preserve stored diagnostics."""
import json
from collections import Counter
from analyze_phase1a_final_three_20261026 import ROOT,OUT,LIVE,DEST,read,save,sha,ARMS
from korean_contract_v2 import resolve,equal

def main():
 rows=read(LIVE/'results.jsonl');report={}
 for arm in ARMS:
  path=OUT/f'{arm}_request_templates_private.jsonl'
  inputs={r['case_id']:json.loads(r['messages'][1]['content'])['가구입력'] for r in read(path)}
  counts=Counter();badpaths=Counter();factfields=Counter()
  for r in rows:
   if r['arm']!=arm or r['status']!='PARSED':continue
   counts['parsed_responses']+=1;p=r['parsed'];x=inputs[r['case_id']];bad=False
   for k,v in p['facts_match'].items():
    if not v:factfields[k]+=1
   for items in p['reported_judgments'].values():
    for item in items.values():
     refs=item.get('관측근거')
     if not isinstance(refs,list) or not refs:
      counts['missing_or_invalid_reference_lists']+=1;continue
     for ref in refs:
      counts['references']+=1
      try:ok=isinstance(ref,dict) and set(ref)=={'경로','값'} and equal(resolve(x,ref['경로']),ref['값'])
      except (KeyError,IndexError,TypeError,ValueError):ok=False
      if not ok:
       counts['strict_reference_mismatches']+=1;bad=True
       pathstr=ref.get('경로','') if isinstance(ref,dict) else ''
       badpaths['statistical_prediction' if '통계모형' in str(pathstr) else 'other']+=1
   counts['responses_with_strict_reference_mismatch']+=bad
  report[arm]={'counts':dict(counts),'mismatch_path_categories':dict(badpaths),'stored_strict_fact_mismatch_fields':dict(factfields),'request_templates_sha256':sha(path)}
 report['limits']=['Exact pointer/value matching against actual transmitted household input, including CatBoost addendum. Not semantic correctness.', 'Original runner diagnostics preserved; these used common household input without statistical prediction extension.', 'Scalar/list, object shape, rounding and pointer notation differences may cause mismatches. No manual semantic error rate inferred.']
 save(DEST/'reference_audit.json',report);save(ROOT/'docs/evidence/phase1a_final_reference_audit_2026_10_26.json',report)
 print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
