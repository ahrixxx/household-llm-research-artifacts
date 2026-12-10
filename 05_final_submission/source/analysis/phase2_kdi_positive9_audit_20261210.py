"""Source-preserving targeted review of positive high-KDI D1-C consumption pairs."""
import json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def main():
 b=R/'outputs/phase2_main50_v53_live/completion_analysis_20261205'
 src={'paths':b/'paths_private.json','texts':b/'texts_private.json','roster':R/'outputs/phase2_main50_frozen_20261130/roster_private.json','strata':R/'outputs/phase2_kdi590_vulnerability_20261210/rows_private.json'}
 sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
 hashes={k:sha(p) for k,p in src.items()};load=lambda k:json.loads(src[k].read_text())
 ps={(p['household'],p['condition']):p for p in load('paths')};tx=load('texts');meta={r['record_id']:r for r in load('strata')}
 review={'main001':('initial_choice',[1]),'main004':('initial_choice',[1]),'main011':('explicit_expiry_increase',[1,14,16]),'main014':('initial_choice',[1]),'main019':('explicit_expiry_increase',[1,6,7]),'main024':('explicit_expiry_increase',[1,11]),'main028':('expiry_allocation_with_later_cap',[1,2,4,5]),'main039':('initial_choice',[1]),'main041':('explicit_expiry_increase_then_reversal',[1,3,4,5,7])}
 rows=[];ex=[]
 for s in load('roster'):
  h=s['sample_id'];m=meta[s['record_id']]
  if m['representative_band']!='high':continue
  a,d=ps[h,'C'],ps[h,'D1'];diff=(sum(x['real_consumption'] for x in d['months'])-sum(x['real_consumption'] for x in a['months']))/240000
  if diff<=0:continue
  category,months=review[h]
  rows.append(dict(household=h,classification=category,reviewed_months=months,real_consumption_monthly_difference_manwon=diff,financial_assets_end_difference_manwon=(d['months'][-1]['financial_assets_end']-a['months'][-1]['financial_assets_end'])/10000,expired_krw=sum(x['cbdc_expired'] for x in d['months']),robust_band=m['robust_band'],after_loss_regular_income=s['net_regular_monthly_krw'],initial_deposit=s['initial_liquid_krw'],monthly_consumption={c:[x['consumption'] for x in ps[h,c]['months']] for c in ['C','D1']}))
  ex.extend(t for t in tx if t['path']==h+'_D1' and t['month'] in months or t['path']==h+'_C' and t['month']==1)
 assert len(rows)==9 and {r['household'] for r in rows}==set(review)
 assert all(r['financial_assets_end_difference_manwon']<0 for r in rows)
 assert all(sha(p)==hashes[k] for k,p in src.items())
 out=R/'outputs/phase2_kdi_positive9_audit_20261210';out.mkdir(exist_ok=True)
 (out/'summary.json').write_text(json.dumps(dict(paid_calls=0,source_unchanged=True,source_paths={k:str(v) for k,v in src.items()},source_sha256=hashes,scope='Manual targeted review: both first plans and selected D1 change-month plans; all24 monthly consumption and end assets. Not every response semantically audited.',limitations=['Explanation is model self-report, not identified cause','Higher first consumption does not establish expiry-driven increase','Relative cash preservation within D1 does not imply higher assets than C','24/28 have nonzero expiration despite higher consumption;41 reverses earlier expansion','04/14/19 exposure assignment uncertain under alternative occupation matches','41 retains prior reflection numerical-diagnostic limitation'],households=rows),ensure_ascii=False,indent=2))
 (out/'excerpts_private.json').write_text(json.dumps(ex,ensure_ascii=False,indent=2))
 print('PASS 9 positive pairs; 18 complete paths; all9 D1 end assets below C; sources unchanged; paid calls0')
if __name__=='__main__':main()
