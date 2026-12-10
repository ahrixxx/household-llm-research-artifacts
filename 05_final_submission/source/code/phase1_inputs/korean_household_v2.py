"""Korean input view; source records remain internal and immutable."""
from copy import deepcopy
from datetime import date,timedelta
import calendar,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ITEMS={'food':'식비','dining_out':'외식비','public_education':'공교육비','private_education':'사교육비','housing':'주거비','healthcare':'보건의료비','recreation':'교양오락비','durables':'내구재 구입비','communication':'통신비','clothing':'피복비','public_transport':'대중교통비','daily_necessities':'생필품 구입비'}
STATUS={'observed':'관측됨','unknown':'미확인','not_applicable':'해당 없음','derived_from_explicit_absence':'명시적으로 없다고 응답하여 0으로 기록','received':'수급','not_received_or_not_applied':'미수급 또는 미신청(두 상태 구분 불가)','reported_or_missing':'세부 값별로 관측 또는 결측','not_established_within_window':'관측 기간 안에서 종료 여부 미확인','observed_within_window':'관측 기간 안에서 확인','observed_reemployment':'퇴직 이후 다른 일자리 시작이 관측됨','no_later_start_observed_within_window':'관측 기간 내 후속 일자리 시작 기록 없음(계속 미취업이라는 뜻은 아님)','unresolved_job_dates_or_overlap':'일자리 날짜 또는 중첩 여부 미확정','observed_starts_with_date_uncertainty':'후속 일자리 시작은 관측됐으나 날짜 불확실성 있음','conflicting_reports':'응답 간 불일치','job_record_unavailable':'일자리 기록 미확인'}
def addmonths(d,n):
 y,m=divmod(d.year*12+d.month-1+n,12);return date(y,m+1,min(d.day,calendar.monthrange(y,m+1)[1]))
def months(a,z):
 if z<=a:return 0
 n=(z.year-a.year)*12+z.month-a.month;return n-int(addmonths(a,n)>z)
def enrich(source,reference):
 x=deepcopy(source)
 def labels(v):
  if isinstance(v,dict):
   if v.get('classification')=='KSCO' and v.get('code') is not None and not v.get('label'):
    lookup=reference['occupations'].get(str(v.get('revision')),{})
    v['label']=lookup.get(str(v['code'])) or lookup.get(str(int(v['code']))) if str(v['code']).isdigit() else lookup.get(str(v['code']))
   for a in list(v.values()):labels(a)
  elif isinstance(v,list):
   for a in v:labels(a)
 labels(x)
 shock=x.get('supplied_realized_jobloss_path')
 if shock:
  shock['termination_reason_label']=reference['reasons'].get(str(shock.get('termination_reason_code')),'미확인')
  y=x['event_year'];prior=next(q for q in x['past_observations'] if q['reference_year']==y-1)
  member=next(m for m in x['household_before_event']['members'] if m['member_index']==shock['person_member_index'])
  earnings=next((q['amount_krw'] for q in member['personal_earnings']['annual_after_tax_labor_income'] if q['reference_year']==y-1),None);total=prior['income']['total_krw']
  pct=earnings/total*100 if earnings is not None and total is not None and total>0 else None
  x['소득 기여도 요약']={'기준연도':y-1,'개인 연간 세후 근로소득(원)':earnings,'가구 연간 총소득(원)':total,'기여도(%)':pct,'계산식':'개인 연간 근로소득 ÷ 같은 연도 가구 총소득 × 100','확인 상태':'계산 불가' if pct is None else '정합성 검토 필요: 0~100% 범위 밖' if not 0<=pct<=100 else '입력값으로 계산','주의':'개인의 모든 일자리 소득 합계이며 종료한 일자리의 소득만을 뜻하지 않음. 이 비율만큼 가구소득이 실제 감소했다고 가정하지 않음.'}
  path=shock['employment_path'];end=shock['termination_date'];first=path.get('first_reemployment');reliable=path['status']=='observed_reemployment' and path.get('unresolved_episode_count',0)==0 and first and first.get('start')
  lo=date.fromisoformat(end['earliest'])+timedelta(days=1);hi=date.fromisoformat(end['latest'])+timedelta(days=1)
  out=[]
  for yr in x['target_years']:
   a,z=date(yr,1,1),date(yr+1,1,1);q={'평가연도':yr,'연도 내 퇴직 후 경과 일수 범위':{'최소':max(0,(z-max(hi,a)).days),'최대':max(0,(z-max(lo,a)).days)},'연도 내 관측 일자리 공백':None,'연속 미취업 확인':'이 입력만으로 확정할 수 없음'}
   if reliable:
    n=first['start'];left=max(hi,a);right=min(date.fromisoformat(n['earliest']),z);leftmax=max(lo,a);rightmax=min(date.fromisoformat(n['latest']),z)
    mn,mx=months(left,right),months(leftmax,rightmax)
    q['연도 내 관측 일자리 공백']={'최소 일수':max(0,(right-left).days),'최대 일수':max(0,(rightmax-leftmax).days),'최소 완결 달력개월':mn,'최대 완결 달력개월':mx,'6개월 기준':'충족' if mn>=6 else '미달' if mx<6 else '날짜 불확실성으로 판정 보류'}
   else:q['기간 미확정 이유']='후속 일자리 시작 미관측 또는 날짜·중첩 불확실. 연말까지 미취업했다고 채우지 않음.'
   out.append(q)
  x['평가연도 내 기간 요약']=out
 return x

def korean_view(source,reference):
 enriched=enrich(source,reference)
 def convert(v):
  if isinstance(v,dict):
   # All numeric survey category objects become their source labels.
   if 'code' in v and 'label' in v:
    return v.get('label') or '미확인(분류명 확인 필요)' if v.get('code') is not None else v.get('label') or '미확인'
   result={}
   for k,a in v.items():
    if k in ['termination_reason_code','termination_reason_code_system']:continue
    key=ITEMS.get(k, '퇴직 사유' if k=='termination_reason_label' else k)
    result[key]=STATUS.get(a,a) if isinstance(a,str) and k in ['status','detail_status','end_status'] else convert(a)
   return result
  if isinstance(v,list):return [convert(a) for a in v]
  return v
 return convert(enriched)

def decode_consumption_items(korean_items):
 """Exact one-to-one output boundary, no aliases or silent dropped items."""
 reverse={v:k for k,v in ITEMS.items()}
 if set(korean_items)!=set(reverse):raise ValueError('Expected all12 Korean consumption names exactly')
 return {reverse[k]:v for k,v in korean_items.items()}
