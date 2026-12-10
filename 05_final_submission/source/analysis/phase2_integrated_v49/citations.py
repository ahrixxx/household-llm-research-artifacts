"""Exact citation guidance and separate path-error diagnostics, no claim rewriting."""
from .narrative import prepare_request as prior_prepare
from .checks import pointer,equal,FACT_KINDS

RULES='''
【사실 인용 경로】
claims의 source_id는 이번 context.sources에 실제 있는 기록 ID이며 path는 그 기록의 data 내부에서 시작한다. /data 접두어를 붙이지 않는다. 기록을 감싼 포장, explanation_ledger의 표시용 표, 이전 계획이나 반성을 실제 집행 사실과 혼동하지 않는다.
context.citation_paths의 경로는 실제 원자료에 존재하는 주소 안내다. 원자료 값을 읽고 인용하며, 주소가 없는 값을 지어내지 않는다. 여러 항목을 더해 도출한 금액은 근거 항목을 각각 인용하고 본문에 합산이라고 설명한다. 표시용 derived_protection_breakdown을 execution 원자료의 필드처럼 인용하지 않는다. 경로를 모르면 추정 경로를 적지 말고 해당 사실 인용을 생략하되 판단과 설명은 계속할 수 있다.
'''
# Only fields needed for errors actually observed; no giant duplicate copy of all data.
EXEC_PATHS=[
 '/calculation/other_cash_spending_breakdown_krw/allowance',
 '/calculation/rent_claimed_krw','/calculation/rent_arrears_close_krw',
 '/action/consumption_krw/food','/action/consumption_krw/healthcare',
 '/action/consumption_krw/communication','/action/consumption_krw/public_transport',
 '/action/housing_payment_krw/other_housing','/calculation/priority/priority_cap_krw',
 '/closing_state/arrears_krw/debt','/closing_state/arrears_krw/health','/closing_state/arrears_krw/pension']
ALIASES={
 '/other_cash_spending_breakdown_krw/allowance':'/calculation/other_cash_spending_breakdown_krw/allowance',
 '/rent_claimed_krw':'/calculation/rent_claimed_krw',
 '/rent_arrears_close_krw':'/calculation/rent_arrears_close_krw'}
def existing(record,path):
 try:return pointer(record['data'],path)
 except (ValueError,KeyError,IndexError,TypeError):return None

def health_path(record):
 if record['kind']!='event':return None
 events=record['data'].get('observed',{}).get('events',[])
 paths=[f'/observed/events/{i}/facts/insurance/health_direct_krw'for i,e in enumerate(events)if 'health_direct_krw'in e.get('facts',{}).get('insurance',{})]
 return paths[0]if len(paths)==1 else None

def add_guidance(prepared):
 from copy import deepcopy
 r=deepcopy(prepared);r['system']+=RULES;index=[]
 for rec in r['context']['sources']:
  if rec['kind']not in FACT_KINDS or rec['month']>r['month']or rec['available_month']>r['month']:continue
  paths=EXEC_PATHS if rec['kind']=='execution'else [health_path(rec),'/observed/income_krw','/observed/available_income/net_cash_income_krw'] if rec['kind']=='event' else []
  valid=[p for p in paths if p and existing(rec,p)is not None]
  if valid:index.append(dict(source_id=rec['id'],paths=valid))
 r['context']['citation_paths']=index
 return r

def prepare_request(request,env):return add_guidance(prior_prepare(request,env))

def review_answer(answer,request):
 claims=answer.get('explanation',{}).get('claims',[])if request['stage']=='decide'else answer.get('claims',[])
 return review_claims(claims,request['context']['sources'],request['month'])

def review_claims(claims,sources,month):
 records={r['id']:r for r in sources};rows=[]
 for claim in claims:
  rec=records.get(claim['source_id']);row=dict(claim=claim,status='SOURCE_NOT_AVAILABLE',path_error=False)
  if rec:
   if rec['kind']not in FACT_KINDS:row['status']='NONFACT_SOURCE'
   elif rec['month']>month or rec['available_month']>month:row['status']='SOURCE_NOT_YET_AVAILABLE'
   else:
    path=claim['path'];found=True
    try:observed=pointer(rec['data'],path)
    except (ValueError,KeyError,TypeError,IndexError):found=False
    if found:row.update(status='MATCH'if equal(observed,claim['value'])else 'VALUE_MISMATCH',observed=observed)
    else:
     row.update(status='PATH_NOT_FOUND',path_error=True)
     candidate=None
     if path.startswith('/data/'):candidate=path[5:]
     elif rec['kind']=='execution'and path in ALIASES:candidate=ALIASES[path]
     elif rec['kind']=='event'and path.endswith('/facts/health_and_care_outflow_krw'):
      hp=health_path(rec)
      if hp and hp.split('/facts/')[0]==path.split('/facts/')[0]:candidate=hp
     if candidate:
      try:
       actual=pointer(rec['data'],candidate)
       row.update(suggested_path=candidate,observed=actual,status='PATH_ERROR_SAME_SOURCE_VALUE_CONFIRMED'if equal(actual,claim['value'])else 'PATH_AND_VALUE_ERROR')
      except (ValueError,KeyError,TypeError,IndexError):pass
     derived=path in ('/derived_protection_breakdown/five_living_total_excluding_rent_krw','/derived_protection_breakdown/rent_protection_remaining_cap_krw')
     if derived and rec['kind']=='execution':
      try:
       refs=EXEC_PATHS[3:8];parts=[dict(path=p,value=pointer(rec['data'],p))for p in refs];total=sum(x['value']for x in parts)
       if path.endswith('rent_protection_remaining_cap_krw'):
        cap=pointer(rec['data'],EXEC_PATHS[8]);parts.append(dict(path=EXEC_PATHS[8],value=cap));actual=max(0,cap-total);formula='max(0, priority_cap - sum(five_living_items))'
       else:actual=total;formula='sum(four_consumption_items + other_housing)'
       row.update(status='DERIVED_VALUE_CONFIRMED_PATH_INVALID'if equal(actual,claim['value'])else 'DERIVED_VALUE_AND_PATH_ERROR',observed=actual,supporting_paths=parts,formula=formula)
      except (ValueError,KeyError,TypeError,IndexError):pass
  rows.append(row)
 return dict(rows=rows,claim_count=len(rows),strict_match_count=sum(x['status']=='MATCH'for x in rows),path_error_count=sum(x['path_error']for x in rows),claims_rewritten=False,automatic_correction=False,reanswer_requested=False,prose_verified=False,secondary_diagnosis_does_not_override_strict_audit=True)
