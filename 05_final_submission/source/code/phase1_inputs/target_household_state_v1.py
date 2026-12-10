"""Target-year snapshots; no target expenditure/assets or inferred event dates."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
for p in [ROOT/'code',ROOT/'code/phase1_evaluation',ROOT/'code/phase1_rag_llm']:sys.path.insert(0,str(p))
from build_phase1b_cases_v1 import household_state
from education_inputs_v1_20261017 import education
from coupon_inputs import integer
from korean_household_v2 import korean_view

def snapshot(row, wave, people, mapping, maps, reference):
 """mapping is a private per-case PID→stable member number dictionary."""
 state,_,audit=household_state(row,wave,people,None,maps,reference['occupations']['7'])
 del state['assets']  # These fields were never read from Stata.
 s=f'{wave:02}';private_links=[]
 for member,link in zip(state['members'],audit['member_links']):
  pid=link['pid']
  if pid not in mapping:mapping[pid]=max(mapping.values(),default=0)+1
  member['member_index']=mapping[pid]
  slot=next(i for i in range(1,16) if integer(row.get(f'h{s}{220+i:04d}'),1)==pid)
  e=education(*(row.get(f'h{s}{base+slot:04d}') for base in [660,680,700]),wave+1997)
  e['observation_timing']='목표연도 가구 조사에서 보고된 상태; 정확한 상태 변화일은 미확인'
  e['interpretation']='조사 당시 학교급·이수 상태·보고 학년이다. 해당 상태가 연초부터 또는 연말까지 유지됐다고 확정하지 않는다.'
  member['education_at_interview']=e
  pr=people.get(pid,{})
  if integer(pr.get(f'hhid{s}'),1)!=integer(row.get(f'hhid{s}'),1):pr={}
  mo=integer(pr.get(f'p{s}9501'),1);day=integer(pr.get(f'p{s}9502'),1)
  import calendar
  validmo=mo if mo and mo<=12 else None
  validday=day if validmo and day and day<=calendar.monthrange(wave+1997,validmo)[1] else None
  member['고용상태 개인면접 시점']={'연도':wave+1997,'월':validmo,'일':validday,'주의':'개인 취업정보의 면접일이며 가구 교육정보의 조사일 또는 상태 변화일이 아님'}
  private_links.append({'member_index':mapping[pid],'pid':pid})
 return korean_view(state,reference),private_links

def differences(before,after):
 """Observed endpoint differences, not invented dated events."""
 changes=[];unknown=[]
 def add(path,a,b):
  def missing(v):return v is None or (isinstance(v,str) and ('미확인' in v or '확인 필요' in v))
  if missing(a) or missing(b):
   if a!=b:unknown.append({'항목':path,'기준값':a,'목표값':b,'판정':'관측 여부 차이; 실제 상태 변화로 확정하지 않음'})
  elif a!=b:changes.append({'항목':path,'기준값':a,'목표값':b,'변화시점':'미확인'})
 for k in ['reported_household_size','housing_tenure','housing_type']:add(k,before.get(k),after.get(k))
 a={m['member_index']:m for m in before['members']};z={m['member_index']:m for m in after['members']}
 for idx in sorted(set(a)&set(z)):
  for k in ['relationship_to_head','residence','employment_status','employment_type','employment_position','occupation']:
   add(f'가구원{idx}/{k}',a[idx].get(k),z[idx].get(k))
  for k in ['school_level','completion_status']:
   add(f'가구원{idx}/education/{k}',a[idx].get('education_at_interview',{}).get(k),z[idx].get('education_at_interview',{}).get(k))
  aa=a[idx].get('education_at_interview',{}).get('reported_grade',{}).get('value');zz=z[idx].get('education_at_interview',{}).get('reported_grade',{}).get('value')
  add(f'가구원{idx}/education/reported_grade',aa,zz)
 return {'기준관측연도':before['interview_year'],'목표관측연도':after['interview_year'],'기준명부에만 있는 가구원번호':sorted(set(a)-set(z)),'목표명부에만 있는 가구원번호':sorted(set(z)-set(a)),'관측값 차이':changes,'확인 불가 차이':unknown,'주의':'기준과 목표 조사 시점의 차이이며 출생·사망·분가·진학 등 발생 사유나 날짜를 확정하지 않는다. 개인번호 연결로 동일인을 비교하며 가구원번호는 이 사례 안에서만 유효하다.'}

def features(block):
 """Typed raw feature sidecar. No fitted encoder, imputation, or outcome use."""
 state=block['관측상태'];members=state['members'];f={'state_year':state['interview_year'],'reported_size':state['reported_household_size'],'roster_size':len(members),'tenure':state['housing_tenure'],'housing_type':state['housing_type'],'household_link_changed':block['기준가구와 가구번호 변경'],'added_members':len(block['기준과의 관측 차이']['목표명부에만 있는 가구원번호']),'removed_members':len(block['기준과의 관측 차이']['기준명부에만 있는 가구원번호'])}
 for field in ['employment_status','employment_type','employment_position','occupation']:
  for label,n in Counter(str(m.get(field)) for m in members).items():f[field+'::'+label]=n
 for key in ['school_level','completion_status']:
  for label,n in Counter(str(m['education_at_interview'][key]) for m in members).items():f[key+'::'+label]=n
 f['members']=deepcopy(members)  # Full structured source retained for reproducible feature engineering.
 return f
