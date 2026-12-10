"""Family provenance only; no final consumption labels."""
from collections import Counter
import pandas as pd
from prepare_phase1a_final_candidate_20261024 import ROOT,OUT,read,save,lines,sha
from kr_consumption_validation_data import Groups,digest

def main():
 g=Groups();first={};nodes=set()
 for w in range(1,28):
  s=f'{w:02}';hp=ROOT/f'data/raw/klips_1_27차_stata/klips{s}h.dta';pp=ROOT/f'data/raw/klips_1_27차_stata/klips{s}p.dta'
  with pd.read_stata(hp,iterator=True) as rd:cols=[c for c in rd.variable_labels() if c.startswith('hhid') and c[4:].isdigit()]
  for r in pd.read_stata(hp,columns=cols,convert_categoricals=False).to_dict('records'):
   hid=r.get(f'hhid{s}')
   if pd.isna(hid) or hid<=0:continue
   n=f'{s}:{int(hid)}';g.root(n)
   if w==27:nodes.add(n)
   for c in cols:
    if pd.notna(r[c]) and r[c]>0:g.join(n,f'{c[4:]}:{int(r[c])}')
  for r in pd.read_stata(pp,columns=['pid',f'hhid{s}'],convert_categoricals=False).to_dict('records'):
   pid,hid=r['pid'],r[f'hhid{s}']
   if pd.notna(pid) and pid>0 and pd.notna(hid) and hid>0:
    n=f'{s}:{int(hid)}';g.join(n,first.setdefault(int(pid),n))
 fm={digest(n):g.root(n) for n in nodes}
 familyrows=read(OUT/'family_audit_private.jsonl');f={r['family'] for r in familyrows};ids={r['case_id'] for r in familyrows}
 membership_path=ROOT/'data/allocated/v17_snapshot_2026_10_08/current_record_membership.jsonl';membership=read(membership_path)
 phase2={fm[r['record_id']] for r in membership if r['role']=='phase2'}
 assert not f&phase2
 linkpath=ROOT/'outputs/phase1a_consumption12_cases_v1/private/linkage_and_quality.jsonl';links={r['case_id']:r for r in read(linkpath)}
 assert all(fm[links[r['case_id']]['record_id']]==r['family'] for r in familyrows)
 oldpath=ROOT/'outputs/phase1b_consumption12_cases_v3_training276/private/b_only_added_a_families.jsonl';old={r['family'] for r in read(oldpath)}
 historical={c for c in ids if links[c]['family'] in old};assert len(historical)==26
 bpath=ROOT/'outputs/phase1_evaluation_v1/v6_newcohort_baselines_20261020/split_private.jsonl';b=read(bpath);dev={r['family'] for r in b if r['role'] in ['query','query_family_other_event']}
 detail=[dict(**r,known_B_development_family=r['family'] in dev,historical_authorized_B_training_exception=r['case_id'] in historical) for r in familyrows]
 report={'candidate_households':1000,'full27_wave_family_audit':True,'phase2_reserved_families':len(phase2),'candidate_phase2_family_overlap':0,'known_current_B_development_overlap':sum(r['known_B_development_family'] for r in detail),'historical_authorized_B_training_exception':26,'intersection_of_two_flags':sum(r['known_B_development_family'] and r['historical_authorized_B_training_exception'] for r in detail),'proposed_reporting':'Keep all1000 original records. Consider999 without known B-development family overlap as confirmatory analysis and all1000 as sensitivity; one flagged case separately. This is proposed only, no exclusions or final allocation applied. Historical26 remain allowed task-specific exception with explicit disclosure.','limits':['No final A2023 consumption targets opened','B-development overlap is family-level exposure; not proof that exact A2023 label was seen','Known source audit, not a proof of absence of all historical exposure across arbitrary artifacts'],'sources':{str(p.relative_to(ROOT)):sha(p) for p in [membership_path,linkpath,oldpath,bpath]}}
 dest=OUT/'provenance';dest.mkdir(exist_ok=False);lines(dest/'exposure_flags_private.jsonl',detail);save(dest/'summary.json',report);save(ROOT/'docs/evidence/phase1a_final_provenance_2026_10_24.json',report);print(report)
if __name__=='__main__':main()
