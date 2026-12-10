"""Normalize exact trailing metadata and one explanation field typo, values unchanged."""
import json,copy
from parse_phase1a_three_recovery31_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique
def normalize(text):
    o,end=json.JSONDecoder(object_pairs_hook=unique).raw_decode(text)
    if text[end:]!=',"type":"json_object"}' or set(o)!={'type','사실확인','항목별판단'} or o['type']!='json_object':raise ValueError('Unexpected suffix/root')
    original=copy.deepcopy(o)
    item=o['항목별판단']['2023']['생필품 구입비']
    if '크기판단근거' in item or '크기판단거름' not in item or not isinstance(item['크기판단거름'],str):raise ValueError('Unexpected fields')
    item['크기판단근거']=item.pop('크기판단거름')
    check=copy.deepcopy(o);v=check['항목별판단']['2023']['생필품 구입비'];v['크기판단거름']=v.pop('크기판단근거')
    assert check==original
    return json.dumps(o,ensure_ascii=False)
def parse(text,x):
    try:
        return previous_parse(text,x)
    except (ValueError,TypeError,KeyError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('exact_trailing_type_and_explanation_typo')
    p['first_format_compliant']=False
    return p
