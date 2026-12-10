"""Read-only source extracts and accounting for four KDI high-exposure negative pairs."""
import json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def main():
 base=R/'outputs/phase2_main50_v53_live/completion_analysis_20261205'
 paths={k:base/(k+'_private.json') for k in ['paths','texts']}
 paths.update(roster=R/'outputs/phase2_main50_frozen_20261130/roster_private.json',households=R/'outputs/phase2_main700_frozen_20261112/roster_private.jsonl',strata=R/'outputs/phase2_kdi590_vulnerability_20261210/rows_private.json')
 sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
 hashes={k:sha(p) for k,p in paths.items()}
 load=lambda k:json.loads(paths[k].read_text())
 ps={(p['household'],p['condition']):p for p in load('paths')};tx=load('texts')
 hs={r['record_id']:r for r in map(json.loads,paths['households'].read_text().splitlines())}
 strata={r['record_id']:r for r in load('strata')};out=[]
 notes={'main005':'Initial housing choice differs; later cash-only communication/transport cuts as deposits depleted. D1 cannot fund direct insurance. No proof all initial category choices were necessary.', 'main016':'Same initial consumption; UI ends month7, progressive cash-only cuts, deposit zero month21 and arrears. Representative exposure mapping crosses threshold under alternatives.', 'main018':'Initial D1 projection wrongly compares total consumption including CBDC to cash income; month7 projection correctly shows small cash surplus, consumption maintained. Larger food-only spending alternative does not exhaust reasonable alternatives; initial-plan influence unresolved.', 'main038':'D1 fully spends grant, reduces education/food and saves more cash from first month; no expiry explanation. Prior numeric reflection diagnostic applies; initial-plan versus policy effect unresolved.'}
 for s in load('roster'):
  h=s['sample_id'];m=strata[s['record_id']]
  if m['representative_band']!='high':continue
  diff=(sum(x['real_consumption'] for x in ps[h,'D1']['months'])-sum(x['real_consumption'] for x in ps[h,'C']['months']))/240000
  if diff>=0:continue
  inc=hs[s['record_id']]['income']
  z=dict(household=h,real_monthly_difference_manwon=diff,preloss_monthly_before_payroll_insurance=inc['before_loss_recurring_annual_krw']/12,dependency=m['income_share'],initial_deposit=s['initial_liquid_krw'],after_loss_net_income=s['net_regular_monthly_krw'],robust_band=m['robust_band'],interpretation=notes[h],conditions={})
  for c in ['C','D1']:
   p=ps[h,c];ms=p['months'];z['conditions'][c]=dict(monthly_nominal_consumption=[x['consumption'] for x in ms],final_assets=ms[-1]['financial_assets_end'],final_arrears=ms[-1]['arrears_end'],expired=sum(x['cbdc_expired'] for x in ms),monthly_items=[x['consumption_items'] for x in ms])
  out.append(z)
 assert {x['household'] for x in out}==set(notes)
 assert all(sha(p)==hashes[k] for k,p in paths.items())
 dest=R/'outputs/phase2_kdi_negative4_audit_20261210';dest.mkdir(exist_ok=True)
 (dest/'summary.json').write_text(json.dumps(dict(paid_calls=0,source_unchanged=True,source_sha256=hashes,source_paths={k:str(v) for k,v in paths.items()},scope='Plans at months1/7/24 and monthly execution; not exhaustive semantic audit of every response',households=out),ensure_ascii=False,indent=2))
 (dest/'excerpts_private.json').write_text(json.dumps([t for t in tx if t['path'] in {h+'_'+c for h in notes for c in ['C','D1']} and t['month'] in [1,7,24]],ensure_ascii=False,indent=2))
 print('PASS: four negative pairs, eight complete paths, original hashes unchanged, paid calls 0')
if __name__=='__main__':main()
