"""Strict JSON decoding with audited outer-envelope-only repairs.

Never fill a field, choose between two values, or repair an incomplete payload.
Caller must only supply a completed provider response, retaining its raw bytes.
"""
import json
import hashlib

def pairs(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError('duplicate JSON key')
        result[k] = v
    return result

def bad_constant(value):
    raise ValueError('nonfinite JSON constant')

DECODER = json.JSONDecoder(object_pairs_hook=pairs, parse_constant=bad_constant)

def outer_only_unclosed(text):
    stack=[]; quoted=False; escaped=False
    for c in text:
        if quoted:
            if escaped:escaped=False
            elif c=='\\':escaped=True
            elif c=='"':quoted=False
        elif c=='"':quoted=True
        elif c in '{[':stack.append(c)
        elif c in '}]':
            if not stack or stack.pop()!=('{' if c=='}' else '['):return False
    return not quoted and stack==['{']

def decode_response(raw, stage, month):
    if not isinstance(raw,str) or not raw.strip():raise ValueError('empty response')
    text=raw.strip(); repairs=[]; missing_outer=False
    try:
        obj,end=DECODER.raw_decode(text)
    except json.JSONDecodeError:
        # Only a complete known inner payload with one absent envelope brace.
        if not outer_only_unclosed(text):raise
        obj,end=DECODER.raw_decode(text+'}')
        if end!=len(text)+1:raise ValueError('incomplete envelope')
        missing_outer=True
        repairs.append('append_one_outer_envelope_closing_brace')
    else:
        tail=text[end:].strip()
        if tail:
            if tail!='}':raise ValueError('trailing non-envelope content')
            repairs.append('separate_one_trailing_closing_brace')
    if not isinstance(obj,dict):raise ValueError('response must be object')
    wrappers=[k for k in ('content','output_contract') if k in obj]
    metadata={}
    if wrappers:
        if len(wrappers)!=1:raise ValueError('ambiguous payloads')
        key=wrappers[0]
        if set(obj)-{key,'type','stage','month','currency'}:raise ValueError('payload mixed with outer fields')
        for k,expected in [('type','json_object'),('stage',stage),('month',month),('currency','KRW')]:
            if k in obj:
                if type(obj[k])is not type(expected) or obj[k]!=expected:raise ValueError('conflicting wrapper metadata')
                metadata[k]=obj[k]
        if key=='content' and metadata.get('type')!='json_object':raise ValueError('unknown content wrapper')
        if key=='output_contract' and not ('stage'in metadata and 'month'in metadata):raise ValueError('unknown contract wrapper')
        if not isinstance(obj[key],dict) or any(k in obj[key]for k in ('content','output_contract')):raise ValueError('nested/invalid payload')
        obj=obj[key];repairs.append('separate_'+key+'_wrapper')
    elif missing_outer:
        raise ValueError('incomplete bare payload; no field inference')
    return obj,dict(raw_sha256=hashlib.sha256(raw.encode()).hexdigest(),repairs=repairs,
                    wrapper_metadata=metadata,raw_preserved=True,semantic_correctness_certified=False)
