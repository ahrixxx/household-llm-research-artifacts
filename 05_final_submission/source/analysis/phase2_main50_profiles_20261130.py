"""Observed household profiles and explicit scenario assumptions, pseudonymous members."""
from pathlib import Path
import json,hashlib
R=Path(__file__).resolve().parents[1];O=R/'outputs/phase2_main50_inputs_20261130'
def read(p):return [json.loads(x)for x in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 paths=[R/'outputs/phase2_main700_frozen_20261112/roster_private.jsonl',R/'outputs/phase2_main50_frozen_20261130/roster_private.json',R/'outputs/phase2_insurance_routes745_20261111/routes_private.jsonl',R/'outputs/phase2_full778_dedup_20261111/roster_private.jsonl',R/'outputs/phase2_ui700_review_20261112/review_private.jsonl']
 hs={x['record_id']:x for x in read(paths[0])};routes={x['record_id']:x for x in read(paths[2])};meta={x['record_id']:x for x in read(paths[3])};ui={x['record_id']:x for x in read(paths[4])};rows=[]
 for sel in json.loads(paths[1].read_text()):
  rid=sel['record_id'];h=hs[rid];rr=routes[rid];m=meta[rid];members=[];target=None
  for i,z in enumerate(rr['members_private'],1):
   label=f'member{i:02d}';members.append(dict(member=label,age_2022=z['age_2022'],relationship_to_head_code=z['relationship_to_head_code'],is_jobloss_target=z['target']))
   if z['target']:target=label
  assert target and len(members)==h['adults']+h['minors']
  profile=dict(observed=dict(reference_year=2022,adults=h['adults'],minors=h['minors'],members=members,target_occupation=dict(group=m['occupation_group'],ksco7=m['ksco7']),target_income_share=m['income_share'],past_spending=h['past_spending'],before_loss_recurring_annual_krw=h['income']['before_loss_recurring_annual_krw'],target_labor_annual_krw=h['income']['target_labor_loss_krw'],assets=h['assets'],debt_monthly_payment_krw=h['debt_monthly_krw'],past_employment=dict(status='Employed at 2022 interview; uninterrupted employment for whole2022 not established',job_start_year=ui[rid]['current_personal']['0301'],job_start_month=ui[rid]['current_personal']['0302'])),scenario=dict(target_member=target,jobloss_start='2023-01',no_reemployment_months=24,horizon_months=24,employment_assumption='Observed job continues to scenario start then involuntary loss; no new labor income for target during24months',remaining_income_annual_krw=h['income']['after_loss_annual_krw'],income_basis='tax-net before pension and health; payroll deducted by engine',household_composition='Observed composition/adult-minor classification fixed; no births/deaths/aging changes',past_spending_role='Own2022 annual-recall monthly average, not last-month or required spending; employment exposure mixed/unverified',initial_assets='Observed deposits; investment pool mapped to ETF360750, integer units; not observed original portfolio',market='Only past closes supplied; future returns not known',insurance_ui='Research scenario premiums and UI amounts, not verified administrative awards',borrowing='No new loans or property sales',arrears='No forced liquidation; direct bills proportional after protected spending; arrears carried, no penalties',terminal='Observation ends at24, not lifetime or policy termination; no forced liquidation or expiry of not-yet-due CBDC'))
  rows.append(dict(record_id=rid,pilot_id=sel['sample_id'],profile=profile))
 assert len(rows)==50 and len({r['record_id'] for r in rows})==50
 O.mkdir(exist_ok=True);p=O/'profiles_private.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n'for x in rows));(O/'profile_manifest.json').write_text(json.dumps(dict(households=50,source_sha256={str(p.relative_to(R)):sha(p)for p in paths},payload_sha256=sha(p),paid_calls=0),indent=2)+'\n');print('50 observed/scenario profiles ready; member counts match')
if __name__=='__main__':main()
