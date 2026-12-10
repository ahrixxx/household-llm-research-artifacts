"""Complete one missing final object brace on the exact JSON content wrapper."""
import json
from parse_phase1a_three_recovery4_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def complete(text):
    try:json.loads(text,object_pairs_hook=unique)
    except json.JSONDecodeError as e:
        if e.pos!=len(text) or e.msg!="Expecting ',' delimiter":raise
    else:raise ValueError('No missing final brace')
    d=json.loads(text+'}',object_pairs_hook=unique)
    if set(d)!={'type','content'} or d['type']!='json_object' or not isinstance(d['content'],dict) or set(d['content'])!={'사실확인','항목별판단'}:raise ValueError('Unexpected wrapper')
    return text+'}'

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    p=previous_parse(complete(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p['format_normalizations'].append('single_missing_final_brace_exact_json_content_wrapper')
    p['first_format_compliant']=False
    return p
