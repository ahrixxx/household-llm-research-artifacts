"""Input-only subgroup coverage; no resampling, target access or model calls."""
from pathlib import Path
from collections import Counter,defaultdict
import json
ROOT=Path(__file__).resolve().parents[2];SRC=ROOT/'outputs/phase1_inputs/phase1a_all_target_states_20261020'
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
def flags(row):
 a={m['member_index']:m for m in row['states']['2022']['members']};b={m['member_index']:m for m in row['states']['2023']['members']};out=set()
 college={'2년제 대학/전문대학','4년제 대학','대학원 석사','대학원 박사'}
 for k in a.keys()&b.keys():
  x,y=a[k],b[k];e,f=x['education_at_interview'],y['education_at_interview'];s,t=e['school_level'],f['school_level'];p,q=e['completion_status'],f['completion_status']
  if s=='미취학' and t=='초등학교' and q=='재학중':out.add('preschool_to_primary')
  if s=='초등학교' and p=='재학중' and t=='중학교' and q=='재학중':out.add('primary_to_middle')
  if s=='고등학교' and p=='재학중' and t in college and q=='재학중':out.add('highschool_to_college')
  if s in college and p=='재학중' and q=='졸업':out.add('college_enrolled_to_graduated')
  if p=='재학중' and q=='휴학중':out.add('enrolled_to_leave')
  if p=='휴학중' and q=='재학중':out.add('leave_to_enrolled')
  if x['employment_status']=='취업자' and y['employment_status']=='미취업자':out.add('employed_to_nonemployed')
  if x['employment_status']=='미취업자' and y['employment_status']=='취업자':out.add('nonemployed_to_employed')
 if 'education_school_or_status' in row['change_flags'] and any(k in row['classifications']['2023']['education_stages'] for k in ['초등 재학','중고등 재학','대학 이상 재학']):out.add('education_change_and_current_student')
 return out
report={'scope':'Observed endpoint transitions among matched members; household/case counts, flags overlap. Not dated events.','by_role':{}}
for role in ['training','development','evaluation']:
 rows=read(SRC/role/'state_linkage_private.jsonl');counts=Counter();fam=defaultdict(set)
 for r in rows:
  for k in flags(r):counts[k]+=1;fam[k].add(r['family'])
 report['by_role'][role]={'records':len(rows),'transitions':{k:{'cases':counts[k],'families':len(fam[k])} for k in sorted(counts)}}
report['limitations']=['No power analysis; small cells imply uncertain subgroup estimates, not invalid overall evaluation.','No allocation changes or new final-test designation. Training relocation requires family-level exclusions and refits.','Existing B/phase2 family boundaries and historical data exposure need review before selecting additions.']
(ROOT/'docs/evidence/phase1a_stratum_coverage_2026_10_20.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps(report,ensure_ascii=False,indent=2))
