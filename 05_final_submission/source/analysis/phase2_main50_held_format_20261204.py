"""Exact saved-response repairs; immutable raw responses and complete actions."""
import json,re
from pathlib import Path
import phase2_main50_resume_20261204 as prior
from phase2_integrated_v53.response_format import DECODER,outer_only_unclosed
from phase2_integrated_v53.action_patch import materialize_response
base=prior.base;engine=prior.engine;launch=prior.launch;LIVE=prior.LIVE
OUT=LIVE/'held_audit_20261204'
BASE_DECODE=BASE_PUT=None
REPAIRS={};KEYS=set()
def clean(raw,stage,month,request):
 text=raw.strip();notes=[]
 try:v=DECODER.decode(text)
 except json.JSONDecodeError:
  if outer_only_unclosed(text):
   v=DECODER.decode(text+'}');notes.append('complete_one_unclosed_object_brace')
  else:
   v,end=DECODER.raw_decode(text)
   assert stage=='decide' and month>1 and text[end:]==',"household_understanding":null}' and 'household_understanding' not in v
   v['household_understanding']=None;notes.append('recover_existing_trailing_null_field')
 assert isinstance(v,dict)
 if set(v)&{'output_contract','output'}:
  wrappers=set(v)&{'output_contract','output'};assert len(wrappers)==1
  key=next(iter(wrappers));assert set(v)<={key,'type','stage','month','currency'}
  for k,expect in [('type','json_object'),('stage',stage),('month',month),('currency','KRW')]:
   if k in v:assert type(v[k])is type(expect) and v[k]==expect
  assert isinstance(v[key],dict);v=v[key];notes.append('unwrap_'+key)
 if stage=='decide':
  ex=v.get('explanation',{})
  for k in ['asset_payment_reason','household_understanding']:
   if k in ex:
    if k in v:assert v[k]==ex[k]
    v[k]=ex.pop(k);notes.append('relocate_explanation_'+k)
  if 'plan_id'in ex:
   if 'plan_id'not in v:
    assert ex['plan_id']==request['context']['active_plan']['id']
    v['plan_id']=ex.pop('plan_id');notes.append('relocate_existing_plan_id')
  if 'plan_id'in ex:
   assert ex['plan_id']==v['plan_id'];ex.pop('plan_id');notes.append('separate_duplicate_plan_id')
  if month>1 and 'household_understanding'not in v:
   v['household_understanding']=None;notes.append('post_first_month_not_applicable_null')
  env=v.get('environment_understanding',{})
  if 'net_cash_income_krw'in env:
   assert type(env['net_cash_income_krw'])is int
   env.pop('net_cash_income_krw');notes.append('preserve_extra_net_income_in_raw_audit')
  c=v.get('contract_understanding',{})
  for alias in ['grant_after_next_krw','grant_after_next_month_krw']:
   if alias in c:
    target='grant_month_after_next_krw';assert target not in c
    c[target]=c.pop(alias);notes.append('rename_'+alias)
 if stage=='plan' and 'alternative_action'in v:
  for a in [v['alternative_action']]+list(v['schedule'].values()):
   for field in ['consumption_krw','cbdc_use_krw']:
    if 'other_housing'in a[field]:
     assert type(a[field]['other_housing'])is int and a[field]['other_housing']==0
     a[field].pop('other_housing');notes.append('separate_zero_noncontract_category_'+field)
 return v,notes

def prepare():
 prior.install();rows=json.loads((OUT/'diagnosis.json').read_text());ok=[];failed=[]
 for r in rows:
  if 'key'not in r:continue
  ns=dict(household=r['path'].split('_')[0],condition=r['path'].split('_')[1],repeat=0);d=LIVE/'records_prompt_v53_full_memory'/base.digest(ns);raw=json.loads((d/'response'/(r['key']+'.json')).read_text())['data']['raw_text'];rq=json.loads((d/'request'/(r['key']+'.json')).read_text())['data'];m=r['month'];stage=rq['stage']
  try:
   v,notes=clean(raw,stage,m,rq);assert notes
   # Never change existing financial choices or a patch value.
   try:original=DECODER.decode(raw) if not outer_only_unclosed(raw.strip()) else DECODER.decode(raw+'}')
   except json.JSONDecodeError:
    original,end=DECODER.raw_decode(raw);assert raw[end:]==',"household_understanding":null}'
   inner=original.get('output_contract',original.get('output',original))
   if stage=='plan' and 'alternative_action'in inner:
    for a in [inner['alternative_action']]+list(inner['schedule'].values()):
     for field in ['consumption_krw','cbdc_use_krw']:
      if 'other_housing'in a[field]:assert a[field].pop('other_housing')==0
   for field in ['action_selection','action','schedule','alternative_action']:
    if field in inner:assert v[field]==inner[field]
   parsed,_=engine.decode_response(json.dumps(v,ensure_ascii=False),stage,m)
   if stage=='decide':parsed,_=materialize_response(parsed,rq)
   parsed,_=engine.normalize(stage,parsed,m,response_key=r['key'].removesuffix('_schema_retry1'),namespace=ns,horizon_end=min(24,m+2));engine.validate(stage,parsed,m,min(24,m+2))
   ok.append(dict(path=r['path'],namespace=ns,month=m,key=r['key'],stage=stage,raw_sha256=base.sha(d/'response'/(r['key']+'.json')),raw_digest=base.digest(raw),clean=v,notes=notes,requested_action=parsed.get('action')))
  except Exception as ex:failed.append(dict(path=r['path'],month=m,key=r['key'],reason=type(ex).__name__+': '+str(ex)))
 launch.run.atomic(OUT/'repairs.json',dict(repairs=ok,unresolved=failed,paid_calls=0,source_mutations=0))
 print('REPAIRABLE',len(ok),'unresolved',len(failed));print([(r['path'],r['notes'])for r in ok])

def decode(raw,stage,month):
 row=REPAIRS.get(base.digest(raw))
 if row is not None:
  assert (stage,month)==(row['stage'],row['month'])
  result,audit=BASE_DECODE(json.dumps(row['clean'],ensure_ascii=False),stage,month)
  audit['held_format_recovery_20261204']=dict(raw_digest=row['raw_digest'],notes=row['notes'],raw_preserved=True,financial_choices_unchanged=True)
  return result,audit
 return BASE_DECODE(raw,stage,month)
def put(self,kind,key,month,data,*args,**kwargs):
 n=self.namespace['household']+'_'+self.namespace['condition']
 if kind in ['audit','failure']:
  for name,rkey in KEYS:
   if name==n and (key==rkey or key.startswith(rkey+'_')):key+='_held_format_20261204';break
 return BASE_PUT(self,kind,key,month,data,*args,**kwargs)
def install():
 global BASE_DECODE,BASE_PUT,REPAIRS,KEYS
 prior.install();rows=json.loads((OUT/'repairs.json').read_text())['repairs']
 for r in rows:
  f=LIVE/'records_prompt_v53_full_memory'/base.digest(r['namespace'])/'response'/(r['key']+'.json');assert base.sha(f)==r['raw_sha256']
 REPAIRS={r['raw_digest']:r for r in rows};KEYS={(r['path'],r['key'])for r in rows}
 BASE_DECODE=engine.decode_response;engine.decode_response=decode
 BASE_PUT=engine.RecordStore.put;engine.RecordStore.put=put
if __name__=='__main__':prepare()
