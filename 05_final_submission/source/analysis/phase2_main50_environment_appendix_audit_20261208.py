"""Read-only saved-contract audit; no model calls, no household details emitted."""
import json, hashlib
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
R=Path(__file__).resolve().parents[1]
def read(p): return json.loads((R/p).read_text())
def lines(p): return [json.loads(x) for x in (R/p).read_text().splitlines()]
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 files=sorted((R/'outputs/phase2_main50_v53_live/records_prompt_v53_full_memory').glob('*/config/run.json'))
 before={str(p.relative_to(R)):sha(p) for p in files}
 policies={x['record_id']:x for x in lines('outputs/phase2_policy700_frozen_20261112/policy_private.jsonl')}
 hs={x['record_id']:x for x in lines('outputs/phase2_main700_frozen_20261112/roster_private.jsonl')}
 ins={(x['record_id'],x['month']):x for x in lines('outputs/phase2_pension700_member_inputs_20261117/monthly_insurance_private.jsonl')}
 groups={};checks=0
 for f in files:
  e=json.loads(f.read_text())['data']['environment'];rid=e['record_id'];c=e['condition'];h=hs[rid];p=policies[rid]
  assert c not in groups.setdefault(rid,{})
  groups[rid][c]=e
  amount=int((Decimal(h['adults']*1000000+h['minors']*500000)*Decimal('111.59')/Decimal('120.73')).quantize(Decimal(1),rounding=ROUND_HALF_UP))
  assert e['payment_schedule']==([0]*24 if c=='B' else [amount]*24)
  assert e['expiry_months']==([m+2 for m in range(1,25)] if c=='D1' else [None]*24)
  assert e['ui_schedule']==p['ui_schedule'] and not any(e['ui_schedule'][6:])
  assert e['priority_cap_schedule_krw']==p['priority_caps']
  assert e['payment_policy']==read('analysis/phase2_integrated_v24/payment_policy.json')
  assert e['etf_product']==read('analysis/phase2_integrated_v24/etf_product.json')
  assert e['shared_etf_information']['parameters']==read('outputs/phase2_etf_information_20261119/common_information.json')
  assert e['deposit_annual_rate']=='0.02'
  assert not e['mandatory_payment_policy']['forced_etf_sale'] and not e['mandatory_payment_policy']['new_borrowing']
  for m,row in enumerate(e['available_income_schedule'],1):
   i=ins[rid,m]; assert row['payroll_already_deducted_krw']==i['pension_payroll_krw']+i['health_payroll_krw']
   assert row['net_cash_income_krw']==row['net_household_income_krw']+row['cash_basic_income_krw']
  checks+=1
 assert len(files)==200 and len(groups)==50
 for g in groups.values():
  assert set(g)=={'B','C','D0','D1'}
  for k in ['household_input_sha256','market_sha256','ui_schedule','priority_cap_schedule_krw','debt_schedule_krw','rent_contract','mandatory_payment_policy','late_cost_policy']:
   assert all(g[c][k]==g['B'][k] for c in g)
 assert before=={str(p.relative_to(R)):sha(p) for p in files}
 result=dict(status='PASS',saved_contracts=checks,households=len(groups),months=24,ui_recipient_households=sum(any(g['B']['ui_schedule']) for g in groups.values()),debt_exception_households=sum(g['B']['debt_input_contract']['exception'] for g in groups.values()),source_configs_unchanged=True,paid_calls=0,scope='saved environment contracts, frozen schedules and common information; not a new full ledger replay',config_manifest_sha256=hashlib.sha256(json.dumps(before,sort_keys=True).encode()).hexdigest())
 out=R/'outputs/phase2_main50_environment_appendix_audit_20261208';out.mkdir(exist_ok=True)
 (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
