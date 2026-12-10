"""Normalize identical duplicate change amount and identical misspelled size reason only."""
import json
from parse_phase1a_three_recovery3_20261025 import parse as previous_parse

def normalize(text):
    duplicate=[]
    def hook(pairs):
        d={}
        for k,v in pairs:
            if k in d:
                if k!='변화금액' or type(v) is not int or type(d[k]) is not int or v!=d[k]:
                    raise ValueError('Ambiguous duplicate')
                duplicate.append(k)
            d[k]=v
        return d
    d=json.loads(text,object_pairs_hook=hook)
    if len(duplicate)!=1 or set(d)!={'사실확인','항목별판단'}:raise ValueError('Unexpected duplication')
    items=d['항목별판단']['2023']
    typo=[]
    for k,v in items.items():
        if '크기판단거근' in v:
            if k!='내구재 구입비' or type(v['크기판단거근']) is not str or v['크기판단거근']!=v.get('크기판단근거'):raise ValueError('Ambiguous reason')
            del v['크기판단거근'];typo.append(k)
    if len(typo)!=1:raise ValueError('Unexpected typo scope')
    return d

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    d=normalize(text)
    p=previous_parse(json.dumps(d,ensure_ascii=False,allow_nan=False),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p['format_normalizations'].append('identical_duplicate_change_amount_and_identical_durable_size_reason_typo')
    p['first_format_compliant']=False
    return p
