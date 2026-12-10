"""Normalize only the exact root fact_check alias; preserve every value."""
import json
from parse_phase1a_three_recovery10_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def normalize(text):
    obj=json.loads(text,object_pairs_hook=unique)
    if not isinstance(obj,dict) or set(obj)!={'fact_check','item_judgments'}:
        raise ValueError('Not the exact root alias schema')
    if not isinstance(obj['fact_check'],dict):
        raise ValueError('Invalid fact check object')
    return json.dumps({'사실확인':obj['fact_check'],'항목별판단':obj['item_judgments']},ensure_ascii=False)

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('exact_root_fact_check_item_judgments_aliases')
    p['first_format_compliant']=False
    return p
