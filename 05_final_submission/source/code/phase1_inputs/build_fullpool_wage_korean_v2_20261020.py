"""All962 wage-exit candidate events. Offline serialization/contract checking only."""
import sys,json,hashlib,calendar
from pathlib import Path
from collections import Counter,defaultdict
from datetime import date,timedelta
from copy import deepcopy
import pandas as pd
ROOT=Path(__file__).resolve().parents[2]
for p in [ROOT/'code',ROOT/'code/phase1_rag_llm',ROOT/'code/phase1_evaluation']:sys.path.insert(0,str(p))
from korean_household_v2 import korean_view,ITEMS,addmonths,months
from korean_contract_v2 import messages,facts,parse,synthetic
from build_phase1b_cases_v1 import household_state,consumption,date_payload,ui_payload,JOB_FIELDS
from build_phase1_member_earnings_v2 import annual,monthly
from audit_jobloss_inputs_v1 import historical_income
from audit_five_year_jobloss_v1 import bounds
from education_inputs_v1_20261017 import education
from coupon_inputs import integer
from build_phase1a_cases_v1 import ITEMS as SOURCE_ITEMS
OUT=ROOT/'outputs/phase1_inputs/fullpool_wage_korean_v2_20261020';PUB=ROOT/'docs/evidence/fullpool_wage_korean_v2_inputs_2026_10_20.json';RAW=ROOT/'data/raw/klips_1_27차_stata'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def lines(p,x):p.write_text(''.join(json.dumps(v,ensure_ascii=False,allow_nan=False)+'\n' for v in x))
def main():
 if OUT.exists() or PUB.exists():raise FileExistsError('Immutable version')
 source=ROOT/'outputs/phase1_evaluation_v1/fullpool_calendar6_v2_20261020/selected_private.jsonl'
 selected=[r for r in read(source) if r['jobtype']==1];events=defaultdict(list)
 for r in selected:events[r['event_id']].append(r)
 assert len(selected)==1169 and len(events)==962 and len({r['family'] for r in selected})==857
 sources={str(source):sha(source)}
 refp=ROOT/'data/reference/klips_input_labels_20261020.json';ref=json.loads(refp.read_text());sources[str(refp)]=sha(refp)
 mp=ROOT/'data/reference/klips_profile_codes_2026_09_27.json';maps=json.loads(mp.read_text())['maps'];sources[str(mp)]=sha(mp)
 hh={};people={};labels={}
 for w in range(8,28):
  s=f'{w:02}';p=RAW/f'klips{s}h.dta'
  with pd.read_stata(p,iterator=True) as reader:lab=reader.variable_labels()
  labels[w]=lab
  nums=set(range(2101,2192))|{4001,4002,4003,4004,150,1406,1407,2561,2562,2563,2564}|{v[0] for v in SOURCE_ITEMS.values()}
  nums|={b+i for b in [220,260,360,380,420,660,680,700] for i in range(1,16)}
  cols=({f'hhid{s}',f'hwave{s}'}|{f'h{s}{v:04d}' for v in nums})&set(lab)
  df=pd.read_stata(p,columns=sorted(cols),convert_categoricals=False);df=df[df[f'hwave{s}']==1];assert df[f'hhid{s}'].is_unique
  hh[w]={int(r[f'hhid{s}']):r for r in df.to_dict('records')};sources[str(p)]=sha(p)
  p=RAW/f'klips{s}p.dta'
  with pd.read_stata(p,iterator=True) as reader:lab=reader.variable_labels()
  cols=['pid',f'hhid{s}']+[f'p{s}{v}' for v in ['0108','0201','0211','0314','0350','0351','0352','1641','1642','1701','1703','9501','9502']]
  df=pd.read_stata(p,columns=[c for c in cols if c in lab],convert_categoricals=False);assert df.pid.is_unique
  people[w]={int(r['pid']):r for r in df.to_dict('records')};sources[str(p)]=sha(p)
  if w%5==0:print('Loaded input wave',w,flush=True)
 p=RAW/'klips27w.dta';sources[str(p)]=sha(p)
 jobs=pd.read_stata(p,columns=['pid','jobseq','jobwave']+JOB_FIELDS,convert_categoricals=False).sort_values('jobwave')
 pids={r['pid'] for r in selected};jobs=jobs[jobs.pid.isin(pids)].copy()
 for c in JOB_FIELDS:jobs[c]=jobs[c].where(jobs[c]>=0 if c in ['j613','j614'] else jobs[c]>0)
 g=jobs.groupby(['pid','jobseq']);last=g[JOB_FIELDS].last();conf=g[JOB_FIELDS].nunique().gt(1).to_dict('index');history=defaultdict(list)
 for (pid,seq),r in last.iterrows():
  cf=[c for c in JOB_FIELDS if conf[(pid,seq)][c]];history[int(pid)].append({'jobseq':int(seq),'values':r.to_dict(),'conflicts':cf,'start':bounds(r,'start',cf),'end':bounds(r,'end',cf)})
 def hh_for(pid,w):
  pr=people.get(w,{}).get(pid);hid=integer(pr.get(f'hhid{w:02}'),1) if pr else None
  return hid,hh.get(w,{}).get(hid)
 def inc(hr,w):
  if hr is None:return {'reference_year':w+1996,'unit':'nominal_KRW_per_year','definition':'KLIPS_six_source_income_including_irregular_receipts','total_krw':None,'components_krw':{},'status':'unknown'}
  z=historical_income(hr,w,labels[w]);return {'reference_year':z['reference_year'],'unit':'nominal_KRW_per_year','definition':'KLIPS_six_source_income_including_irregular_receipts','total_krw':z['total_krw'],'components_krw':{k:a['value_krw'] for k,a in z['components'].items()}}
 machine=[];views=[];targets=[];requests=[];keys=[];private=[];quality=Counter();checks=0
 for eid,ers in sorted(events.items()):
  pid,seq,y=map(int,eid.split(':'));yrs=sorted(r['target_year'] for r in ers);cid=hashlib.sha256(('fullpool_wage_korean_v1:'+eid).encode()).hexdigest()[:24]
  sw=y-1998;shid,hr=hh_for(pid,sw);issues=[]
  if hr is not None:
   state,idx,audit=household_state(hr,sw,people[sw],pid,maps,ref['occupations']['7'])
  else:
   issues.append('prior_interview_household_missing');idx=None;audit={'member_links':[],'issues':{}}
   state={'interview_year':y-1,'reported_household_size':None,'members':[],'housing_tenure':{'code':None,'label':None},'housing_type':{'code':None,'label':None},'assets':{'unit':'nominal_KRW_stock_at_interview','bank_deposit':{'amount_krw':None,'status':'unknown'},'stocks_bonds_trusts':{'amount_krw':None,'status':'unknown'}}}
  link={a['member_index']:a['pid'] for a in audit['member_links']}
  if idx is None:
   issues.append('event_person_not_in_prior_interview_roster');idx=len(state['members'])+1;link[idx]=pid
   state['members'].append({'member_index':idx,'age':None,'relationship_to_head':{'code':None,'label':None},'residence':{'code':None,'label':None},'employment_status':{'code':None,'label':None},'employment_type':None,'employment_position':None,'occupation':None,'profile_note':'퇴직자 연결은 확인되지만 이전 조사 가구명부에서 확인되지 않아 프로필 미확인'})
  for m in state['members']:
   mid=link[m['member_index']];slots=[i for i in range(1,16) if hr is not None and integer(hr.get(f'h{sw:02}{220+i:04d}'),1)==mid]
   slot=slots[0] if len(slots)==1 else None
   m['education_at_interview']=education(*(hr.get(f'h{sw:02}{b+slot:04d}') if slot else None for b in (660,680,700)),y-1)
   earnings=[]
   for yr in [y-2,y-1]:
    w=yr-1996;hid,_=hh_for(pid,w);earnings.append(annual(people.get(w,{}).get(mid),w,hid))
   m['personal_earnings']={'annual_after_tax_labor_income':earnings,'main_job_monthly_pay_at_interview':monthly(people[sw].get(mid),sw,shid)}
   m['is_observed_jobloss_member']=m['member_index']==idx
  past=[]
  for yr in [y-2,y-1]:
   w=yr-1996;hid,r=hh_for(pid,w)
   try:c=consumption(r,w) if r is not None else None
   except ValueError:c=None
   if c is not None:past.append({'reference_year':yr,'income':inc(r,w),'consumption':c})
  assert any(p['reference_year']==y-1 for p in past)
  incomes=[];obs=[]
  for yr in yrs:
   w=yr-1996;hid,r=hh_for(pid,w);incomes.append(inc(r,w));obs.append(consumption(r,w))
   if incomes[-1]['total_krw'] is None:issues.append('target_income_missing:'+str(yr))
  js=history[pid];job=next(j for j in js if j['jobseq']==seq);start=job['end'][1]+timedelta(days=1);allstarts=[];spells=[];unresolved=0;stop=date(max(yrs),12,31)
  for j in js:
   if j['jobseq']==seq:continue
   a,z=j['start'],j['end']
   if z and z[1]<start:continue
   if not a or a[0]<start:unresolved+=1;continue
   allstarts.append(a)
   if a[0]>stop:continue
   if a[1]>stop:unresolved+=1;continue
   spells.append({'start':date_payload(a),'end_within_window':date_payload(z) if z and z[1]<=stop else None,'end_status':'observed_within_window' if z and z[1]<=stop else 'not_established_within_window'})
  spells.sort(key=lambda z:z['start']['earliest']);first={'start':spells[0]['start']} if spells else None
  path={'status':'unresolved_job_dates_or_overlap' if unresolved else 'observed_reemployment' if spells else 'no_later_start_observed_within_window','window_end':stop.isoformat(),'spells':spells,'first_reemployment':first,'unresolved_episode_count':unresolved,'interpretation':'관측된 일자리 기록; 연속 미취업이나 구직활동을 보장하지 않음'}
  reason=integer(job['values'].get('j602'),1) if 'j602' not in job['conflicts'] else None
  vol=ers[0]['voluntary_status'];shock={'event_year':y,'termination_date':date_payload(job['end']),'involuntary_jobloss':True if vol==1 else False if vol==2 else None,'termination_reason_code':reason,'termination_reason_code_system':'KLIPS_j602','person_member_index':idx,'employment_path':path,'unemployment_insurance':ui_payload(job),'job_history_observation_cutoff_survey_year':2024}
  x={'task':'conditional_jobloss_consumption12_path_reconstruction','event_year':y,'target_years':yrs,'output_unit':'nominal_KRW_per_month_annual_average','household_before_event':state,'past_observations':past,'supplied_realized_household_income':incomes,'supplied_realized_jobloss_path':shock}
  ko=korean_view(x,ref)
  # Reconstruct the audited calendar interval independently, using only Y/Y+1 interviews.
  iv=[]
  for w in [y-1997,y-1996]:
   pr=people.get(w,{}).get(pid)
   if not pr:continue
   mo=integer(pr.get(f'p{w:02}9501'),1);dy=integer(pr.get(f'p{w:02}9502'),1)
   if mo is None or mo>12:continue
   lastday=calendar.monthrange(w+1997,mo)[1];lo=date(w+1997,mo,dy) if dy and dy<=lastday else date(w+1997,mo,1);hi=date(w+1997,mo,dy) if dy and dy<=lastday else date(w+1997,mo,lastday)
   iv.append((lo,hi,integer(pr.get(f'p{w:02}0201'),1)))
  nxt=min((a[0] for a in allstarts),default=None);nonemp=[a for a,z,st in iv if st==2 and a>=start and (nxt is None or z<nxt)];cap=nxt if nxt else max(nonemp)+timedelta(days=1)
  exposure=[]
  for yr in yrs:
   lo=max(start,date(yr,1,1));hi=min(cap,date(yr+1,1,1));threshold=addmonths(lo,6)
   assert hi>=threshold and any(st==2 and a>=threshold-timedelta(days=1) and z<cap for a,z,st in iv)
   exposure.append({'year':yr,'start':lo.isoformat(),'end':hi.isoformat(),'months':months(lo,hi)})
  # All dates used to select the sample are an audit sidecar, not future job dates in messages.
  ko['표본 선정 확인']={'정보 성격':'전체 회고 직업력과 Y/Y+1 면접을 이용한 사후 표본선정 확인이며 당시 알 수 있었던 정보만의 예측이 아님','평가연도별':[{'평가연도':q['year'],'연도 내 확인 구간 시작':q['start'],'연도 내 확인 구간 종료(미포함)':q['end'],'최소 완결 달력개월':q['months'],'6개월 기준':'기록상 충족','근거':'직업력 공백과 퇴직연도 또는 다음해 미취업 면접','주의':'매일 연속 미취업을 완전히 증명하지 않음'} for q in exposure],'관측 취업상태 면접':[{'관측일 최소':a.isoformat(),'관측일 최대':z.isoformat(),'취업상태':'취업자' if st==1 else '미취업자' if st==2 else '미확인'} for a,z,st in iv if a.year<=max(yrs)]}
  for q in ko['평가연도 내 기간 요약']:
   q['면접 교차검증 요약']=next(v for v in ko['표본 선정 확인']['평가연도별'] if v['평가연도']==q['평가연도'])
  ko['입력 완비 상태']={'검토 항목':issues,'주의':'미확인을0이나소득없음으로바꾸지않음'}
  assert abs(ko['소득 기여도 요약']['기여도(%)']/100-ers[0]['income_share'])<1e-10
  def safe(v):
   if isinstance(v,dict):
    assert not {'pid','jobseq','family','code','termination_reason_code','observed_output','targets'}&set(v)
    for z in v.values():safe(z)
   elif isinstance(v,list):
    for z in v:safe(z)
  safe(ko)
  assert all(p['reference_year']<y for p in ko['past_observations'])
  assert set(q['reference_year'] for q in ko['supplied_realized_household_income'])==set(yrs)
  msg=messages(ko);test=parse(json.dumps(synthetic(ko),ensure_ascii=False),ko);assert all(test['facts_match'].values()) and not test['reference_errors'];checks+=1
  for target in obs:
   assert not any(k in ko for k in ['observed_output','targets'])
  machine.append({'case_id':cid,'model_input':x});views.append({'case_id':cid,'model_input':ko});targets.append({'case_id':cid,'observed_output':{'unit':x['output_unit'],'years':obs}});requests.append({'case_id':cid,'messages':msg});keys.append({'case_id':cid,'expected_facts':facts(ko)})
  private.append({'case_id':cid,'event_id':eid,'family':ers[0]['family'],'pid':pid,'jobseq':seq,'selected_target_years':yrs,'source_households':{str(w):hh_for(pid,w)[0] for w in [sw,y-1997]+[yr-1996 for yr in yrs]},'issues':issues,'state_audit':audit,'exposure_audit':exposure});quality.update(issues)
 assert len(requests)==962 and sum(len(x['model_input']['target_years']) for x in views)==1169
 OUT.mkdir(parents=True)
 for name,records in [('internal_inputs',machine),('korean_inputs',views),('targets',targets),('requests',requests),('fact_grading_keys',keys),('private_linkage',private)]:lines(OUT/(name+'.jsonl'),records)
 sources.update({str(p):sha(p) for p in Path(__file__).parent.glob('*.py')})
 report={'status':'FULL_CANDIDATE_INPUTS_AND_KOREAN_CONTRACT_GENERATED_OFFLINE','families':857,'events':962,'target_year_records':1169,'requests_prepared':962,'repetitions_assigned':False,'splits_assigned':False,'quality':dict(quality),'events_with_review_flags':sum(bool(a['issues']) for a in private),'synthetic_contract_checks':checks,'api_calls':0,'sources':sources,'files':{p.name:sha(p) for p in OUT.iterdir() if p.is_file()},'limitations':['No sampling or final allocation; permanently excluded/phase2 overlaps require later allocation audit.','Selected target years only; optionalY-2 history if observed, mandatoryY-1 history.','Missing prior interview profiles/target income preserved and flagged; not silently imputed.','No actual model output or performance verification.','Nominal inputs/targets; scoring may convert with CPI2023.','Historical internal source codes retained, numeric categories removed in Korean model view.']}
 save(OUT/'manifest.json',report);save(PUB,report);print(json.dumps({k:v for k,v in report.items() if k not in ['sources','files']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
