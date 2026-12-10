"""Remove an exact valueless stray key preceding the complete explanation field."""
import json
from parse_phase1a_three_recovery35_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique
MARKER='"크기",\n        "크기판단근거"'
STRAY='"크기",\n        '
def normalize(text):
    if text.count(MARKER)!=1:raise ValueError('Unexpected boundary')
    pos=text.index(MARKER)
    try:json.loads(text,object_pairs_hook=unique)
    except json.JSONDecodeError as e:
        if e.msg!="Expecting ':' delimiter" or e.pos!=pos+4:raise ValueError('Unexpected error')
    else:raise ValueError('Already valid')
    fixed=text[:pos]+text[pos+len(STRAY):]
    json.loads(fixed,object_pairs_hook=unique)
    return fixed
def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError,KeyError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('exact_valueless_stray_size_key_removed')
    p['first_format_compliant']=False
    return p
