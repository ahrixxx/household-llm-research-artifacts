"""Remove exactly two trailing surplus braces after a complete judgment object."""
import json
from parse_phase1a_three_recovery16_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def normalize(text):
    obj,end=json.JSONDecoder(object_pairs_hook=unique).raw_decode(text)
    if not isinstance(obj,dict) or set(obj)!={'type','사실확인','항목별판단'} or obj.get('type')!='json_object' or text[end:]!='}}':
        raise ValueError('Not the exact two surplus trailing braces schema')
    return text[:end]

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('two_surplus_trailing_braces_removed')
    p['first_format_compliant']=False
    return p
