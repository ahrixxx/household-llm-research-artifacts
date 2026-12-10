"""Repair one malformed rationale key token, preserving all value text."""
import json
from parse_phase1a_three_recovery15_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def normalize(text):
    bad='"크기판단거: "'
    try:json.loads(text,object_pairs_hook=unique)
    except json.JSONDecodeError as e:
        if e.msg!="Expecting ':' delimiter" or text.count(bad)!=1:
            raise ValueError('Not exact malformed rationale key')
        start=text.index(bad)
        if not start<=e.pos<=start+len(bad):raise ValueError('Wrong error position')
    else:raise ValueError('Already valid JSON')
    fixed=text.replace(bad,'"크기판단근거": "',1)
    obj=json.loads(fixed,object_pairs_hook=unique)
    if set(obj)!={'사실확인','항목별판단'}:raise ValueError('Unexpected root')
    return fixed

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError,KeyError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('one_malformed_rationale_key_token')
    p['first_format_compliant']=False
    return p
