"""Korean diagnostic and12-item prediction contract. No model or network code."""
import json,math
from korean_household_v2 import ITEMS,decode_consumption_items
FACTS=['가구상태관측연도','평가연도','출력단위','과거소비연도','과거소비단위','목표소득연도','목표소득단위','목표소득총액','자산단위','예금','가구원취업상태','가구원교육상태','퇴직가구원','후속일자리상태','퇴직사유','소득기여도','평가연도기간']
def facts(x):
 s=x['household_before_event'];p=x['supplied_realized_jobloss_path'];inc=x['supplied_realized_household_income'];past=x['past_observations']
 vals=[s['interview_year'],x['target_years'],x['output_unit'],[v['reference_year'] for v in past],[v['consumption']['unit'] for v in past],[v['reference_year'] for v in inc],[v['unit'] for v in inc],[v['total_krw'] for v in inc],s['assets']['unit'],s['assets']['bank_deposit'],[{'가구원번호':m['member_index'],'상태':m['employment_status']} for m in s['members']],[{'가구원번호':m['member_index'],'교육':m['education_at_interview']} for m in s['members']],p['person_member_index'],p['employment_path']['status'],p['퇴직 사유'],x['소득 기여도 요약'],x['평가연도 내 기간 요약']]
 return dict(zip(FACTS,vals))
def pointers(v,p=''):
 if isinstance(v,dict):
  return sum((pointers(a,p+'/'+k.replace('~','~0').replace('/','~1')) for k,a in v.items()),[])
 if isinstance(v,list):return sum((pointers(a,p+'/'+str(i)) for i,a in enumerate(v)),[])
 return [p]
def resolve(x,path):
 if not isinstance(path,str) or not path.startswith('/'):raise ValueError('JSON pointer required')
 for k in path[1:].split('/'):
  k=k.replace('~1','/').replace('~0','~');x=x[int(k)] if isinstance(x,list) else x[k]
 if isinstance(x,(dict,list)):raise ValueError('Scalar reference required')
 return x
def equal(a,b):return json.dumps(a,sort_keys=True,ensure_ascii=False)==json.dumps(b,sort_keys=True,ensure_ascii=False)
SYSTEM='''가구의 관측된 과거 정보와 제공된 실제 소득·일자리 기록을 바탕으로 지정 평가연도의 소비를 추정한다. 순수한 사전 예측이 아닌 조건부 재현 과제다.
목표연도 실제 소비는 제공되지 않는다. 관측연도와 소비 기준연도를 구분하라. 금액은 원 단위이며 소비는 해당 연도 명목 월평균, 소득은 연간 총액, 자산은 조사 당시 잔액이다. 물가지수를 추측해 환산하지 말라. 관측된 비정기소득도 총소득에 포함되므로 실직손실을 다시 빼거나 급여를 더하지 말라.
소득기여도는 개인 전체 근로소득/가구 총소득이다. 퇴직한 일자리의 임금이나 실제 가구소득 감소율과 같지 않다. 다른 가구원 소득 상실을 가정하지 말라.
일자리 사이 공백·미취업 면접은 기록이며 연속 실업을 완전히 증명하지 않는다. 미관측과0을 구분하라. 퇴직 사유에서 질환·재취업계획 등 제공되지 않은 사실을 만들지 말라. 재학/졸업은 관측시점 정보다. 자산 보유만으로 소비 유지·감소를 강제하지 말라.
각 항목의 과거 소비, 관측된 가구·소득·교육·자원 정보와 불확실성을 고려해 판단하라. 식비와 외식비는 별도, 주거비에 월세 중복 가산 금지, 보건의료비는 건강보험료와 구분, 내구재는 구매액, 대중교통비는 차량유지비와 구분한다. 12항목은 모든 지출이 아니므로 합계를 소득에 맞추지 말라.
JSON만 출력: {"사실확인":{지정된17개필드},"예측":{평가연도문자열:{"지출확률":{12한국어항목:0~1},"양수지출평균":{12한국어항목:금액또는null},"소비중앙값":{12한국어항목:금액},"판단근거":{12한국어항목:{"입력근거":[{"경로":"제공된JSON포인터","값":입력의해당스칼라값}],"불확실성":"짧은문장","짧은설명":"이금액을추정한핵심근거"}}}}}
지출확률은양수지출확률, 양수지출평균은양수일때의조건부평균이다. 확률0이면양수지출평균null, 양수확률이면양수평균>0. 소비중앙값은0가능성포함분포의하위중앙값으로 확률<=0.5면0, >0.5면양수. 세값을혼동하지말라. 각항목은최소1개의관측입력근거를인용하고 가정은불확실성/설명으로구분하라. 긴사고과정은쓰지말고 짧은판단요약만작성하라. 사실확인은한국어입력에서그대로확인하고 숫자분류코드로역변환하지말라.'''
def messages(x):
 payload={'가구입력':x,'사실확인필드':FACTS,'사실확인방법':'항목명에 해당하는 가구입력의 값 또는 객체를 그대로 보고. 가구원취업상태는 {가구원번호,상태}, 가구원교육상태는 {가구원번호,교육}. 예금은 bank_deposit 객체 전체. 소득기여도와 평가연도기간은 해당 한국어 요약 전체.','소비항목':list(ITEMS.values()),'입력근거경로':pointers(x)}
 return [{'role':'system','content':SYSTEM},{'role':'user','content':json.dumps(payload,ensure_ascii=False,allow_nan=False)}]
def parse(text,x):
 def pairs(ps):
  d={}
  for k,v in ps:
   if k in d:raise ValueError('Duplicate JSON key')
   d[k]=v
  return d
 def invalid(v):raise ValueError('Nonfinite constant')
 o=json.loads(text,object_pairs_hook=pairs,parse_constant=invalid)
 if set(o)!= {'사실확인','예측'} or set(o['사실확인'])!=set(FACTS):raise ValueError('Invalid top-level/fact schema')
 if set(o['예측'])!={str(y) for y in x['target_years']}:raise ValueError('Wrong target years')
 expected=facts(x);grades={k:equal(v,o['사실확인'][k]) for k,v in expected.items()};referrors=[];pred={}
 for y,block in o['예측'].items():
  if set(block)!={'지출확률','양수지출평균','소비중앙값','판단근거'}:raise ValueError('Wrong prediction fields')
  if any(set(v)!=set(ITEMS.values()) for v in block.values()):raise ValueError('Missing item')
  for item in ITEMS.values():
   p,mu,m=(block[k][item] for k in ['지출확률','양수지출평균','소비중앙값'])
   def number(v):return type(v) in (int,float) and math.isfinite(v)
   if not number(p) or not 0<=p<=1 or not number(m) or m<0:raise ValueError('Invalid numeric prediction')
   if (p==0 and mu is not None) or (p>0 and (not number(mu) or mu<=0)):raise ValueError('Positive mean rule')
   if (p<=.5 and m!=0) or (p>.5 and m<=0):raise ValueError('Median rule')
   e=block['판단근거'][item]
   if set(e)!= {'입력근거','불확실성','짧은설명'} or not isinstance(e['입력근거'],list) or not e['입력근거'] or not all(isinstance(e[k],str) and e[k].strip() for k in ['불확실성','짧은설명']):raise ValueError('Missing evidence')
   for a in e['입력근거']:
    if not isinstance(a,dict) or set(a)!={'경로','값'}:raise ValueError('Reference schema')
    try:ok=equal(resolve(x,a['경로']),a['값'])
    except (ValueError,KeyError,IndexError,TypeError):ok=False
    if not ok:referrors.append({'year':y,'item':item,'path':a['경로']})
  pred[y]=decode_consumption_items(block['소비중앙값'])
 return {'prediction':pred,'components':o['예측'],'facts_match':grades,'reference_errors':referrors,'note':'Fact errors retained; no correction/retry. Free-text causal adequacy not automatically graded.'}
def synthetic(x):
 o={'사실확인':facts(x),'예측':{}}
 for y in x['target_years']:
  o['예측'][str(y)]={'지출확률':dict.fromkeys(ITEMS.values(),.6),'양수지출평균':dict.fromkeys(ITEMS.values(),100000),'소비중앙값':dict.fromkeys(ITEMS.values(),50000),'판단근거':{k:{'입력근거':[{'경로':'/event_year','값':x['event_year']}],'불확실성':'합성 검사용','짧은설명':'성능 추정이 아닌 구조 검사'} for k in ITEMS.values()}}
 return o


def score_prediction(parsed, target, cpi):
 """Per-year12-item and total errors in real2023KRW; no fitting."""
 rows=[]
 for block in target['years']:
  y=block['reference_year'];factor=cpi(1,y)
  p=parsed['prediction'][str(y)];actual=block['items']
  errors={k:(p[k]-actual[k])*factor for k in ITEMS}
  rows.append({'year':y,'item_mae_real2023':sum(abs(v) for v in errors.values())/12,'total_absolute_error_real2023':abs(sum(errors.values())),'item_signed_errors_real2023':errors})
 return rows
