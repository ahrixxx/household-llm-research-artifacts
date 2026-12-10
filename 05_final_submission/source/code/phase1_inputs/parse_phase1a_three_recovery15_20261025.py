"""Normalize only the exact root factCheck alias; preserve every value."""
import json
from parse_phase1a_three_recovery12_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def normalize(text):
    obj=json.loads(text,object_pairs_hook=unique)
    if not isinstance(obj,dict) or set(obj)!={'factCheck','항목별판단'}:
        raise ValueError('Not the exact root alias schema')
    if not isinstance(obj['factCheck'],dict):
        raise ValueError('Invalid fact check object')
    item=obj['항목별판단']['2023']['통신비']
    expected={'관측근거','불확실성','기준연도','기준소비액','변화방향','방향판단근거','변화금액','크기판단거근','최종소비추정액'}
    if set(item)!=expected or not isinstance(item['크기판단거근'],str):
        raise ValueError('Not exact communication rationale typo')
    item['크기판단근거']=item.pop('크기판단거근')
    return json.dumps({'사실확인':obj['factCheck'],'항목별판단':obj['항목별판단']},ensure_ascii=False)

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('exact_root_factCheck_alias')
    p['first_format_compliant']=False
    return p
