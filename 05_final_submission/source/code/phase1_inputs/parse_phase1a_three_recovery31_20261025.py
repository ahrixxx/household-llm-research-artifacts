"""Remove only an exact non-data preamble before a complete judgment JSON."""
import json
from parse_phase1a_three_recovery26_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique
PREFIX = '{"type": "json_object", ... } -> 실제로는 아래 완성 JSON을 출력합니다.\n\n'
def normalize(text):
    if not text.startswith(PREFIX): raise ValueError('Unexpected preamble')
    body=text[len(PREFIX):]
    o=json.loads(body,object_pairs_hook=unique)
    if set(o)!={'사실확인','항목별판단'}: raise ValueError('Unexpected root')
    return body

def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError,KeyError):pass
    p=previous_parse(normalize(text),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p.setdefault('format_normalizations',[]).append('exact_nondata_preamble_removed')
    p['first_format_compliant']=False
    return p
