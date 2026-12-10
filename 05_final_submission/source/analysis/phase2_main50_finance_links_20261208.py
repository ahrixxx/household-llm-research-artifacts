"""Read-only comparison of cash spending, financial flows, assets and arrears."""
from pathlib import Path
import json,hashlib,statistics
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'outputs/phase2_main50_v53_live/completion_analysis_20261205'
paths=json.loads((BASE/'paths_private.json').read_text());pairs=json.loads((BASE/'pairs_private.json').read_text())
summary={}
for c in ['B','C','D0','D1']:
 ps=[p for p in paths if p['condition']==c]
 assert len(ps)==50 and all(len(p['months'])==24 for p in ps)
 ever=[p['household'] for p in ps if any(m['arrears_end']>0 for m in p['months'])]
 cleared=[p['household'] for p in ps if p['household'] in ever and p['months'][-1]['arrears_end']==0]
 summary[c]=dict(deposit_in_households=sum(any(m['deposit_in']>0 for m in p['months']) for p in ps),buy_households=sum(any(m['buy']>0 for m in p['months']) for p in ps),ever_arrears=ever,arrears_cleared_at_end=cleared,mean_assets=statistics.mean(p['months'][-1]['financial_assets_end'] for p in ps))
fields=['cash_consumption','deposit_in','deposit_out','cash_end','deposit_end','etf_end','financial_assets_end','arrears_end']
comparisons={p['comparison']:{k:p['difference_statistics'][k] for k in fields} for p in pairs}
no_arrears={}
for c in ['D0','D1']:
 no_arrears[c]=[p['household'] for p in paths if p['condition']==c and p['months'][-1]['arrears_end']==0 and next(q for q in paths if q['household']==p['household'] and q['condition']=='B')['months'][-1]['arrears_end']>0]
out=ROOT/'outputs/phase2_main50_finance_links_20261208';out.mkdir(exist_ok=True)
(out/'audit_private.json').write_text(json.dumps(dict(summary=summary,comparisons=comparisons,B_arrears_but_D_none=no_arrears,source_hashes={n:hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in ['paths_private.json','pairs_private.json']},paid_calls=0,causal_cash_allocation_identified=False),ensure_ascii=False,indent=2))
print('PASS: 200 complete paths; descriptive pair comparisons saved; no paid calls')
