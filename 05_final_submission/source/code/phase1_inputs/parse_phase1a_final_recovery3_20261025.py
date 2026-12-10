"""Lossless normalization of two observed presentation-only deviations."""
import json
from recover3_catboost_llm_a98_20261021 import parse as previous_parse
PREFIX='{"type": "json_object", ... }Wait, output must be JSON only. Let me provide proper structure.\n\n'
def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError('Duplicate JSON key')
        out[k]=v
    return out
def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    changes=[]
    if text.startswith(PREFIX):
        text=text[len(PREFIX):];changes.append('exact_nonanswer_metadata_self_correction_prefix')
    d=json.loads(text,object_pairs_hook=unique)
    if not isinstance(d,dict) or set(d)!={'사실확인','항목별판단'}:raise ValueError('Unexpected root')
    f=d['사실확인']
    if isinstance(f,dict) and set(f)=={'지정된 13개 필드'} and isinstance(f['지정된 13개 필드'],dict):
        d['사실확인']=f['지정된 13개 필드'];changes.append('unwrap_exact_13_field_fact_container')
    if not changes:raise ValueError('No approved normalization')
    result=previous_parse(json.dumps(d,ensure_ascii=False,allow_nan=False),x)
    if result['judgment_structure_errors']:raise ValueError('Incomplete judgment structure')
    result['format_normalizations'].extend(changes);result['first_format_compliant']=False
    return result
