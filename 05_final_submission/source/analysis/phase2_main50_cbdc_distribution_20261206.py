"""Read-only CBDC use/expiry distribution; no provider calls."""
import json, hashlib, statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json'
paths=json.loads(source.read_text()); rows=[]
for p in paths:
 if p['condition'] not in ['D0','D1']:continue
 ms=p['months']; grant=sum(m['cbdc_grant'] for m in ms);used=sum(m['cbdc_consumption'] for m in ms);expired=sum(m['cbdc_expired'] for m in ms);balance=ms[-1]['cbdc_end']
 assert grant==used+expired+balance
 rows.append(dict(household=p['household'],condition=p['condition'],grant=grant,used=used,expired=expired,balance=balance,use_rate=used/grant,expiry_rate=expired/grant,arrears=ms[-1]['arrears_end']))
summary={}
for c in ['D0','D1']:
 rs=[r for r in rows if r['condition']==c];g=sum(r['grant'] for r in rs)
 summary[c]={'n':len(rs),'aggregate_rates':{k:sum(r[k] for r in rs)/g for k in ['used','expired','balance']},'expired_households':sum(r['expired']>0 for r in rs),'use_ge90':sum(r['use_rate']>=.9 for r in rs),'use_lt50':sum(r['use_rate']<.5 for r in rs),'expiry_ge25':sum(r['expiry_rate']>=.25 for r in rs),'expiry_ge50':sum(r['expiry_rate']>=.5 for r in rs),'median_use_rate':statistics.median(r['use_rate'] for r in rs)}
pairs=[(r,next(s for s in rows if s['household']==r['household'] and s['condition']=='D0')) for r in rows if r['condition']=='D1']
comparison={k:sum((a['used']>b['used'] if k=='higher' else a['used']==b['used'] if k=='same' else a['used']<b['used']) for a,b in pairs) for k in ['higher','same','lower']}
out=ROOT/'outputs/phase2_main50_cbdc_distribution_20261206';out.mkdir(exist_ok=True)
(out/'audit_private.json').write_text(json.dumps(dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),rows=rows,summary=summary,comparison=comparison,paid_calls=0),ensure_ascii=False,indent=2))
print(json.dumps(dict(summary=summary,comparison=comparison),ensure_ascii=False))
