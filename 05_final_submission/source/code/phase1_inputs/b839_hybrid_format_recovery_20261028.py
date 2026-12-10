"""Remove only surplus closing braces after a complete JSON object; preserve all values."""
import json
from v6_format_recovery2_20261020 import parse as previous_parse

def parse(text,x):
 try:return previous_parse(text,x)
 except json.JSONDecodeError as original:
  if original.msg!='Extra data':raise
  def pairs(items):
   out={}
   for k,v in items:
    if k in out:raise ValueError('Duplicate JSON key')
    out[k]=v
   return out
  obj,end=json.JSONDecoder(object_pairs_hook=pairs).raw_decode(text)
  tail=text[end:].strip()
  if not isinstance(obj,dict) or tail!='}':raise original
  result=previous_parse(text[:end],x)
  result['format_normalizations'].append('removed_one_surplus_closing_brace_after_complete_object')
  result['first_format_compliant']=False
  return result
