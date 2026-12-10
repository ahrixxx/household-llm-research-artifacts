"""Remove one surplus closing brace at an education-member boundary."""
import json
from parse_phase1a_three_recovery6_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def normalize(text):
    try:json.loads(text,object_pairs_hook=unique)
    except json.JSONDecodeError as e:
        if e.msg!="Expecting ',' delimiter" or text[e.pos:e.pos+9]!='},{"가구원번호' or text[e.pos-2:e.pos]!='}}':raise
        pos=e.pos
    else:raise ValueError('No surplus brace')
    marker='"가구원교육상태":'
    if text.count(marker)!=1:raise ValueError('Ambiguous education field')
    start=text.index(marker)+len(marker)
    candidate=text[:pos]+text[pos+1:]
    d=json.loads(candidate,object_pairs_hook=unique)
    members,end=json.JSONDecoder(object_pairs_hook=unique).raw_decode(candidate,start)
    if not start<pos<end or not isinstance(members,list) or any(set(m)!={'가구원번호','교육'} for m in members):raise ValueError('Outside education members')
    return candidate

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p['format_normalizations'].append('single_surplus_brace_at_education_member_boundary')
    p['first_format_compliant']=False
    return p
