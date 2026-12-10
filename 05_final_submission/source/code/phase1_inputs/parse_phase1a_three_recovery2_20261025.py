"""Repair one missing member-object opening brace in fact education array only."""
import json
from parse_phase1a_three_recovery1_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    marker='},"가구원번호":'
    if text.count(marker)!=1:raise ValueError('Not unique missing member brace')
    pos=text.index(marker)
    try:json.loads(text,object_pairs_hook=unique)
    except json.JSONDecodeError as e:
        if e.msg!="Expecting ',' delimiter" or not pos<e.pos<pos+len(marker)+2:raise
    else:raise ValueError('Already valid JSON')
    candidate=text[:pos+2]+'{'+text[pos+2:]
    d=json.loads(candidate,object_pairs_hook=unique)
    # Verify that the inserted character lies within the education array by
    # decoding the array directly from its unique field location.
    label='"가구원교육상태":'
    if text.count(label)!=1:raise ValueError('Ambiguous education field')
    start=candidate.index(label)+len(label)
    while candidate[start].isspace():start+=1
    arr,end=json.JSONDecoder(object_pairs_hook=unique).raw_decode(candidate[start:])
    if not isinstance(arr,list) or not start<pos<start+end:raise ValueError('Repair outside education array')
    if not all(isinstance(v,dict) and set(v)=={'가구원번호','교육'} for v in arr):raise ValueError('Unexpected member shape')
    result=previous_parse(candidate,x)
    if result['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    result['format_normalizations'].append('single_missing_open_brace_in_fact_education_member')
    result['first_format_compliant']=False
    return result
