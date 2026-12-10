"""Unwrap an exact type/object JSON envelope without modifying its contents."""
import json
from parse_phase1a_three_recovery40_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def normalize(text):
    d=json.loads(text,object_pairs_hook=unique)
    if set(d)!={'type','object'} or d['type']!='json_object' or not isinstance(d['object'],dict) or set(d['object'])!={'사실확인','항목별판단'}:raise ValueError('Unexpected wrapper')
    return json.dumps(d['object'],ensure_ascii=False)

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p['format_normalizations'].append('exact_type_object_wrapper_removed')
    p['first_format_compliant']=False
    return p
