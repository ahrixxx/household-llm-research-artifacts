"""Unwrap an exact metadata wrapper without altering its judgment object."""
import json
from parse_phase1a_three_recovery19_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def normalize(text):
    o=json.loads(text,object_pairs_hook=unique)
    if not isinstance(o,dict) or set(o)!={'type','value'} or o['type']!='json_object':raise ValueError('Not exact wrapper')
    inner=o['value']
    if not isinstance(inner,dict) or set(inner)!={'사실확인','항목별판단'}:raise ValueError('Not exact judgment object')
    return json.dumps(inner,ensure_ascii=False)

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError,KeyError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('exact_type_value_judgment_wrapper')
    p['first_format_compliant']=False
    return p
