"""Input-only family-disjoint education diagnostic augmentation; no API or targets."""
import sys,json,hashlib
from pathlib import Path
from collections import Counter,defaultdict
import pandas as pd
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'code'))
from kr_consumption_validation_data import Groups,digest
SRC=ROOT/'outputs/phase1_inputs/phase1a_all_target_states_20261020'
OUT=ROOT/'outputs/phase1_inputs/phase1a_education_development_augmented_20261020'
SEED='a-education-coverage-20261020';MINIMUM=10
TYPES=['primary_entry','middle_entry','highschool_entry','college_entry','college_graduation','school_graduation','enrolled_to_leave','leave_to_enrolled','enrolled_to_dropout','other_enrollment_entry','within_school_grade_progression']
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def lines(p,rs):p.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rs))
def types(r):
 a={m['member_index']:m for m in r['states']['2022']['members']};b={m['member_index']:m for m in r['states']['2023']['members']};out=set();college={'2년제 대학/전문대학','4년제 대학','대학원 석사','대학원 박사'}
 for i in a.keys()&b.keys():
  e,f=a[i]['education_at_interview'],b[i]['education_at_interview'];s,t=e['school_level'],f['school_level'];p,q=e['completion_status'],f['completion_status']
  if '미확인' in str((s,t,p,q)):continue
  entry=None
  if q=='재학중' and s!=t:
   if s=='미취학' and t=='초등학교':entry='primary_entry'
   elif s=='초등학교' and t=='중학교':entry='middle_entry'
   elif s=='중학교' and t=='고등학교':entry='highschool_entry'
   elif s=='고등학교' and t in college:entry='college_entry'
  if entry:out.add(entry)
  if s in college and p=='재학중' and q=='졸업':out.add('college_graduation')
  if s in ['초등학교','중학교','고등학교'] and p=='재학중' and q=='졸업':out.add('school_graduation')
  if p=='재학중' and q=='휴학중':out.add('enrolled_to_leave')
  if p=='휴학중' and q=='재학중':out.add('leave_to_enrolled')
  if p=='재학중' and q=='중퇴':out.add('enrolled_to_dropout')
  if q=='재학중' and p in ['졸업','수료','중퇴'] and not entry:out.add('other_enrollment_entry')
  g,h=e['reported_grade']['value'],f['reported_grade']['value']
  if s==t and p==q=='재학중' and g is not None and h is not None and h>g:out.add('within_school_grade_progression')
 return out

def main():
 if OUT.exists():raise FileExistsError('Preserve frozen output')
 old=ROOT/'outputs/phase1a_consumption12_cases_v1';links={r['case_id']:r for r in read(old/'private/linkage_and_quality.jsonl')}
 # All-wave person moves and historical household references unify family boundaries.
 groups=Groups();first={};nodes=set()
 for w in range(1,28):
  s=f'{w:02}';hp=ROOT/f'data/raw/klips_1_27차_stata/klips{s}h.dta';pp=ROOT/f'data/raw/klips_1_27차_stata/klips{s}p.dta'
  with pd.read_stata(hp,iterator=True) as rd:cols=[c for c in rd.variable_labels() if c.startswith('hhid') and c[4:].isdigit()]
  for r in pd.read_stata(hp,columns=cols,convert_categoricals=False).to_dict('records'):
   hid=r.get(f'hhid{s}')
   if pd.isna(hid) or hid<=0:continue
   n=f'{s}:{int(hid)}';groups.root(n)
   if w==27:nodes.add(n)
   for c in cols:
    if pd.notna(r[c]) and r[c]>0:groups.join(n,f'{c[4:]}:{int(r[c])}')
  for r in pd.read_stata(pp,columns=['pid',f'hhid{s}'],convert_categoricals=False).to_dict('records'):
   pid,hid=r['pid'],r[f'hhid{s}']
   if pd.notna(pid) and pid>0 and pd.notna(hid) and hid>0:
    n=f'{s}:{int(hid)}';groups.join(n,first.setdefault(int(pid),n))
  if w%5==0:print('family wave',w,flush=True)
 ridfamily={digest(n):groups.root(n) for n in nodes}
 membership=read(ROOT/'data/allocated/v17_snapshot_2026_10_08/current_record_membership.jsonl')
 protected={ridfamily[r['record_id']] for r in membership if r['role']!='training'}
 broles=read(ROOT/'outputs/phase1_evaluation_v1/v6_newcohort_baselines_20261020/split_private.jsonl')
 bfamilies={r['family'] for r in broles};protected|=bfamilies
 for l in links.values():l['full_family']=ridfamily[l['record_id']]
 data={role:read(SRC/role/'state_linkage_private.jsonl') for role in ['training','development','evaluation']}
 for role in ['development','evaluation']:protected|={links[r['case_id']]['full_family'] for r in data[role]}
 counts=Counter(t for r in data['development'] for t in types(r))
 candidates=[r for r in data['training'] if types(r) and links[r['case_id']]['full_family'] not in protected]
 coverage={t:len({links[r['case_id']]['full_family'] for r in candidates if t in types(r)}) for t in TYPES}
 before=dict(counts);selected=[];chosen=set()
 while True:
  options=[r for r in candidates if links[r['case_id']]['full_family'] not in chosen]
  options.sort(key=lambda r:(-sum(counts[t]<MINIMUM for t in types(r)),hashlib.sha256((SEED+r['case_id']).encode()).hexdigest()))
  if not options or not any(counts[t]<MINIMUM for t in types(options[0])):break
  r=options[0];selected.append(r);chosen.add(links[r['case_id']]['full_family']);counts.update(types(r))
 chosenids={r['case_id'] for r in selected};excluded=[r for r in data['training'] if links[r['case_id']]['full_family'] in chosen]
 assert not chosen&protected and len(chosen)==len(selected)
 assert chosenids<=set(r['case_id'] for r in excluded)
 OUT.mkdir();lines(OUT/'selected_diagnostic_cases_private.jsonl',[{'case_id':r['case_id'],'family':links[r['case_id']]['full_family'],'types':sorted(types(r))} for r in selected]);lines(OUT/'training_family_exclusions_private.jsonl',[{'case_id':r['case_id'],'family':links[r['case_id']]['full_family']} for r in excluded])
 tr=read(SRC/'training/enriched_inputs.jsonl');dev=read(SRC/'development/enriched_inputs.jsonl');excludeids={r['case_id'] for r in excluded}
 lines(OUT/'development_original98_inputs.jsonl',dev);lines(OUT/'development_added_inputs.jsonl',[r for r in tr if r['case_id'] in chosenids]);lines(OUT/'development_combined_inputs.jsonl',dev+[r for r in tr if r['case_id'] in chosenids]);lines(OUT/'training_revised_inputs.jsonl',[r for r in tr if r['case_id'] not in excludeids])
 lines(OUT/'same_family_other_records_holdout_private.jsonl',[{'case_id':r['case_id']} for r in excluded if r['case_id'] not in chosenids])
 report={'status':'DEVELOPMENT_AUGMENTATION_PREPARED_NO_CALLS','minimum_per_type':MINIMUM,'minimum_is_diagnostic_coverage_not_power':True,'selection':'Input-only deterministic greedy coverage, one new case per all-wave family; no target reads','original_development':98,'added_families':len(chosen),'combined_development':98+len(chosen),'training_records_removed':len(excluded),'training_records_remaining':len(tr)-len(excluded),'before':{t:before.get(t,0) for t in TYPES},'after':{t:counts[t] for t in TYPES},'eligible_candidate_family_counts':coverage,'shortfalls':{t:MINIMUM-counts[t] for t in TYPES if counts[t]<MINIMUM},'boundary_checks':{'new_family_overlap_with_protected':len(chosen&protected),'new_family_overlap_with_current_B':len(chosen&bfamilies)},'llm_calls':0,'targets_read':False,'models_refit':False,'limitations':['Counts overlap by household. Observed endpoint changes, not exact dates.','Diagnostic additions are purposive, not representative; report separately from original98.','All existing model results preserved. New A fits must use revised family exclusions.','Input enrichment bundle, not final executable latest prompt/personal-earnings migration.','Full-pool family definition applied; all current B families conservatively excluded from new additions.']}
 save(OUT/'summary.json',report);save(ROOT/'docs/evidence/phase1a_education_development_augmented_2026_10_20.json',report)
 save(OUT/'manifest.json',{'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'files':{str(p.relative_to(OUT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.rglob('*') if p.is_file()}})
 print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
