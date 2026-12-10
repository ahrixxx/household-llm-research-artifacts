"""Freeze user-approved999 primary/1000 sensitivity membership without reading labels."""
import json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'outputs/phase1_evaluation_v1/final_a1000_candidate_20261024'
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 dest=OUT/'approved_cohort_999_20261024';assert not dest.exists(),'Preserve frozen cohort'
 source=OUT/'provenance/exposure_flags_private.jsonl';schedule=OUT/'five_repeat_preparation/schedule_private.jsonl'
 rows=read(source);jobs=read(schedule);assert len(rows)==len({r['case_id'] for r in rows})==1000
 assigned=[r['case_id'] for r in rows];flagged=[r['case_id'] for r in rows if r['known_B_development_family']];eligible=[r['case_id'] for r in rows if not r['known_B_development_family']]
 assert len(flagged)==1 and len(eligible)==999
 legacy=[r['case_id'] for r in rows if r['historical_authorized_B_training_exception']];assert len(legacy)==26 and set(legacy)<=set(eligible)
 assert len(jobs)==len({(r['case_id'],r['arm'],r['repeat']) for r in jobs})==10000
 for c in assigned:assert {(r['arm'],r['repeat']) for r in jobs if r['case_id']==c}=={(arm,i) for arm in ['llm_v61','catboost_llm'] for i in range(5)}
 hashes={str(p.relative_to(ROOT)):sha(p) for p in [source,schedule,OUT/'inputs.jsonl',OUT/'catboost_predictions_private.jsonl',OUT/'llm_v61_request_templates_private.jsonl',OUT/'catboost_llm_request_templates_private.jsonl']}
 dest.mkdir();cohort={'assigned':assigned,'primary_eligible':eligible,'exposure_flagged':flagged,'historical_authorized_B_training_exception':legacy,'repeats':5,'arms':['llm_v61','catboost_llm'],'reason':'Known B-development family exposure, fixed before reading A target labels; not performance-based exclusion','source_sha256':hashes}
 save(dest/'cohort_private.json',cohort)
 report={'status':'COHORT_RULE_USER_CONFIRMED','assigned_cases':1000,'primary_eligible_cases':999,'known_B_development_flagged_cases':1,'all_assigned_sensitivity_cases':1000,'historical_B_training_exception_retained':26,'repeats_per_arm':5,'llm_arms':2,'planned_requests_unchanged':10000,'replacements':0,'raw_records_deleted':0,'final_targets_read':False,'api_calls':0,'launch_authorized':False,'scope':'Only cohort rule approved. Missing-response rules and inferential protocol retain their existing proposal status. Complete-five scorer reports realized denominators separately.','source_sha256':hashes,'cohort_sha256':sha(dest/'cohort_private.json')}
 save(dest/'manifest.json',report);save(ROOT/'docs/evidence/phase1a_approved_cohort_2026_10_24.json',report)
 assert all(sha(ROOT/p)==h for p,h in hashes.items())
 print(json.dumps({k:v for k,v in report.items() if 'sha256' not in k},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
