"""Lossless, request-local sharing of identical numeric containers only.

No narrative summarization, source/month removal or cross-request lookup.
"""
from copy import deepcopy
import json
from .store import digest

REF='$context_ref'
GUIDE='\n동일한 숫자 묶음의 반복은 {"$context_ref":"/경로"}로 표시한다. 경로는 이번 요청 context 안의 실제 값이며 생략·미관측·0원이 아니다. 해당 값을 현재 위치에 대입해 읽는다. 출처 ID·월·인용 주소는 현재 위치 기준을 유지한다. 계획 reason은 당시 판단이며 사실이나 유지 의무가 아니다.\n'

def serial(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False)
def numeric(x):
    if isinstance(x,dict):return bool(x) and all(numeric(v) for v in x.values())
    if isinstance(x,list):return bool(x) and all(numeric(v) for v in x)
    return x is None or type(x) in (int,float,bool)
def escape(s):return str(s).replace('~','~0').replace('/','~1')

def compact_request(request):
    r=deepcopy(request);context=r['context'];seen={};count=0
    def visit(x,path):
        nonlocal count
        if isinstance(x,dict) and REF in x:raise ValueError('reserved reference key in original context')
        # Entire records, narratives, source metadata and string values remain
        # explicit. Numeric containers have literal (non-ref) first occurrences.
        if isinstance(x,(dict,list)) and numeric(x):
            key=serial(x)
            if len(key.encode())>=240:
                if key in seen:
                    count+=1;return {REF:seen[key]}
                seen[key]=path
                return deepcopy(x)
        if isinstance(x,dict):return {k:visit(v,path+'/'+escape(k)) for k,v in x.items()}
        if isinstance(x,list):return [visit(v,path+'/'+str(i)) for i,v in enumerate(x)]
        return x
    r['context']=visit(context,'')
    r['input_encoding']=dict(version='numeric_refs_v1',references=count,expanded_context_sha256=digest(context))
    r['system']+=GUIDE
    # This assertion is also executed by the real runner, before any provider call.
    if expand_request(r)!=request:raise ValueError('input compaction is not lossless')
    return r

def expand_request(request):
    if 'input_encoding' not in request:return deepcopy(request)
    r=deepcopy(request);meta=r.pop('input_encoding')
    if meta.get('version')!='numeric_refs_v1' or not r['system'].endswith(GUIDE):raise ValueError('unknown input encoding')
    root=r['context'];count=0
    def resolve(path):
        if not isinstance(path,str) or not path.startswith('/'):raise ValueError('invalid context reference')
        x=root
        for part in path[1:].split('/'):
            part=part.replace('~1','/').replace('~0','~')
            x=x[int(part)] if isinstance(x,list) else x[part]
        if not isinstance(x,(dict,list)) or not numeric(x):raise ValueError('reference target must be literal numeric container')
        return deepcopy(x)
    def walk(x):
        nonlocal count
        if isinstance(x,dict):
            if REF in x:
                if set(x)!={REF}:raise ValueError('mixed reference')
                count+=1;return resolve(x[REF])
            return {k:walk(v) for k,v in x.items()}
        if isinstance(x,list):return [walk(v) for v in x]
        return x
    r['context']=walk(root);r['system']=r['system'][:-len(GUIDE)]
    if count!=meta['references'] or digest(r['context'])!=meta['expanded_context_sha256']:raise ValueError('expanded context mismatch')
    return r
