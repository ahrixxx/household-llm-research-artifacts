"""Remove exact input echo and JSON metadata; preserve all answer values."""
import json
from parse_phase1a_three_recovery5_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def normalize(text,x):
    d=json.loads(text,object_pairs_hook=unique)
    if set(d)!={'type','가구입력','사실확인','항목별판단'} or d['type']!='json_object' or d['가구입력']!=x:raise ValueError('Unexpected or nonidentical echo')
    return {k:d[k] for k in ['사실확인','항목별판단']}

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    p=previous_parse(json.dumps(normalize(text,x),ensure_ascii=False,allow_nan=False),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p['format_normalizations'].append('remove_exact_input_echo_and_json_type_metadata')
    p['first_format_compliant']=False
    return p
