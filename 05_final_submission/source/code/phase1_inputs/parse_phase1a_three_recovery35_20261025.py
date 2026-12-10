"""Restore one missing string terminator at an exact observed syntax boundary."""
import json
from parse_phase1a_three_recovery33_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique
MARKER='일이며 가구 교육정보의 조사일 또는 상태 변화일이 아님}}],"housing_tenure":'
def normalize(text):
    if text.count(MARKER)!=1:raise ValueError('Unexpected boundary')
    pos=text.index(MARKER)+MARKER.index('}}]')
    try:json.loads(text,object_pairs_hook=unique)
    except json.JSONDecodeError as e:
        if e.msg!="Expecting ',' delimiter" or e.pos!=pos+5:raise ValueError('Unexpected error')
    else:raise ValueError('Already valid')
    fixed=text[:pos]+'"'+text[pos:]
    o=json.loads(fixed,object_pairs_hook=unique)
    if set(o)!={'type','사실확인','항목별판단'} or o['type']!='json_object':raise ValueError('Unexpected root')
    return fixed
def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError,KeyError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('exact_missing_fact_string_terminator')
    p['first_format_compliant']=False
    return p
