"""Restore a missing education-array closing bracket at an exact boundary."""
import json
from parse_phase1a_three_recovery24_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def normalize(text):
    try:json.loads(text,object_pairs_hook=unique)
    except json.JSONDecodeError as e:
        marker=',"목표연도 가구상태 확인":'
        if text.count(marker)!=1 or e.msg!="Expecting ',' delimiter":raise ValueError('Not exact boundary')
        pos=text.index(marker)
        if e.pos!=pos+len(marker)-1 or text[pos-1]!='}':raise ValueError('Not exact error position')
        fixed=text[:pos]+']'+text[pos:]
        o=json.loads(fixed,object_pairs_hook=unique)
        if set(o)!={'사실확인','항목별판단'} or not isinstance(o['사실확인']['가구원취업상태'],list) or not isinstance(o['사실확인']['가구원교육상태'],list):raise ValueError('Not expected arrays')
        return fixed
    raise ValueError('Already valid JSON')

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError,KeyError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('missing_education_array_closing_bracket')
    p['first_format_compliant']=False
    return p
