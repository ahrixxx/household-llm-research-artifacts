"""Unwrap exact JSON output metadata; preserve all answer values."""
import json
from parse_phase1a_final_recovery3_20261025 import parse as previous_parse,unique

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    d,end=json.JSONDecoder(object_pairs_hook=unique).raw_decode(text)
    if text[end:].strip() not in ('','}'):raise ValueError('Unrecognized trailing content')
    if not isinstance(d,dict) or set(d)!={'type','content'} or d['type']!='json_object':raise ValueError('Not exact metadata wrapper')
    if not isinstance(d['content'],dict) or set(d['content'])!={'사실확인','항목별판단'}:raise ValueError('Incomplete answer wrapper')
    result=previous_parse(json.dumps(d['content'],ensure_ascii=False,allow_nan=False),x)
    if result['judgment_structure_errors']:raise ValueError('Incomplete decisions')
    result['format_normalizations'].append('exact_type_content_wrapper_and_optional_single_surplus_brace')
    result['first_format_compliant']=False
    return result
