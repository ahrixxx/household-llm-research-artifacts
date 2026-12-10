import json,re,collections
from pathlib import Path
import phase2_main50_resume_20261204 as rt
from phase2_integrated_v53.action_patch import materialize_response
rt.install();e=rt.engine;p=rt.LIVE;rows=[]
for name,h in json.loads((p/'isolated_path_holds.json').read_text()).items():
 m=h['month'];match=re.search(r'(m\d+_\w+):',h.get('message',''))
 if not match:rows.append(dict(path=name,month=m,category=h['error_type']));continue
 key=match.group(1);ns=dict(household=name.split('_')[0],condition=name.split('_')[1],repeat=0);d=p/'records_prompt_v53_full_memory'/rt.base.digest(ns);rq=json.loads((d/'request'/f'{key}.json').read_text())['data'];raw=json.loads((d/'response'/f'{key}.json').read_text())['data']['raw_text'];stage=rq['stage'];r=dict(path=name,month=m,key=key,stage=stage,raw_sha=rt.base.digest(raw));val=None
 try:
  val,a=e.decode_response(raw,stage,m);r['decoded_keys']=list(val)
  if stage=='decide':val,_=materialize_response(val,rq)
  val,_=e.normalize(stage,val,m,response_key=key.removesuffix('_schema_retry1'),namespace=ns,horizon_end=min(24,m+2));e.validate(stage,val,m,min(24,m+2));r['category']='valid'
 except Exception as ex:
  r['category']=str(ex);r['keys']=list(val)if isinstance(val,dict)else None
  try:
   v=json.loads(raw);r['raw_keys']=list(v)
   r['shape']={k:(list(z)if isinstance(z,dict)else type(z).__name__)for k,z in v.items()}
  except:pass
  if isinstance(val,dict):
   r['missing_alternative']='alternative_action'not in val if stage=='plan'else None
   if stage=='decide':
    from phase2_integrated_v53.contracts import output_contract
    tmpl=output_contract(stage,m,min(24,m+2));r['field_diffs']={k:dict(extra=sorted(set(val.get(k,{}))-set(z)),missing=sorted(set(z)-set(val.get(k,{}))))for k,z in tmpl.items()if isinstance(z,dict)and isinstance(val.get(k),dict)and set(z)!=set(val[k])}
 rows.append(r)
out=p/'held_audit_20261204';out.mkdir(exist_ok=True);(out/'diagnosis.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));print('COUNTS',collections.Counter(r['category']for r in rows))
for r in rows:
 if not r.get('missing_alternative'):print(json.dumps(r,ensure_ascii=False))
