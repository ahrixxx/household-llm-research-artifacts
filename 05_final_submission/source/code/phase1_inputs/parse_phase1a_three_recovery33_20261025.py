"""Rename one exact root alias without changing its value."""
import json
from parse_phase1a_three_recovery32_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique
def normalize(text):
    o=json.loads(text,object_pairs_hook=unique)
    if set(o)!={'factCheck','항목별판단'}:raise ValueError('Unexpected root')
    o['사실확인']=o.pop('factCheck')
    return json.dumps(o,ensure_ascii=False)
def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError,KeyError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('exact_root_factCheck_alias')
    p['first_format_compliant']=False
    return p
