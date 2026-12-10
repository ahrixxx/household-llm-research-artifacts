"""Rename one exact housing final-amount field typo without changing values."""
import json, math
from parse_phase1a_three_recovery39_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def normalize(text):
    d=json.loads(text,object_pairs_hook=unique)
    if set(d)!={'사실확인','항목별판단'}:raise ValueError('Unexpected roots')
    try:r=d['항목별판단']['2023']['주거비']
    except (KeyError,TypeError):raise ValueError('Unexpected structure')
    if '최종소비정액' not in r or '최종소비추정액' in r:raise ValueError('No exact unambiguous typo')
    v=r['최종소비정액']
    if type(v) not in (int,float) or not math.isfinite(v) or v<0:raise ValueError('Invalid amount')
    r['최종소비추정액']=r.pop('최종소비정액')
    return json.dumps(d,ensure_ascii=False)

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p['format_normalizations'].append('exact_2023_housing_final_amount_key_typo')
    p['first_format_compliant']=False
    return p
